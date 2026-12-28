"""Confirmações externas. Cada chamada tem a assinatura verificada e roda uma única vez."""
import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.patients import record_consent
from app.core.config import settings
from app.core.db import clinic_session, system_session
from app.core.errors import AppError
from app.models import AuditLog, Clinic, Patient, Payment, ReminderMessage, ReminderRule, Subscription
from app.services import gateways
from app.services.formatting import brl
from app.services.integrations import load_config
from app.services.notify import notify

router = APIRouter(prefix="/webhooks", include_in_schema=False)
BAD_SIGNATURE = AppError(401, "invalid_signature", "Assinatura inválida.")


def _config(db, clinic_id: uuid.UUID, provider: str) -> tuple[Clinic, dict]:
    clinic = db.get(Clinic, clinic_id)
    config = load_config(db, clinic, provider) if clinic else None
    if not config:
        raise BAD_SIGNATURE
    return clinic, config


def _uuid(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def _settle(db, clinic: Clinic, payment_id, provider: str, external_id: str, amount: int, method: str | None, at: datetime) -> None:
    pid = _uuid(payment_id)
    payment = db.get(Payment, pid, with_for_update={"of": Payment}) if pid else None
    if not payment:
        return
    who = payment.appointment.patient.full_name
    if amount != payment.amount_cents:
        notify(db, clinic.id, "Pagamento com valor diferente", f"{who}: recebido {brl(amount)}, esperado {brl(payment.amount_cents)}. "
               "Confira e registre manualmente.", "/financeiro", payment.professional_id)
        return
    if not gateways.mark_paid(payment, provider, external_id, method, at.astimezone(ZoneInfo(clinic.timezone)).date()):
        notify(db, clinic.id, "Possível pagamento em duplicidade", f"{who} pagou {brl(amount)} por uma sessão já quitada.",
               "/financeiro", payment.professional_id)
        return
    db.add(AuditLog(clinic_id=clinic.id, action="payment.confirmed", entity="payment", entity_id=str(payment.id), data={"provider": provider}))
    notify(db, clinic.id, "Pagamento recebido", f"{who}, {brl(amount)}", "/financeiro", payment.professional_id)


def _refund(db, clinic: Clinic, payment: Payment | None) -> None:
    if payment and payment.status == "paid":
        payment.status = "refunded"
        notify(db, clinic.id, "Pagamento reembolsado", f"{payment.appointment.patient.full_name}, {brl(payment.amount_cents)}",
               "/financeiro", payment.professional_id)


# --------------------------------------------------- pagamentos de sessões
def _clinic_stripe(clinic_id: uuid.UUID, body: bytes, signature: str | None) -> None:
    with clinic_session(clinic_id) as db:
        clinic, config = _config(db, clinic_id, "stripe")
        if not gateways.valid_stripe_signature(body, signature, config.get("webhook_secret", "")):
            raise BAD_SIGNATURE
        event = json.loads(body)
        if not gateways.first_time(db, f"stripe:{clinic_id}", event["id"]):
            return
        obj = event["data"]["object"]
        if event["type"] in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            if obj.get("mode") == "payment" and obj.get("payment_status") == "paid" and obj.get("currency") == "brl":
                _settle(db, clinic, obj.get("metadata", {}).get("payment_id"), "stripe", obj["payment_intent"], obj["amount_total"],
                        "credit_card", datetime.fromtimestamp(event["created"], UTC))
        elif event["type"] == "charge.refunded" and obj.get("refunded"):
            _refund(db, clinic, db.scalar(select(Payment).where(Payment.provider == "stripe", Payment.external_id == obj["payment_intent"])))
        db.commit()


MP_METHODS = {"bank_transfer": "pix", "credit_card": "credit_card", "debit_card": "debit_card", "account_money": "transfer"}


def _clinic_mp(clinic_id: uuid.UUID, data_id: str, kind: str, request_id: str | None, signature: str | None) -> None:
    with clinic_session(clinic_id) as db:
        clinic, config = _config(db, clinic_id, "mercadopago")
        if not gateways.valid_mp_signature(data_id, request_id, signature, config.get("webhook_secret", "")):
            raise BAD_SIGNATURE
        if kind != "payment":
            return
        remote = gateways.mp_payment(data_id, config["access_token"])
        # O estado entra na chave: aprovado e depois reembolsado são eventos distintos.
        if not gateways.first_time(db, f"mercadopago:{clinic_id}", f"{data_id}:{remote['status']}"):
            return
        if remote["status"] == "approved" and remote.get("currency_id") == "BRL":
            _settle(db, clinic, remote.get("external_reference"), "mercadopago", str(remote["id"]), round(remote["transaction_amount"] * 100),
                    MP_METHODS.get(remote.get("payment_type_id")), datetime.fromisoformat(remote["date_approved"]))
        elif remote["status"] == "refunded":
            _refund(db, clinic, db.scalar(select(Payment).where(Payment.provider == "mercadopago", Payment.external_id == str(remote["id"]))))
        db.commit()


# -------------------------------------------------- assinaturas da plataforma
def _apply_remote(db, remote: dict) -> None:
    clinic_ref, _, plan_code = remote["reference"].partition(":")
    clinic_id = _uuid(clinic_ref)
    sub = db.scalar(select(Subscription).where(Subscription.clinic_id == clinic_id).with_for_update(of=Subscription)) if clinic_id else None
    if not sub:
        return
    before = sub.status
    gateways.apply_subscription(db, sub, remote, plan_code)
    db.add(AuditLog(clinic_id=clinic_id, action="subscription.synced", entity="subscription", entity_id=str(sub.id),
                    data={"before": before, "after": sub.status}))
    if sub.status == "past_due" and before != "past_due":
        notify(db, clinic_id, "Falha na cobrança da assinatura", "Atualize a forma de pagamento para não perder recursos.",
               "/configuracoes/assinatura", roles=("admin",))


def _platform_stripe(body: bytes, signature: str | None) -> None:
    if not gateways.valid_stripe_signature(body, signature, settings.platform_stripe_webhook_secret):
        raise BAD_SIGNATURE
    event = json.loads(body)
    obj = event["data"]["object"]
    sub_id = obj["id"] if event["type"].startswith("customer.subscription.") else obj.get("subscription")
    if not sub_id:
        return
    with system_session() as db:
        if gateways.first_time(db, "stripe:platform", event["id"]):
            _apply_remote(db, gateways.read_stripe_subscription(sub_id))
            db.commit()


def _platform_mp(data_id: str, kind: str, request_id: str | None, signature: str | None) -> None:
    if not gateways.valid_mp_signature(data_id, request_id, signature, settings.platform_mp_webhook_secret):
        raise BAD_SIGNATURE
    if kind == "subscription_authorized_payment":
        data_id = gateways.call("GET", f"{gateways.MP}/authorized_payments/{data_id}", settings.platform_mp_access_token)["preapproval_id"]
    elif kind != "subscription_preapproval":
        return
    with system_session() as db:  # sempre relê o estado atual, então repetir é inofensivo
        _apply_remote(db, gateways.read_mp_subscription(data_id))
        db.commit()


async def _mp_args(request: Request) -> tuple[str, str, str | None, str | None]:
    try:
        body = json.loads(await request.body() or b"{}")
    except ValueError:
        body = {}
    q = request.query_params
    data_id = q.get("data.id") or str((body.get("data") or {}).get("id") or "")
    if not data_id.isalnum():
        raise BAD_SIGNATURE
    return data_id, q.get("type") or body.get("type") or "", request.headers.get("x-request-id"), request.headers.get("x-signature")


@router.post("/platform/stripe")
async def platform_stripe(request: Request):
    await run_in_threadpool(_platform_stripe, await request.body(), request.headers.get("stripe-signature"))
    return {"ok": True}


@router.post("/platform/mercadopago")
async def platform_mp(request: Request):
    await run_in_threadpool(_platform_mp, *await _mp_args(request))
    return {"ok": True}


@router.post("/stripe/{clinic_id}")
async def clinic_stripe(clinic_id: uuid.UUID, request: Request):
    await run_in_threadpool(_clinic_stripe, clinic_id, await request.body(), request.headers.get("stripe-signature"))
    return {"ok": True}


@router.post("/mercadopago/{clinic_id}")
async def clinic_mp(clinic_id: uuid.UUID, request: Request):
    await run_in_threadpool(_clinic_mp, clinic_id, *await _mp_args(request))
    return {"ok": True}


# ------------------------------------------------------------------ WhatsApp
RANK = {"sent": 1, "delivered": 2, "read": 3}


def _whatsapp(clinic_id: uuid.UUID, body: bytes, signature: str | None) -> None:
    with clinic_session(clinic_id) as db:
        clinic, config = _config(db, clinic_id, "whatsapp")
        expected = "sha256=" + hmac.new(config.get("app_secret", "").encode(), body, hashlib.sha256).hexdigest()
        if not config.get("app_secret") or not hmac.compare_digest(expected, signature or ""):
            raise BAD_SIGNATURE
        for entry in json.loads(body).get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                if change.get("field") == "message_template_status_update":
                    for rule in db.scalars(select(ReminderRule).where(ReminderRule.whatsapp_template == value.get("message_template_name"))):
                        rule.whatsapp_status = value.get("event")
                for status in value.get("statuses", []):
                    msg = db.scalar(select(ReminderMessage).where(ReminderMessage.provider_id == status.get("id")))
                    if msg and status["status"] == "failed":
                        msg.status = "failed"
                        msg.error = (status.get("errors") or [{}])[0].get("title", "O WhatsApp não entregou a mensagem.")
                    elif msg and RANK.get(status["status"], 0) > RANK.get(msg.status, 9):
                        msg.status = status["status"]
                for incoming in value.get("messages", []):
                    text = (incoming.get("text") or {}).get("body", "").strip().upper()
                    if text in ("SAIR", "PARAR", "CANCELAR MENSAGENS"):
                        number = incoming.get("from", "")
                        # Celulares brasileiros podem chegar sem o nono dígito.
                        options = {number, number[:4] + "9" + number[4:] if len(number) == 12 else number}
                        for p in db.scalars(select(Patient).where(Patient.whatsapp.in_(options), Patient.whatsapp_consent)):
                            record_consent(db, p, "whatsapp", False, "whatsapp")
                            notify(db, clinic.id, "Paciente parou os lembretes", f"{p.full_name} pediu para não receber mais mensagens por WhatsApp.",
                                   f"/pacientes/{p.id}", p.professional_id)
        db.commit()


@router.get("/whatsapp/{clinic_id}")
def whatsapp_verify(clinic_id: uuid.UUID, request: Request):
    q = request.query_params
    with clinic_session(clinic_id) as db:
        _, config = _config(db, clinic_id, "whatsapp")
        token = config.get("verify_token", "")
        if q.get("hub.mode") != "subscribe" or not token or not hmac.compare_digest(token.encode(), q.get("hub.verify_token", "").encode()):
            raise BAD_SIGNATURE
    return Response(q.get("hub.challenge", ""), media_type="text/plain")


@router.post("/whatsapp/{clinic_id}")
async def whatsapp(clinic_id: uuid.UUID, request: Request):
    await run_in_threadpool(_whatsapp, clinic_id, await request.body(), request.headers.get("x-hub-signature-256"))
    return {"ok": True}
