import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import Ctx, Staff, count, fetch
from app.core.errors import AppError, forbidden, not_found
from app.core.validators import Cpf, OptEmailInput, Phone, digits
from app.models import (
    Appointment, AppointmentEvent, ChangeRequest, Consent, Patient, Payment, Professional, RecordEntry, User,
)
from app.services import accounts
from app.services.views import appointment_view, payment_view

router = APIRouter(prefix="/patients", tags=["Pacientes"])
TERM_VERSION = "2026-12"


class Address(BaseModel):
    zip: str = Field("", max_length=9)
    street: str = Field("", max_length=160)
    number: str = Field("", max_length=20)
    complement: str = Field("", max_length=80)
    district: str = Field("", max_length=80)
    city: str = Field("", max_length=80)
    state: str = Field("", max_length=2)


class PatientIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=160)
    cpf: Cpf = None
    birth_date: date | None = None
    phone: Phone = None
    whatsapp: Phone = None
    email: Annotated[EmailStr | None, OptEmailInput] = None
    address: Address = Address()
    professional_id: uuid.UUID
    price_cents: int = Field(0, ge=0, le=10_000_000)
    frequency: Literal["weekly", "biweekly", "monthly", "sporadic"] = "weekly"
    admin_notes: str | None = Field(None, max_length=4000)


class PatientCreate(PatientIn):
    data_consent: bool = False
    whatsapp_consent: bool = False
    email_consent: bool = False


class ConsentIn(BaseModel):
    kind: Literal["data", "whatsapp", "email"]
    granted: bool


class StatusIn(BaseModel):
    status: Literal["active", "inactive"]


class ToggleIn(BaseModel):
    enabled: bool


def get_patient(ctx: Ctx, patient_id: uuid.UUID) -> Patient:
    patient = fetch(ctx, Patient, patient_id, "Paciente")
    if ctx.own_only and patient.professional_id != ctx.own_only:
        raise not_found("Paciente")
    return patient


def patient_view(ctx: Ctx, p: Patient, full: bool = False) -> dict:
    data = {"id": p.id, "full_name": p.full_name, "phone": p.phone, "whatsapp": p.whatsapp, "email": p.email,
            "status": p.status, "frequency": p.frequency, "price_cents": p.price_cents, "created_at": p.created_at,
            "professional": {"id": p.professional_id, "name": p.professional.user.name, "color": p.professional.color}}
    if full:
        data |= {
            "cpf": ctx.vault.decrypt(p.cpf, "cpf", p.id), "birth_date": p.birth_date,
            "address": ctx.vault.decrypt(p.address, "address", p.id) or Address().model_dump(),
            "admin_notes": ctx.vault.decrypt(p.admin_notes, "admin_notes", p.id),
            "consents": {"data": p.data_consent, "whatsapp": p.whatsapp_consent, "email": p.email_consent},
            "notifications_enabled": p.notifications_enabled}
    return data


def _apply(ctx: Ctx, p: Patient, body: PatientIn) -> None:
    prof = fetch(ctx, Professional, body.professional_id, "Profissional")
    if ctx.own_only and prof.id != ctx.own_only:
        raise forbidden("Você só pode cadastrar pacientes sob sua responsabilidade.")
    if p.professional_id and p.professional_id != prof.id and ctx.role != "admin":
        raise forbidden("Só o administrador pode trocar o profissional responsável.")
    p.professional = prof
    for field in ("full_name", "birth_date", "phone", "whatsapp", "email", "price_cents", "frequency"):
        setattr(p, field, getattr(body, field))
    p.full_name = " ".join(p.full_name.split())
    p.cpf, p.cpf_index = ctx.vault.encrypt(body.cpf, "cpf", p.id), ctx.vault.blind_index(body.cpf)
    address = body.address.model_dump()
    p.address = ctx.vault.encrypt(address if any(address.values()) else None, "address", p.id)
    p.admin_notes = ctx.vault.encrypt(body.admin_notes, "admin_notes", p.id)


def _flush(ctx: Ctx) -> None:
    try:
        ctx.db.flush()
    except IntegrityError as exc:
        ctx.db.rollback()
        if "cpf_index" in str(exc.orig):
            raise AppError(409, "cpf_taken", "Já existe um paciente com este CPF.") from exc
        raise


def check_patient_limit(ctx: Ctx) -> None:
    limit = ctx.subscription.plan.max_patients
    if limit is None:
        return
    # Trava a assinatura para que dois cadastros simultâneos não passem do limite.
    ctx.db.refresh(ctx.subscription, with_for_update={"of": type(ctx.subscription)})
    if count(ctx.db, select(Patient.id).where(Patient.clinic_id == ctx.clinic.id, Patient.status == "active")) >= limit:
        raise AppError(402, "patient_limit", f"Seu plano permite até {limit} pacientes ativos.")


def record_consent(db, patient: Patient, kind: str, granted: bool, source: str, user_id=None) -> None:
    setattr(patient, f"{kind}_consent", granted)
    db.add(Consent(clinic_id=patient.clinic_id, patient_id=patient.id, kind=kind, granted=granted, source=source,
                   term_version=TERM_VERSION, recorded_by=user_id))


@router.get("")
def list_patients(ctx: Ctx = Staff, search: str = "", status: str | None = None,
                  professional_id: uuid.UUID | None = None, page: int = 1, size: int = 25):
    stmt = select(Patient).where(Patient.clinic_id == ctx.clinic.id)
    if ctx.own_only:
        stmt = stmt.where(Patient.professional_id == ctx.own_only)
    if professional_id:
        stmt = stmt.where(Patient.professional_id == professional_id)
    if status:
        stmt = stmt.where(Patient.status == status)
    if term := search.strip():
        number = digits(term)
        options = [func.unaccent(Patient.full_name).ilike(func.unaccent(f"%{term}%")), Patient.email.ilike(f"%{term}%")]
        if len(number) >= 4:
            options += [Patient.phone.contains(number), Patient.whatsapp.contains(number)]
        if len(number) == 11:
            options.append(Patient.cpf_index == ctx.vault.blind_index(number))
        stmt = stmt.where(or_(*options))
    size, page = min(max(size, 1), 100), max(page, 1)
    rows = ctx.db.scalars(stmt.order_by(Patient.full_name, Patient.id).offset((page - 1) * size).limit(size)).all()
    items = [patient_view(ctx, p) for p in rows]
    # Próxima sessão e saldo em atraso, em uma consulta cada.
    ids = [p.id for p in rows]
    nxt = dict(ctx.db.execute(select(Appointment.patient_id, func.min(Appointment.starts_at)).where(
        Appointment.patient_id.in_(ids), Appointment.status == "scheduled", Appointment.starts_at > func.now())
        .group_by(Appointment.patient_id)).all())
    owed = dict(ctx.db.execute(select(Payment.patient_id, func.sum(Payment.amount_cents)).where(
        Payment.patient_id.in_(ids), Payment.status == "pending", Payment.due_date < ctx.today())
        .group_by(Payment.patient_id)).all())
    for item in items:
        start = nxt.get(item["id"])
        item["next_session"] = start.astimezone(ctx.tz) if start else None
        item["overdue_cents"] = int(owed.get(item["id"], 0))
    return {"items": items, "total": count(ctx.db, stmt), "page": page, "size": size}


@router.post("", status_code=201)
def create_patient(body: PatientCreate, ctx: Ctx = Staff):
    check_patient_limit(ctx)
    p = Patient(id=uuid.uuid4(), clinic_id=ctx.clinic.id, status="active", notifications_enabled=True)
    _apply(ctx, p, body)
    ctx.db.add(p)
    _flush(ctx)
    for kind in ("data", "whatsapp", "email"):
        if getattr(body, f"{kind}_consent"):
            record_consent(ctx.db, p, kind, True, "staff", ctx.user.id)
    ctx.audit("patient.created", "patient", p.id)
    ctx.db.commit()
    return {"id": p.id}


@router.get("/{patient_id}")
def get_one(patient_id: uuid.UUID, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    ctx.audit("patient.viewed", "patient", p.id)
    portal = ctx.db.scalar(select(User).where(User.patient_id == p.id))
    ctx.db.commit()
    return patient_view(ctx, p, full=True) | {
        "portal": None if not portal else {"active": bool(portal.password_hash), "email": portal.email}}


@router.put("/{patient_id}")
def update_patient(patient_id: uuid.UUID, body: PatientIn, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    before = p.professional_id
    # Contato novo exige autorização nova: o consentimento valia para o anterior.
    changed = [k for k in ("whatsapp", "email") if getattr(p, k) != getattr(body, k) and getattr(p, f"{k}_consent")]
    _apply(ctx, p, body)
    for kind in changed:
        record_consent(ctx.db, p, kind, False, "staff", ctx.user.id)
    extra = {"professional_changed": True} if before != p.professional.id else {}
    ctx.audit("patient.updated", "patient", p.id, **extra)
    _flush(ctx)
    ctx.db.commit()
    return {"ok": True, "consent_reset": changed}


@router.get("/{patient_id}/overview")
def overview(patient_id: uuid.UUID, ctx: Ctx = Staff):
    p, now = get_patient(ctx, patient_id), func.now()
    appts = ctx.db.scalars(select(Appointment).where(Appointment.patient_id == p.id)
                           .order_by(Appointment.starts_at.desc()).limit(300)).all()
    upcoming = ctx.db.scalars(select(Appointment).where(
        Appointment.patient_id == p.id, Appointment.status == "scheduled", Appointment.starts_at > now)
        .order_by(Appointment.starts_at).limit(10)).all()
    payments = ctx.db.scalars(select(Payment).where(Payment.patient_id == p.id)
                              .order_by(Payment.due_date.desc()).limit(300)).all()
    today = ctx.today()
    total = lambda cond: int(ctx.db.scalar(select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(  # noqa: E731
        Payment.patient_id == p.id, *cond)))
    moves = ctx.db.execute(select(AppointmentEvent, Appointment.starts_at).join(Appointment).where(
        Appointment.patient_id == p.id, AppointmentEvent.kind == "rescheduled")
        .order_by(AppointmentEvent.created_at.desc()).limit(50)).all()
    return {
        "appointments": [appointment_view(a, ctx.tz) for a in appts],
        "upcoming": [appointment_view(a, ctx.tz) for a in upcoming],
        "payments": [payment_view(x, today, ctx.tz) for x in payments],
        "reschedules": [{"at": e.created_at, "before": e.data.get("before"), "after": e.data.get("after")} for e, _ in moves],
        "finance": {
            "paid_cents": total([Payment.status == "paid"]),
            "due_cents": total([Payment.status == "pending", Payment.due_date <= today]),
            "overdue_cents": total([Payment.status == "pending", Payment.due_date < today]),
            "future_cents": total([Payment.status == "pending", Payment.due_date > today])},
        "sessions": stats_for(ctx, p),
    }


def stats_for(ctx: Ctx, p: Patient) -> dict:
    found = dict(ctx.db.execute(select(Appointment.status, func.count()).where(
        Appointment.patient_id == p.id).group_by(Appointment.status)).all())
    done, missed = found.get("completed", 0), found.get("no_show", 0)
    return {"completed": done, "canceled": found.get("canceled", 0), "no_show": missed,
            "attendance_rate": round(100 * done / (done + missed), 1) if done + missed else None}


@router.post("/{patient_id}/status")
def change_status(patient_id: uuid.UUID, body: StatusIn, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    if body.status == p.status:
        return {"ok": True}
    if body.status == "active":
        check_patient_limit(ctx)
    elif ctx.db.scalar(select(exists().where(Appointment.patient_id == p.id, Appointment.status == "scheduled",
                                             Appointment.starts_at > func.now()))):
        raise AppError(409, "has_sessions", "Cancele as próximas sessões antes de inativar o paciente.")
    p.status = body.status
    ctx.audit(f"patient.{body.status}", "patient", p.id)
    ctx.db.commit()
    return {"ok": True}


@router.post("/{patient_id}/consents")
def set_consent(patient_id: uuid.UUID, body: ConsentIn, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    if body.granted and body.kind != "data" and not getattr(p, body.kind):
        raise AppError(422, "missing_contact", "Cadastre o contato do paciente antes de registrar a autorização.")
    record_consent(ctx.db, p, body.kind, body.granted, "staff", ctx.user.id)
    ctx.audit("consent.recorded", "patient", p.id, kind=body.kind, granted=body.granted)
    ctx.db.commit()
    return {"ok": True}


@router.get("/{patient_id}/consents")
def consent_history(patient_id: uuid.UUID, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    rows = ctx.db.scalars(select(Consent).where(Consent.patient_id == p.id).order_by(Consent.created_at.desc())).all()
    return [{"id": c.id, "kind": c.kind, "granted": c.granted, "source": c.source, "at": c.created_at} for c in rows]


@router.post("/{patient_id}/notifications")
def toggle_notifications(patient_id: uuid.UUID, body: ToggleIn, ctx: Ctx = Staff):
    get_patient(ctx, patient_id).notifications_enabled = body.enabled
    ctx.audit("patient.notifications", "patient", patient_id, enabled=body.enabled)
    ctx.db.commit()
    return {"ok": True}


@router.post("/{patient_id}/portal-invite")
def portal_invite(patient_id: uuid.UUID, ctx: Ctx = Staff):
    ctx.require_feature("portal")
    p = get_patient(ctx, patient_id)
    if not p.email:
        raise AppError(422, "missing_contact", "Cadastre o e-mail do paciente antes de enviar o convite.")
    user = ctx.db.scalar(select(User).where(User.patient_id == p.id))
    if user and user.password_hash:
        raise AppError(409, "already_active", "Este paciente já usa o portal.")
    if not user:
        user = User(clinic_id=ctx.clinic.id, role="patient", patient_id=p.id, name=p.full_name, email=p.email.lower())
        ctx.db.add(user)
    user.email, user.name = p.email.lower(), p.full_name
    try:
        ctx.db.flush()
    except IntegrityError:
        ctx.db.rollback()
        raise AppError(409, "email_taken", "Outro paciente da clínica já usa este e-mail no portal.") from None
    ctx.audit("portal.invited", "patient", p.id)
    return accounts.send_invite(ctx.db, user, ctx.clinic)


@router.delete("/{patient_id}/portal")
def portal_revoke(patient_id: uuid.UUID, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    if user := ctx.db.scalar(select(User).where(User.patient_id == p.id)):
        ctx.db.delete(user)
        ctx.audit("portal.revoked", "patient", p.id)
        ctx.db.commit()
    return {"ok": True}


def export_data(ctx: Ctx, p: Patient) -> dict:
    """Portabilidade (LGPD, art. 18). O prontuário é entregue à parte, pelo profissional responsável."""
    appts = ctx.db.scalars(select(Appointment).where(Appointment.patient_id == p.id).order_by(Appointment.starts_at)).all()
    consents = ctx.db.scalars(select(Consent).where(Consent.patient_id == p.id).order_by(Consent.created_at)).all()
    view = patient_view(ctx, p, full=True)
    view.pop("admin_notes")
    return {"cadastro": view,
            "sessoes": [{"inicio": a.starts_at.astimezone(ctx.tz), "situacao": a.status, "modalidade": a.modality,
                         "valor_centavos": a.price_cents, "pagamento": a.payment.status} for a in appts],
            "consentimentos": [{"tipo": c.kind, "autorizado": c.granted, "origem": c.source, "em": c.created_at}
                               for c in consents]}


@router.get("/{patient_id}/export")
def export_patient(patient_id: uuid.UUID, ctx: Ctx = Staff):
    p = get_patient(ctx, patient_id)
    data = export_data(ctx, p)
    ctx.audit("patient.exported", "patient", p.id)
    ctx.db.commit()
    return data


@router.delete("/{patient_id}")
def delete_patient(patient_id: uuid.UUID, ctx: Ctx = Staff):
    if ctx.role != "admin":
        raise forbidden("Só o administrador pode excluir pacientes.")
    p = get_patient(ctx, patient_id)
    if ctx.db.scalar(select(exists().where(RecordEntry.patient_id == p.id))) or \
            ctx.db.scalar(select(exists().where(Appointment.patient_id == p.id, Appointment.status == "completed"))):
        raise AppError(409, "retention", "Este paciente tem atendimentos registrados, que precisam ser guardados pelo "
                       f"prazo de {ctx.clinic.retention_years} anos. Você pode inativá-lo.")
    for model in (ChangeRequest, Payment, Appointment):
        for row in ctx.db.scalars(select(model).where(model.patient_id == p.id)):
            ctx.db.delete(row)
        ctx.db.flush()
    ctx.db.delete(p)
    ctx.audit("patient.deleted", "patient", p.id)
    ctx.db.commit()
    return {"ok": True}
