"""Portal do paciente: cada rota filtra pelo paciente vinculado ao login."""
import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.finance import online_providers, start_checkout
from app.api.patients import Address, export_data, patient_view, record_consent
from app.core.config import settings
from app.core.deps import Ctx, PatientUser
from app.core.errors import AppError, not_found
from app.core.validators import Phone, Time
from app.models import Appointment, ChangeRequest, Patient, Payment
from app.services.notify import notify
from app.services.scheduling import to_utc
from app.services.views import payment_status

router = APIRouter(prefix="/portal", tags=["Portal do paciente"])


class RequestIn(BaseModel):
    kind: Literal["reschedule", "cancel"]
    message: str | None = Field(None, max_length=500)
    day: date | None = None
    start: Time | None = None


class ProfileIn(BaseModel):
    phone: Phone = None
    whatsapp: Phone = None
    address: Address


class ConsentIn(BaseModel):
    kind: Literal["whatsapp", "email"]
    granted: bool


class CheckoutIn(BaseModel):
    provider: Literal["stripe", "mercadopago"]


def me(ctx: Ctx) -> Patient:
    return ctx.db.get(Patient, ctx.user.patient_id)


def _appointment(a: Appointment, ctx: Ctx, pending: set) -> dict:
    return {"id": a.id, "starts_at": a.starts_at.astimezone(ctx.tz), "ends_at": a.ends_at.astimezone(ctx.tz), "modality": a.modality,
            "meeting_url": a.meeting_url if a.status == "scheduled" else None, "status": a.status,
            "professional": {"name": a.professional.user.name, "crp": a.professional.crp}, "request_pending": a.id in pending}


@router.get("/home")
def home(ctx: Ctx = PatientUser):
    p, now = me(ctx), datetime.now(UTC)
    pending = set(ctx.db.scalars(select(ChangeRequest.appointment_id).where(ChangeRequest.patient_id == p.id, ChangeRequest.status == "pending")))
    base = select(Appointment).where(Appointment.patient_id == p.id)
    upcoming = ctx.db.scalars(base.where(Appointment.status == "scheduled", Appointment.ends_at > now).order_by(Appointment.starts_at).limit(20))
    past = ctx.db.scalars(base.where((Appointment.status != "scheduled") | (Appointment.ends_at <= now)).order_by(Appointment.starts_at.desc()).limit(30))
    c = ctx.clinic
    return {"upcoming": [_appointment(a, ctx, pending) for a in upcoming], "past": [_appointment(a, ctx, pending) for a in past],
            "clinic": {"name": c.name, "phone": c.phone, "email": c.email, "address": c.address}}


@router.post("/appointments/{appointment_id}/requests", status_code=201)
def request_change(appointment_id: uuid.UUID, body: RequestIn, ctx: Ctx = PatientUser):
    p, appt = me(ctx), ctx.db.get(Appointment, appointment_id)
    if not appt or appt.patient_id != p.id:
        raise not_found("Sessão")
    if appt.status != "scheduled" or appt.starts_at <= datetime.now(UTC):
        raise AppError(422, "not_scheduled", "Esta sessão não pode mais ser alterada.")
    preferred = to_utc(body.day, body.start, ctx.tz) if body.day and body.start else None
    ctx.db.add(ChangeRequest(clinic_id=ctx.clinic.id, appointment_id=appt.id, patient_id=p.id, kind=body.kind,
                             message=body.message, preferred_at=preferred, status="pending"))
    try:
        ctx.db.flush()
    except IntegrityError:
        ctx.db.rollback()
        raise AppError(409, "already_requested", "Você já enviou um pedido para esta sessão. Aguarde a resposta.") from None
    what = "cancelamento" if body.kind == "cancel" else "reagendamento"
    notify(ctx.db, ctx.clinic.id, f"Pedido de {what}", f"{p.full_name}, sessão de {appt.starts_at.astimezone(ctx.tz):%d/%m às %H:%M}",
           "/agenda?pedidos=1", appt.professional_id)
    ctx.audit(f"portal.{body.kind}_requested", "appointment", appt.id)
    ctx.db.commit()
    return {"ok": True}


@router.get("/payments")
def payments(ctx: Ctx = PatientUser):
    p, today = me(ctx), ctx.today()
    rows = ctx.db.scalars(select(Payment).where(Payment.patient_id == p.id, Payment.status != "canceled", Payment.amount_cents > 0)
                          .order_by(Payment.due_date.desc()).limit(100)).all()
    return {"items": [{"id": x.id, "session_at": x.appointment.starts_at.astimezone(ctx.tz), "amount_cents": x.amount_cents,
                       "status": payment_status(x, today), "paid_on": x.paid_on, "method": x.method, "due_date": x.due_date} for x in rows],
            "open_cents": sum(x.amount_cents for x in rows if x.status == "pending" and x.due_date <= today),
            "providers": online_providers(ctx)}


@router.post("/payments/{payment_id}/checkout")
def checkout(payment_id: uuid.UUID, body: CheckoutIn, ctx: Ctx = PatientUser):
    payment = ctx.db.get(Payment, payment_id)
    if not payment or payment.patient_id != ctx.user.patient_id:
        raise not_found("Pagamento")
    return {"url": start_checkout(ctx, payment, body.provider, f"{settings.app_url}/portal/pagamentos")}


@router.get("/profile")
def profile(ctx: Ctx = PatientUser):
    view = patient_view(ctx, me(ctx), full=True)
    return {k: view[k] for k in ("full_name", "cpf", "birth_date", "phone", "whatsapp", "email", "address", "consents")}


@router.put("/profile")
def update_profile(body: ProfileIn, ctx: Ctx = PatientUser):
    p = me(ctx)
    reset = p.whatsapp != body.whatsapp and p.whatsapp_consent
    p.phone, p.whatsapp = body.phone, body.whatsapp
    address = body.address.model_dump()
    p.address = ctx.vault.encrypt(address if any(address.values()) else None, "address", p.id)
    if reset and not body.whatsapp:
        record_consent(ctx.db, p, "whatsapp", False, "portal", ctx.user.id)
    ctx.audit("portal.profile_updated", "patient", p.id)
    notify(ctx.db, ctx.clinic.id, "Cadastro atualizado", f"{p.full_name} atualizou os próprios dados.", f"/pacientes/{p.id}")
    ctx.db.commit()
    return {"ok": True}


@router.post("/consents")
def consent(body: ConsentIn, ctx: Ctx = PatientUser):
    p = me(ctx)
    if body.granted and not getattr(p, body.kind):
        raise AppError(422, "missing_contact", "Informe o contato antes de autorizar mensagens.")
    record_consent(ctx.db, p, body.kind, body.granted, "portal", ctx.user.id)
    ctx.audit("consent.recorded", "patient", p.id, kind=body.kind, granted=body.granted)
    ctx.db.commit()
    return {"ok": True}


@router.get("/export")
def export(ctx: Ctx = PatientUser):
    data = export_data(ctx, me(ctx))
    ctx.audit("patient.exported", "patient", ctx.user.patient_id)
    ctx.db.commit()
    return data
