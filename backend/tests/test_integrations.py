import hashlib
import hmac
import json
import time
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.db import clinic_session, system_session
from app.models import Professional, ReminderMessage, Subscription
from app.services import google, reminders

from .conftest import book, new_clinic, patient

TZ = ZoneInfo("America/Sao_Paulo")
DAY = date.today() + timedelta(days=5)
AT = datetime.combine(DAY, datetime.min.time(), TZ).replace(hour=14)
WA = {"phone_number_id": "111", "waba_id": "222", "access_token": "tok", "app_secret": "app", "verify_token": "verifica"}


def rule(api, kind="before_long", **changes):
    current = next(r for r in api.get("/reminders/rules")["rules"] if r["kind"] == kind)
    current.pop("kind"), current.pop("whatsapp_status")
    return api.put(f"/reminders/rules/{kind}", current | {"enabled": True} | changes)


def messages(api):
    with clinic_session(api.me["clinic"]["id"]) as db:
        return db.scalars(select(ReminderMessage).order_by(ReminderMessage.created_at)).all()


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.teste")
    monkeypatch.setattr(reminders, "send_email", lambda to, subject, body, **k: sent.append((to, body)))
    return sent


def freeze(monkeypatch, moment):
    """Faz o envio acontecer no horário simulado da fila."""
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)
    monkeypatch.setattr(reminders, "datetime", Clock)


def test_reminder_needs_consent_and_goes_once(owner, outbox, monkeypatch):
    rule(owner, channels=["email"])
    silent, willing, muted = patient(owner), patient(owner, email_consent=True), patient(owner, email_consent=True)
    owner.post(f"/patients/{muted}/notifications", {"enabled": False})
    book(owner, silent, DAY, "14:00")
    book(owner, willing, DAY, "15:00")
    book(owner, muted, DAY, "16:00")
    reminders.enqueue_due(AT - timedelta(hours=25))
    assert messages(owner) == []
    now = AT - timedelta(hours=22, minutes=30)
    for _ in range(3):
        reminders.enqueue_due(now)
    assert len(messages(owner)) == 1
    freeze(monkeypatch, now)
    reminders.send_queued()
    reminders.send_queued()
    assert len(outbox) == 1
    assert "agendada para amanhã, às 15:00" in outbox[0][1] and "Modalidade: Presencial" in outbox[0][1]


def test_unconfigured_channels_do_not_fill_the_queue(owner):
    rule(owner, channels=["whatsapp", "email"])
    book(owner, patient(owner, email_consent=True, whatsapp_consent=True), DAY, "14:00")
    reminders.enqueue_due(AT - timedelta(hours=23, minutes=50))
    assert messages(owner) == []
    rule(owner, enabled=False)  # a fila percorre todas as clínicas; não interfere nos próximos testes


def test_email_content(monkeypatch):
    from app.services import mail
    sent = []

    class Server:
        def __init__(self, *_, **__): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def starttls(self): pass
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setattr(settings, "smtp_host", "smtp.teste")
    monkeypatch.setattr(mail.smtplib, "SMTP", Server)
    mail.send_email("p@exemplo.com", "Aviso\nBcc: x@x.com", "Olá, <b>Ana</b>!\n\nAté lá!", from_name="Espaço Ação", reply_to="c@exemplo.com",
                    button=("Abrir", "https://exemplo.com/?a=1&b=2"))
    msg = sent[0]
    assert msg["Bcc"] is None and msg["Reply-To"] == "c@exemplo.com" and "Espaço Ação" in str(msg["From"])
    page = msg.get_body(("html",)).get_content()
    assert "&lt;b&gt;Ana" in page and "a=1&amp;b=2" in page


def test_reminder_is_dropped_when_session_changes(owner, outbox, monkeypatch):
    rule(owner, channels=["email"])
    pid = patient(owner, email_consent=True)
    aid = book(owner, pid, DAY, "14:00")["id"]
    now = AT - timedelta(hours=23, minutes=50)
    reminders.enqueue_due(now)
    owner.post(f"/appointments/{aid}/reschedule", {"day": str(DAY + timedelta(days=1)), "start": "14:00"})
    freeze(monkeypatch, now)
    reminders.send_queued()
    assert outbox == [] and messages(owner)[0].status == "skipped"
    freeze(monkeypatch, now + timedelta(days=1))
    reminders.enqueue_due(now + timedelta(days=1))
    reminders.send_queued()
    assert len(outbox) == 1


def test_consent_withdrawn_before_sending(owner, outbox, monkeypatch):
    rule(owner, channels=["email"])
    pid = patient(owner, email_consent=True)
    book(owner, pid, DAY, "14:00")
    now = AT - timedelta(hours=23, minutes=50)
    reminders.enqueue_due(now)
    owner.post(f"/patients/{pid}/consents", {"kind": "email", "granted": False})
    freeze(monkeypatch, now)
    reminders.send_queued()
    assert outbox == []


def test_same_day_and_payment_rules(owner, outbox, monkeypatch):
    rule(owner, "before_long", enabled=False)
    rule(owner, "same_day", channels=["email"], send_time="08:00")
    rule(owner, "payment", channels=["email"], send_time="10:00", days_after=1, repeat_days=7, max_sends=2)
    pid = patient(owner, email_consent=True)
    book(owner, pid, DAY, "14:00")
    past = date.today() - timedelta(days=3)
    done = book(owner, pid, past, "09:00")["id"]
    owner.post(f"/appointments/{done}/status", {"status": "completed"})
    book(owner, pid, past, "11:00")  # não marcada como realizada: não cobra

    def run(moment):
        freeze(monkeypatch, moment)
        reminders.enqueue_due(moment)
        reminders.send_queued()

    run(AT.replace(hour=7, minute=55))
    assert outbox == []
    run(AT.replace(hour=8, minute=1))
    assert "agendada para hoje, às 14:00" in outbox[0][1]
    outbox.clear()
    start = datetime.combine(past, datetime.min.time(), TZ).replace(hour=10, minute=5)
    for offset in range(1, 30):
        run(start + timedelta(days=offset))
    bills = [b for _, b in outbox if "pagamento pendente" in b]
    assert len(bills) == 2 and "Valor: R$ 150,00." in bills[0] and past.strftime("%d/%m/%Y") in bills[0]


def test_whatsapp_flow(owner, provider, monkeypatch):
    owner.put("/integrations/whatsapp", WA)
    shown = owner.get("/integrations")["providers"]["whatsapp"]
    assert shown["ready"] and shown["fields"]["access_token"]["value"] is None
    rule(owner, channels=["whatsapp"])
    provider.on("GET", "/message_templates", {"data": []})
    provider.on("POST", "/message_templates", {"id": "1", "status": "PENDING"})
    assert owner.post("/reminders/rules/before_long/whatsapp-template")["whatsapp_status"] == "PENDING"
    sent_template = json.loads(provider.calls[-1].content)
    assert sent_template["components"][0]["text"].startswith("Olá, {{1}}!") and len(sent_template["components"][0]["example"]["body_text"][0]) == 5

    cid = owner.me["clinic"]["id"]

    def hook(value, field="messages", secret="app"):
        body = json.dumps({"entry": [{"changes": [{"field": field, "value": value}]}]}).encode()
        sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return owner.http.post(f"/api/webhooks/whatsapp/{cid}", content=body, headers={"X-Hub-Signature-256": sig}).status_code

    assert hook({}, secret="errado") == 401
    name = sent_template["name"]
    assert hook({"message_template_name": name, "event": "APPROVED"}, "message_template_status_update") == 200
    pid = patient(owner, whatsapp="21987654321", whatsapp_consent=True)
    book(owner, pid, DAY, "14:00")
    now = AT - timedelta(hours=23, minutes=50)
    provider.on("POST", "/111/messages", {"messages": [{"id": "wamid.1"}]})
    freeze(monkeypatch, now)
    reminders.enqueue_due(now)
    reminders.send_queued()
    payload = json.loads(provider.calls[-1].content)
    assert payload["to"] == "5521987654321" and payload["template"]["name"] == name
    assert [p["text"] for p in payload["template"]["components"][0]["parameters"]][1:3] == ["amanhã", "14:00"]
    hook({"statuses": [{"id": "wamid.1", "status": "read"}]})
    hook({"statuses": [{"id": "wamid.1", "status": "delivered"}]})  # chega fora de ordem
    assert messages(owner)[0].status == "read"
    hook({"messages": [{"from": "552187654321", "text": {"body": "sair"}}]})
    assert owner.get(f"/patients/{pid}")["consents"]["whatsapp"] is False
    res = owner.http.get(f"/api/webhooks/whatsapp/{cid}", params={"hub.mode": "subscribe", "hub.verify_token": "verifica", "hub.challenge": "42"})
    assert res.text == "42"


def test_whatsapp_retries_only_when_safe(owner, provider, monkeypatch):
    owner.put("/integrations/whatsapp", WA)
    rule(owner, channels=["whatsapp"])
    provider.on("GET", "/message_templates", lambda r: httpx.Response(200, json={"data": [{"name": r.url.params["name"], "status": "APPROVED"}]}))
    owner.post("/reminders/rules/before_long/whatsapp-template")
    book(owner, patient(owner, whatsapp_consent=True), DAY, "14:00")
    now = AT - timedelta(hours=23, minutes=50)
    provider.on("POST", "/111/messages", lambda r: httpx.Response(503))
    freeze(monkeypatch, now)
    reminders.enqueue_due(now)
    reminders.send_queued()
    assert messages(owner)[0].status == "queued" and messages(owner)[0].attempts == 1

    def timeout(_):
        raise httpx.ReadTimeout("")
    provider.on("POST", "/111/messages", timeout)
    freeze(monkeypatch, now + timedelta(minutes=5))
    reminders.send_queued()
    assert messages(owner)[0].status == "failed"


# ------------------------------------------------------------- pagamentos
def stripe_header(body: bytes, secret: str) -> dict:
    stamp = str(int(time.time()))
    sig = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return {"Stripe-Signature": f"t={stamp},v1={sig}"}


def test_stripe_session_payment(owner, provider):
    owner.put("/integrations/stripe", {"secret_key": "sk", "webhook_secret": "wh"})
    book(owner, patient(owner), DAY)
    pay = owner.get("/payments")["items"][0]
    provider.on("POST", "/checkout/sessions", {"url": "https://checkout.stripe.com/x"})
    assert owner.post(f"/payments/{pay['id']}/checkout", {"provider": "stripe"})["url"].startswith("https://checkout")
    assert b"unit_amount%5D=15000" in provider.calls[-1].content
    url = f"/api/webhooks/stripe/{owner.me['clinic']['id']}"

    def event(eid, amount, intent="pi_1", kind="checkout.session.completed", **extra):
        obj = {"mode": "payment", "payment_status": "paid", "currency": "brl", "amount_total": amount, "payment_intent": intent,
               "metadata": {"payment_id": pay["id"]}, **extra}
        return json.dumps({"id": eid, "type": kind, "created": int(time.time()), "data": {"object": obj}}).encode()

    body = event("evt_1", 100)
    assert owner.http.post(url, content=body, headers=stripe_header(body, "outro")).status_code == 401
    owner.http.post(url, content=body, headers=stripe_header(body, "wh"))
    assert owner.get("/payments")["items"][0]["status"] == "pending"  # valor não confere
    body = event("evt_2", 15000)
    for _ in range(2):
        assert owner.http.post(url, content=body, headers=stripe_header(body, "wh")).status_code == 200
    assert owner.get("/payments")["items"][0]["status"] == "paid"
    assert sum(n["title"] == "Pagamento recebido" for n in owner.get("/notifications")) == 1
    body = event("evt_3", 15000, intent="pi_2")
    owner.http.post(url, content=body, headers=stripe_header(body, "wh"))
    assert owner.get("/notifications")[0]["title"] == "Possível pagamento em duplicidade"
    body = event("evt_4", 15000, kind="charge.refunded", refunded=True)
    owner.http.post(url, content=body, headers=stripe_header(body, "wh"))
    assert owner.get("/payments")["items"][0]["status"] == "refunded"
    # a clínica vizinha não consegue baixar este pagamento com a própria chave
    other = new_clinic()
    other.put("/integrations/stripe", {"secret_key": "sk", "webhook_secret": "dela"})
    owner.put(f"/payments/{pay['id']}", {"status": "pending", "amount_cents": 15000})
    body = event("evt_5", 15000)
    other.http.post(f"/api/webhooks/stripe/{other.me['clinic']['id']}", content=body, headers=stripe_header(body, "dela"))
    assert owner.get("/payments")["items"][0]["status"] == "pending"


def mp_headers(data_id: str, secret: str) -> dict:
    manifest = f"id:{data_id};request-id:req-1;ts:1700;"
    return {"x-request-id": "req-1", "x-signature": f"ts=1700,v1={hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()}"}


def test_mercadopago_session_payment(owner, provider):
    owner.put("/integrations/mercadopago", {"access_token": "tok", "webhook_secret": "wh"})
    book(owner, patient(owner), DAY)
    pay = owner.get("/payments")["items"][0]
    provider.on("GET", "/v1/payments/987", {"id": 987, "status": "approved", "currency_id": "BRL", "transaction_amount": 150.0, "payment_type_id": "bank_transfer",
                                            "external_reference": pay["id"], "date_approved": "2026-12-20T23:30:00.000-04:00"})
    url = f"/api/webhooks/mercadopago/{owner.me['clinic']['id']}?data.id=987&type=payment"
    assert owner.http.post(url, json={}, headers=mp_headers("987", "errado")).status_code == 401
    assert owner.http.post(url, json={}, headers=mp_headers("987", "wh")).status_code == 200
    row = owner.get("/payments")["items"][0]
    assert (row["status"], row["method"], row["paid_on"]) == ("paid", "pix", "2026-12-21")  # data no fuso da clínica


def test_platform_subscription_stripe(owner, provider, monkeypatch):
    for key, value in {"platform_stripe_secret_key": "sk", "platform_stripe_webhook_secret": "wh", "platform_stripe_prices": "profissional=price_p,clinica=price_c"}.items():
        monkeypatch.setattr(settings, key, value)
    provider.on("POST", "/checkout/sessions", {"url": "https://checkout.stripe.com/s"})
    owner.post("/billing/checkout", {"plan": "clinica", "provider": "stripe"})
    remote = {"id": "sub_1", "status": "active", "customer": "cus_1", "metadata": {"reference": f"{owner.me['clinic']['id']}:clinica"},
              "items": {"data": [{"id": "si_1", "current_period_end": int(time.time()) + 86400 * 30}]}}
    provider.on("GET", "/subscriptions/sub_1", lambda r: httpx.Response(200, json=remote))

    def fire(eid):
        body = json.dumps({"id": eid, "type": "customer.subscription.updated", "data": {"object": {"id": "sub_1"}}}).encode()
        assert owner.http.post("/api/webhooks/platform/stripe", content=body, headers=stripe_header(body, "wh")).status_code == 200

    fire("evt_a")
    bill = owner.get("/billing")
    assert (bill["state"], bill["status"], bill["renewing"]) == ("active", "active", True)
    owner.post("/billing/checkout", {"plan": "clinica", "provider": "stripe"}, 409)
    provider.on("POST", "/subscriptions/sub_1", {})
    owner.post("/billing/plan", {"plan": "profissional"})
    assert b"price_p" in provider.calls[-1].content
    owner.post("/billing/cancel")
    assert owner.get("/billing")["state"] == "active"  # vale até o fim do período
    remote["status"] = "canceled"
    fire("evt_b")
    assert owner.get("/billing")["state"] == "blocked"


def test_platform_subscription_mercadopago(owner, provider, monkeypatch):
    monkeypatch.setattr(settings, "platform_mp_access_token", "tok")
    monkeypatch.setattr(settings, "platform_mp_webhook_secret", "wh")
    provider.on("GET", "/preapproval/abc1", {"id": "abc1", "status": "authorized", "payer_id": 9, "external_reference": f"{owner.me['clinic']['id']}:clinica",
                                             "next_payment_date": (datetime.now(UTC) + timedelta(days=30)).isoformat()})
    res = owner.http.post("/api/webhooks/platform/mercadopago?data.id=abc1&type=subscription_preapproval", json={}, headers=mp_headers("abc1", "wh"))
    assert res.status_code == 200 and owner.get("/billing")["status"] == "active"


def test_subscription_grace_period(owner):
    from app.core.deps import subscription_state
    with system_session() as db:
        sub = db.scalar(select(Subscription).where(Subscription.clinic_id == owner.me["clinic"]["id"]))
    now = datetime.now(UTC)
    sub.status, sub.current_period_end = "past_due", now - timedelta(days=2)
    assert subscription_state(sub) == "grace"
    sub.current_period_end = now - timedelta(days=6)
    assert subscription_state(sub) == "blocked"


def test_google_sync_hides_patient(owner, provider, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "cid")
    cid = owner.me["clinic"]["id"]
    aid = book(owner, patient(owner, full_name="Nome Sigiloso"), DAY)["id"]
    provider.on("POST", "oauth2.googleapis.com/token", {"access_token": "a", "refresh_token": "r"})
    url = owner.post("/integrations/google/connect")["url"]
    state = httpx.URL(url).params["state"]
    res = owner.http.get("/api/integrations/google/callback", params={"state": state, "code": "c"}, follow_redirects=False)
    assert res.headers["location"].endswith("google=ok")
    provider.on("POST", "/calendars/primary/events", {})
    google.sync_all()
    assert b"Sigiloso" not in provider.calls[-1].content and "/events" in str(provider.calls[-1].url)
    before = len(provider.calls)
    google.sync_all()
    assert len(provider.calls) == before
    owner.post(f"/appointments/{aid}/cancel")
    provider.on("DELETE", "/events/", {})
    google.sync_all()
    assert provider.calls[-1].method == "DELETE"
    with clinic_session(cid) as db:
        assert db.scalar(select(Professional.google_tokens)) is not None


def test_purge_and_worker_tick(owner):
    from app import worker
    assert worker.tick(None) is not None
