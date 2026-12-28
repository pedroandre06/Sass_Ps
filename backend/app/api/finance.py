import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.config import settings
from app.core.deps import Ctx, Staff, count, fetch
from app.core.errors import AppError, not_found
from app.models import Patient, Payment
from app.services import gateways, stats
from app.services.integrations import is_ready, load_config
from app.services.views import payment_view

router = APIRouter(tags=["Financeiro"])


class PaymentIn(BaseModel):
    status: Literal["pending", "paid", "canceled", "refunded"]
    amount_cents: int = Field(ge=0, le=10_000_000)
    method: Literal["pix", "cash", "credit_card", "debit_card", "transfer"] | None = None
    paid_on: date | None = None
    due_date: date | None = None
    notes: str | None = Field(None, max_length=1000)


class CheckoutIn(BaseModel):
    provider: Literal["stripe", "mercadopago"]


@router.get("/payments")
def list_payments(ctx: Ctx = Staff, start: date | None = None, end: date | None = None, status: str | None = None,
                  patient_id: uuid.UUID | None = None, professional_id: uuid.UUID | None = None, search: str = "",
                  page: int = 1, size: int = 30):
    today = ctx.today()
    stmt = select(Payment).where(Payment.clinic_id == ctx.clinic.id)
    if prof := ctx.own_only or professional_id:
        stmt = stmt.where(Payment.professional_id == prof)
    if patient_id:
        stmt = stmt.where(Payment.patient_id == patient_id)
    if search.strip():
        stmt = stmt.join(Patient, Patient.id == Payment.patient_id).where(
            func.unaccent(Patient.full_name).ilike(func.unaccent(f"%{search.strip()}%")))
    if start:
        stmt = stmt.where(Payment.due_date >= start)
    if end:
        stmt = stmt.where(Payment.due_date <= end)
    if status == "overdue":
        stmt = stmt.where(Payment.status == "pending", Payment.due_date < today, Payment.amount_cents > 0)
    elif status == "pending":
        stmt = stmt.where(Payment.status == "pending", Payment.due_date >= today, Payment.amount_cents > 0)
    elif status:
        stmt = stmt.where(Payment.status == status)
    total_cents = ctx.db.scalar(select(func.coalesce(func.sum(stmt.subquery().c.amount_cents), 0)))
    size, page = min(max(size, 1), 100), max(page, 1)
    rows = ctx.db.scalars(stmt.order_by(Payment.due_date.desc(), Payment.id).offset((page - 1) * size).limit(size)).all()
    return {"items": [payment_view(p, today, ctx.tz) for p in rows], "total": count(ctx.db, stmt),
            "total_cents": int(total_cents), "page": page, "size": size}


def get_payment(ctx: Ctx, payment_id: uuid.UUID) -> Payment:
    payment = fetch(ctx, Payment, payment_id, "Pagamento")
    if ctx.own_only and payment.professional_id != ctx.own_only:
        raise not_found("Pagamento")
    return payment


@router.put("/payments/{payment_id}")
def update_payment(payment_id: uuid.UUID, body: PaymentIn, ctx: Ctx = Staff):
    payment = get_payment(ctx, payment_id)
    if body.status == "refunded" and payment.status not in ("paid", "refunded"):
        raise AppError(422, "not_paid", "Só é possível reembolsar um pagamento já recebido.")
    if body.status == "paid":
        if not body.method:
            raise AppError(422, "missing_method", "Informe a forma de pagamento.")
        if body.paid_on and body.paid_on > ctx.today():
            raise AppError(422, "future_date", "A data do pagamento não pode estar no futuro.")
        payment.method, payment.paid_on = body.method, body.paid_on or ctx.today()
    elif body.status != "refunded":
        payment.method = payment.paid_on = None
    before = payment.status
    payment.status, payment.amount_cents, payment.notes = body.status, body.amount_cents, body.notes
    payment.due_date = body.due_date or payment.due_date
    ctx.audit("payment.updated", "payment", payment.id, before=before, after=body.status, amount_cents=body.amount_cents)
    ctx.db.commit()
    return {"ok": True}


@router.get("/finance/summary")
def summary(month: date, ctx: Ctx = Staff, professional_id: uuid.UUID | None = None):
    start, prof, today = month.replace(day=1), ctx.own_only or professional_id, ctx.today()
    end, db, clinic = stats.month_end(start), ctx.db, ctx.clinic
    pending = select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
        Payment.clinic_id == clinic.id, Payment.status == "pending", Payment.due_date.between(start, end))
    if prof:
        pending = pending.where(Payment.professional_id == prof)
    data = {"receivable_cents": int(db.scalar(pending)), "open": stats.open_amounts(db, clinic, today, prof)}
    if ctx.role != "receptionist":  # a recepção cobra e registra, mas não vê o faturamento
        data |= {"received_cents": stats.received(db, clinic, start, end, prof),
                 "year_cents": stats.received(db, clinic, date(start.year, 1, 1), date(start.year, 12, 31), prof)}
    return data


@router.get("/finance/debtors")
def debtors(ctx: Ctx = Staff):
    stmt = select(Patient.id, Patient.full_name, Patient.whatsapp, func.sum(Payment.amount_cents), func.count(),
                  func.min(Payment.due_date)).join(Payment, Payment.patient_id == Patient.id).where(
        Payment.clinic_id == ctx.clinic.id, Payment.status == "pending", Payment.amount_cents > 0, Payment.due_date < ctx.today())
    if ctx.own_only:
        stmt = stmt.where(Payment.professional_id == ctx.own_only)
    rows = ctx.db.execute(stmt.group_by(Patient.id).order_by(func.sum(Payment.amount_cents).desc())).all()
    return [{"patient_id": i, "name": n, "whatsapp": w, "total_cents": int(t), "count": c, "oldest": o}
            for i, n, w, t, c, o in rows]


def online_providers(ctx: Ctx) -> list[str]:
    if "online_payments" not in ctx.subscription.plan.features:
        return []
    return [p for p in ("mercadopago", "stripe") if is_ready(load_config(ctx.db, ctx.clinic, p), p)]


def start_checkout(ctx: Ctx, payment: Payment, provider: str, back_url: str) -> str:
    ctx.require_feature("online_payments")
    if provider not in online_providers(ctx):
        raise AppError(422, "integration_missing", "Este meio de pagamento ainda não foi configurado.")
    if payment.status != "pending" or payment.amount_cents <= 0:
        raise AppError(422, "not_pending", "Este pagamento não está em aberto.")
    return gateways.session_checkout(payment, ctx.clinic.name, provider, load_config(ctx.db, ctx.clinic, provider), back_url)


@router.get("/payment-providers")
def providers(ctx: Ctx = Staff):
    return online_providers(ctx)


@router.post("/payments/{payment_id}/checkout")
def checkout(payment_id: uuid.UUID, body: CheckoutIn, ctx: Ctx = Staff):
    url = start_checkout(ctx, get_payment(ctx, payment_id), body.provider, f"{settings.app_url}/portal/pagamentos")
    ctx.audit("payment.link_created", "payment", payment_id, provider=body.provider)
    ctx.db.commit()
    return {"url": url}
