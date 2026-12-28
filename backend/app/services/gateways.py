"""Mercado Pago e Stripe por REST: cobrança de sessões e assinatura da plataforma."""
import hashlib
import hmac
import time
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.models import Payment, Plan, Subscription, WebhookEvent
from app.services import http
from app.services.formatting import br_date

STRIPE, MP = "https://api.stripe.com/v1", "https://api.mercadopago.com"


def call(method: str, url: str, token: str, **kwargs) -> dict:
    headers = {"Authorization": f"Bearer {token}", **kwargs.pop("headers", {})}
    try:
        with http.client() as client:
            res = client.request(method, url, headers=headers, **kwargs)
    except httpx.HTTPError as exc:
        raise AppError(502, "provider_error", "O provedor de pagamento não respondeu. Tente de novo em instantes.") from exc
    if not res.is_success:
        raise AppError(502, "provider_error", f"O provedor de pagamento recusou a operação ({res.status_code}). "
                       "Confira as credenciais da integração.")
    return res.json()


# ------------------------------------------------------ assinatura de webhook
def valid_stripe_signature(body: bytes, header: str | None, secret: str) -> bool:
    if not header or not secret:
        return False
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamp = next((v for k, v in parts if k == "t"), "")
    if not stamp.isdigit() or abs(time.time() - int(stamp)) > 300:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, v) for k, v in parts if k == "v1")


def valid_mp_signature(data_id: str, request_id: str | None, header: str | None, secret: str) -> bool:
    if not header or not secret:
        return False
    parts = dict(p.strip().split("=", 1) for p in header.split(",") if "=" in p)
    manifest = f"id:{data_id.lower()};" + (f"request-id:{request_id};" if request_id else "") + f"ts:{parts.get('ts', '')};"
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts.get("v1", ""))


def first_time(db: Session, source: str, event_id: str) -> bool:
    """Registra o evento na mesma transação do efeito; reenvios não repetem nada."""
    return db.scalar(insert(WebhookEvent).values(source=source, event_id=event_id)
                     .on_conflict_do_nothing(index_elements=["source", "event_id"]).returning(WebhookEvent.id)) is not None


# ---------------------------------------------------------- sessões avulsas
def session_checkout(payment: Payment, clinic_name: str, provider: str, config: dict, back_url: str) -> str:
    # O título aparece em faturas e e-mails: não menciona psicologia nem o paciente.
    title = f"Sessão de {br_date(payment.due_date)}"
    if provider == "stripe":
        data = {"mode": "payment", "client_reference_id": str(payment.id), "metadata[payment_id]": str(payment.id),
                "success_url": back_url + "?pagamento=concluido", "cancel_url": back_url,
                "line_items[0][quantity]": 1, "line_items[0][price_data][currency]": "brl",
                "line_items[0][price_data][unit_amount]": payment.amount_cents,
                "line_items[0][price_data][product_data][name]": title}
        return call("POST", f"{STRIPE}/checkout/sessions", config["secret_key"], data=data)["url"]
    body = {"items": [{"title": title, "quantity": 1, "currency_id": "BRL", "unit_price": payment.amount_cents / 100}],
            "external_reference": str(payment.id), "statement_descriptor": clinic_name[:13],
            "back_urls": {k: back_url for k in ("success", "pending", "failure")}}
    if back_url.startswith("https://"):
        body["auto_return"] = "approved"
    return call("POST", f"{MP}/checkout/preferences", config["access_token"], json=body)["init_point"]


def mp_payment(payment_id: str, token: str) -> dict:
    return call("GET", f"{MP}/v1/payments/{payment_id}", token)


# -------------------------------------------------- assinatura da plataforma
def platform_providers() -> list[str]:
    ready = []
    if settings.platform_stripe_secret_key and settings.platform_stripe_webhook_secret and settings.stripe_prices:
        ready.append("stripe")
    if settings.platform_mp_access_token and settings.platform_mp_webhook_secret:
        ready.append("mercadopago")
    return ready


def subscribe(sub: Subscription, plan: Plan, provider: str, email: str) -> str:
    back, reference = f"{settings.app_url}/configuracoes/assinatura", f"{sub.clinic_id}:{plan.code}"
    if provider == "stripe":
        price = settings.stripe_prices.get(plan.code)
        if not price:
            raise AppError(422, "price_missing", "Este plano ainda não tem preço cadastrado na Stripe.")
        data = {"mode": "subscription", "line_items[0][price]": price, "line_items[0][quantity]": 1,
                "client_reference_id": str(sub.clinic_id), "subscription_data[metadata][reference]": reference,
                "success_url": back + "?assinatura=concluida", "cancel_url": back}
        if sub.external_customer_id and sub.provider == "stripe":
            data["customer"] = sub.external_customer_id
        else:
            data["customer_email"] = email
        return call("POST", f"{STRIPE}/checkout/sessions", settings.platform_stripe_secret_key, data=data)["url"]
    body = {"reason": f"{settings.app_name} {plan.name}", "external_reference": reference, "payer_email": email,
            "back_url": back, "status": "pending",
            "auto_recurring": {"frequency": 1, "frequency_type": "months", "currency_id": "BRL",
                               "transaction_amount": plan.price_cents / 100}}
    return call("POST", f"{MP}/preapproval", settings.platform_mp_access_token, json=body)["init_point"]


def change_plan(sub: Subscription, plan: Plan) -> None:
    if sub.provider == "stripe":
        token, price = settings.platform_stripe_secret_key, settings.stripe_prices.get(plan.code)
        if not price:
            raise AppError(422, "price_missing", "Este plano ainda não tem preço cadastrado na Stripe.")
        remote = call("GET", f"{STRIPE}/subscriptions/{sub.external_id}", token)
        call("POST", f"{STRIPE}/subscriptions/{sub.external_id}", token, data={
            "items[0][id]": remote["items"]["data"][0]["id"], "items[0][price]": price,
            "metadata[reference]": f"{sub.clinic_id}:{plan.code}", "proration_behavior": "create_prorations"})
    else:
        call("PUT", f"{MP}/preapproval/{sub.external_id}", settings.platform_mp_access_token, json={
            "external_reference": f"{sub.clinic_id}:{plan.code}", "reason": f"{settings.app_name} {plan.name}",
            "auto_recurring": {"transaction_amount": plan.price_cents / 100, "currency_id": "BRL"}})


def cancel_subscription(sub: Subscription) -> None:
    """Interrompe a renovação; o acesso segue até o fim do período pago."""
    if sub.provider == "stripe":
        call("POST", f"{STRIPE}/subscriptions/{sub.external_id}", settings.platform_stripe_secret_key,
             data={"cancel_at_period_end": "true"})
    elif sub.provider == "mercadopago":
        call("PUT", f"{MP}/preapproval/{sub.external_id}", settings.platform_mp_access_token, json={"status": "cancelled"})


def read_stripe_subscription(sub_id: str) -> dict:
    """Consulta o estado atual em vez de confiar na ordem de chegada dos eventos."""
    r = call("GET", f"{STRIPE}/subscriptions/{sub_id}", settings.platform_stripe_secret_key)
    # Versões recentes da API trazem o fim do período no item da assinatura.
    end = r.get("current_period_end") or r["items"]["data"][0].get("current_period_end")
    status = {"active": "active", "trialing": "active", "past_due": "past_due"}.get(r["status"])
    if r["status"] == "incomplete":
        status = "ignore"
    if r.get("cancel_at_period_end") and status == "active":
        status = "canceled"
    return {"provider": "stripe", "external_id": r["id"], "customer": r.get("customer"), "status": status or "ended",
            "reference": r.get("metadata", {}).get("reference", ""),
            "period_end": datetime.fromtimestamp(end, UTC) if end else None}


def read_mp_subscription(sub_id: str) -> dict:
    r = call("GET", f"{MP}/preapproval/{sub_id}", settings.platform_mp_access_token)
    end = datetime.fromisoformat(r["next_payment_date"]) if r.get("next_payment_date") else None
    status = {"authorized": "active", "pending": "ignore", "paused": "canceled", "cancelled": "canceled"}[r["status"]]
    return {"provider": "mercadopago", "external_id": r["id"], "customer": str(r.get("payer_id") or ""),
            "status": status, "reference": r.get("external_reference") or "", "period_end": end}


def apply_subscription(db: Session, sub: Subscription, remote: dict, plan_code: str) -> None:
    if remote["status"] == "ignore":
        return
    # Evento atrasado de uma assinatura antiga não pode derrubar a atual.
    if sub.external_id and sub.external_id != remote["external_id"] and remote["status"] != "active":
        return
    if db.get(Plan, plan_code):
        sub.plan_code = plan_code
    sub.provider, sub.external_id = remote["provider"], remote["external_id"]
    sub.external_customer_id = remote["customer"]
    if remote["status"] == "ended":
        sub.status, sub.current_period_end = "canceled", datetime.now(UTC)
    else:
        sub.status = remote["status"]
        if remote["status"] != "canceled" or not sub.current_period_end:
            sub.current_period_end = remote["period_end"] or datetime.now(UTC) + timedelta(days=30)


def mark_paid(payment: Payment, provider: str, external_id: str, method: str | None, day: date) -> bool:
    """Falso quando já estava pago por outra via (possível pagamento em duplicidade)."""
    if payment.status == "paid":
        return payment.external_id == external_id
    payment.status, payment.provider, payment.external_id = "paid", provider, external_id
    payment.method, payment.paid_on = method, day
    return True
