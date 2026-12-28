import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.patients import get_patient
from app.core.deps import Ctx, Staff, fetch
from app.core.errors import AppError, forbidden, not_found
from app.core.validators import Time, Url
from app.models import Appointment, AppointmentEvent, ChangeRequest, Professional, User
from app.services import scheduling, stats
from app.services.views import appointment_view

router = APIRouter(prefix="/appointments", tags=["Agenda"])
requests_router = APIRouter(prefix="/change-requests", tags=["Agenda"])


class AppointmentIn(BaseModel):
    patient_id: uuid.UUID
    professional_id: uuid.UUID
    day: date
    start: Time
    duration: int = Field(50, ge=10, le=480)
    modality: Literal["in_person", "online"] = "in_person"
    meeting_url: Url = None
    price_cents: int = Field(ge=0, le=10_000_000)
    notes: str | None = Field(None, max_length=1000)
    recurrence: Literal["none", "weekly", "biweekly", "monthly"] = "none"
    count: int = Field(1, ge=1, le=52)
    skip_conflicts: bool = False
    force_hours: bool = False


class RescheduleIn(BaseModel):
    day: date
    start: Time
    duration: int | None = Field(None, ge=10, le=480)
    scope: Literal["one", "following"] = "one"
    force_hours: bool = False


class EditIn(BaseModel):
    modality: Literal["in_person", "online"]
    meeting_url: Url = None
    price_cents: int = Field(ge=0, le=10_000_000)
    notes: str | None = Field(None, max_length=1000)


class CancelIn(BaseModel):
    reason: str | None = Field(None, max_length=500)
    by: Literal["clinic", "patient"] = "clinic"
    scope: Literal["one", "following"] = "one"


class StatusIn(BaseModel):
    status: Literal["scheduled", "completed", "no_show"]


class ResolveIn(BaseModel):
    approve: bool
    day: date | None = None
    start: Time | None = None
    force_hours: bool = False


def get_appointment(ctx: Ctx, appointment_id: uuid.UUID) -> Appointment:
    appt = fetch(ctx, Appointment, appointment_id, "Agendamento")
    if ctx.own_only and appt.professional_id != ctx.own_only:
        raise not_found("Agendamento")
    return appt


@router.get("")
def list_appointments(start: date, end: date, ctx: Ctx = Staff, professional_id: uuid.UUID | None = None,
                      status: str | None = None):
    if not 0 <= (end - start).days <= 62:
        raise AppError(422, "invalid_range", "Consulte no máximo dois meses por vez.")
    a, b = stats.day_bounds(start, end, ctx.tz)
    stmt = select(Appointment).where(Appointment.clinic_id == ctx.clinic.id, Appointment.starts_at >= a,
                                     Appointment.starts_at < b)
    if prof := ctx.own_only or professional_id:
        stmt = stmt.where(Appointment.professional_id == prof)
    if status:
        stmt = stmt.where(Appointment.status == status)
    return [appointment_view(x, ctx.tz) for x in ctx.db.scalars(stmt.order_by(Appointment.starts_at))]


@router.post("", status_code=201)
def create(body: AppointmentIn, ctx: Ctx = Staff):
    patient = get_patient(ctx, body.patient_id)
    prof = fetch(ctx, Professional, body.professional_id, "Profissional")
    if ctx.own_only and prof.id != ctx.own_only:
        raise forbidden("Você só pode agendar na própria agenda.")
    created = scheduling.create(
        ctx.db, ctx.clinic, patient, prof, day=body.day, start=body.start, duration=body.duration,
        modality=body.modality, meeting_url=body.meeting_url, price_cents=body.price_cents, notes=body.notes,
        recurrence=body.recurrence, count=body.count, skip_conflicts=body.skip_conflicts,
        force_hours=body.force_hours, user_id=ctx.user.id)
    ctx.audit("appointment.created", "appointment", created[0].id, count=len(created))
    ctx.db.commit()
    return {"id": created[0].id, "created": len(created), "skipped": (body.count if body.recurrence != "none" else 1) - len(created)}


@router.get("/{appointment_id}")
def detail(appointment_id: uuid.UUID, ctx: Ctx = Staff):
    appt = get_appointment(ctx, appointment_id)
    events = ctx.db.execute(select(AppointmentEvent, User.name).outerjoin(User, User.id == AppointmentEvent.user_id)
                            .where(AppointmentEvent.appointment_id == appt.id).order_by(AppointmentEvent.created_at)).all()
    return appointment_view(appt, ctx.tz) | {"events": [
        {"kind": e.kind, "at": e.created_at.astimezone(ctx.tz), "by": name, "data": e.data} for e, name in events]}


@router.patch("/{appointment_id}")
def edit(appointment_id: uuid.UUID, body: EditIn, ctx: Ctx = Staff):
    appt = get_appointment(ctx, appointment_id)
    if appt.status == "canceled":
        raise AppError(422, "canceled", "Sessões canceladas não podem ser editadas.")
    if body.price_cents != appt.price_cents:
        if appt.payment.status in ("paid", "refunded"):
            raise AppError(422, "already_paid", "O pagamento já foi registrado. Ajuste o valor no financeiro.")
        appt.payment.amount_cents = body.price_cents
    appt.modality, appt.meeting_url, appt.price_cents, appt.notes = body.modality, body.meeting_url, body.price_cents, body.notes
    appt.google_dirty = True
    ctx.audit("appointment.updated", "appointment", appt.id)
    ctx.db.commit()
    return {"ok": True}


@router.post("/{appointment_id}/reschedule")
def reschedule(appointment_id: uuid.UUID, body: RescheduleIn, ctx: Ctx = Staff):
    moved = scheduling.reschedule(ctx.db, ctx.clinic, get_appointment(ctx, appointment_id), day=body.day, start=body.start,
                                  duration=body.duration, scope=body.scope, force_hours=body.force_hours, user_id=ctx.user.id)
    ctx.audit("appointment.rescheduled", "appointment", appointment_id, count=len(moved))
    ctx.db.commit()
    return {"moved": len(moved)}


@router.post("/{appointment_id}/cancel")
def cancel(appointment_id: uuid.UUID, body: CancelIn, ctx: Ctx = Staff):
    done = scheduling.cancel(ctx.db, get_appointment(ctx, appointment_id), reason=body.reason, by=body.by, scope=body.scope,
                             user_id=ctx.user.id)
    close_requests(ctx, [a.id for a in done])
    ctx.audit("appointment.canceled", "appointment", appointment_id, count=len(done))
    ctx.db.commit()
    return {"canceled": len(done), "paid_to_review": sum(a.payment.status == "paid" for a in done)}


@router.post("/{appointment_id}/status")
def set_status(appointment_id: uuid.UUID, body: StatusIn, ctx: Ctx = Staff):
    appt = get_appointment(ctx, appointment_id)
    scheduling.set_status(ctx.db, ctx.clinic, appt, body.status, ctx.user.id)
    ctx.audit("appointment.status", "appointment", appt.id, status=body.status)
    ctx.db.commit()
    return {"ok": True}


# ------------------------------------------------------- pedidos do portal
def close_requests(ctx: Ctx, ids: list) -> None:
    for req in ctx.db.scalars(select(ChangeRequest).where(ChangeRequest.appointment_id.in_(ids), ChangeRequest.status == "pending")):
        req.status, req.resolved_by, req.resolved_at = "approved", ctx.user.id, datetime.now(UTC)


@requests_router.get("")
def list_requests(ctx: Ctx = Staff):
    stmt = select(ChangeRequest).where(ChangeRequest.clinic_id == ctx.clinic.id, ChangeRequest.status == "pending")
    if ctx.own_only:
        stmt = stmt.join(Appointment, Appointment.id == ChangeRequest.appointment_id).where(Appointment.professional_id == ctx.own_only)
    return [{"id": r.id, "kind": r.kind, "message": r.message, "created_at": r.created_at,
             "preferred_at": r.preferred_at.astimezone(ctx.tz) if r.preferred_at else None,
             "appointment": appointment_view(r.appointment, ctx.tz)}
            for r in ctx.db.scalars(stmt.order_by(ChangeRequest.created_at))]


@requests_router.post("/{request_id}/resolve")
def resolve(request_id: uuid.UUID, body: ResolveIn, ctx: Ctx = Staff):
    req = fetch(ctx, ChangeRequest, request_id, "Pedido")
    appt = get_appointment(ctx, req.appointment_id)
    if req.status != "pending":
        raise AppError(409, "resolved", "Este pedido já foi respondido.")
    if body.approve and req.kind == "cancel":
        scheduling.cancel(ctx.db, appt, reason=req.message, by="patient", user_id=ctx.user.id)
    elif body.approve:
        if not body.day or not body.start:
            raise AppError(422, "missing_date", "Escolha a nova data e o horário.")
        scheduling.reschedule(ctx.db, ctx.clinic, appt, day=body.day, start=body.start, force_hours=body.force_hours,
                              user_id=ctx.user.id)
    req.status, req.resolved_by = "approved" if body.approve else "rejected", ctx.user.id
    req.resolved_at = datetime.now(UTC)
    ctx.audit(f"request.{req.status}", "appointment", appt.id, kind=req.kind)
    ctx.db.commit()
    return {"ok": True}
