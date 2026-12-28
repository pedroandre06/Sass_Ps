import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import Admin, Ctx, Staff, count, fetch
from app.core.errors import AppError, forbidden
from app.core.validators import Phone, WorkingHours
from app.models import Appointment, Clinic, Patient, Professional, User
from app.services import accounts, stats

router = APIRouter(tags=["Equipe"])


class MemberIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    phone: Phone = None
    role: Literal["admin", "psychologist", "receptionist"]
    crp: str | None = Field(None, max_length=20)
    specialty: str | None = Field(None, max_length=160)


class InviteIn(MemberIn):
    email: EmailStr


class MemberUpdate(MemberIn):
    active: bool = True


class HoursIn(BaseModel):
    working_hours: WorkingHours | None = None  # vazio volta ao horário da clínica


def _check_role(body: MemberIn) -> str | None:
    crp = (body.crp or "").strip() or None
    if body.role == "psychologist" and not crp:
        raise AppError(422, "crp_required", "Informe o CRP do profissional.")
    if body.role == "receptionist" and crp:
        raise AppError(422, "crp_not_allowed", "A recepção não tem registro profissional no sistema.")
    return crp


def _check_limit(ctx: Ctx) -> None:
    limit = ctx.subscription.plan.max_professionals
    if limit is None:
        return
    ctx.db.scalar(select(Clinic.id).where(Clinic.id == ctx.clinic.id).with_for_update())
    if count(ctx.db, select(Professional.id).where(Professional.clinic_id == ctx.clinic.id, Professional.active)) >= limit:
        raise AppError(402, "professional_limit", f"Seu plano permite {limit} profissional.")


def _attach_professional(ctx: Ctx, user: User, crp: str, specialty: str | None) -> None:
    prof = ctx.db.scalar(select(Professional).where(Professional.user_id == user.id))
    if ctx.db.scalar(select(exists().where(Professional.clinic_id == ctx.clinic.id, Professional.crp == crp,
                                           Professional.user_id != user.id))):
        raise AppError(409, "crp_taken", "Já existe um profissional com este CRP.")
    if not prof or not prof.active:
        _check_limit(ctx)
    if not prof:
        used = count(ctx.db, select(Professional.id).where(Professional.clinic_id == ctx.clinic.id))
        prof = Professional(clinic_id=ctx.clinic.id, user_id=user.id, color=used % 6, crp=crp)
        ctx.db.add(prof)
    prof.crp, prof.specialty, prof.active = crp, specialty, True


@router.get("/professionals")
def professionals(ctx: Ctx = Staff):
    rows = ctx.db.scalars(select(Professional).where(Professional.clinic_id == ctx.clinic.id).join(User, User.id == Professional.user_id)
                          .order_by(User.name)).all()
    return [{"id": p.id, "name": p.user.name, "crp": p.crp, "specialty": p.specialty, "color": p.color, "active": p.active,
             "working_hours": p.working_hours or ctx.clinic.working_hours} for p in rows]


@router.get("/professionals/{professional_id}")
def professional_detail(professional_id: uuid.UUID, ctx: Ctx = Staff):
    if ctx.role == "receptionist" or (ctx.own_only and ctx.own_only != professional_id):
        raise forbidden()
    p, today = fetch(ctx, Professional, professional_id, "Profissional"), ctx.today()
    start, end = today.replace(day=1), stats.month_end(today)
    linked = ctx.db.execute(select(Patient.id, Patient.full_name, Patient.status).where(Patient.professional_id == p.id)
                            .order_by(Patient.full_name)).all()
    return {"id": p.id, "name": p.user.name, "email": p.user.email, "phone": p.user.phone, "crp": p.crp,
            "specialty": p.specialty, "active": p.active, "color": p.color,
            "working_hours": p.working_hours or ctx.clinic.working_hours, "custom_hours": p.working_hours is not None,
            "google_connected": p.google_tokens is not None,
            "patients": [{"id": i, "name": n, "status": s} for i, n, s in linked],
            "month": {"sessions": stats.sessions(ctx.db, ctx.clinic, start, end, p.id),
                      "received_cents": stats.received(ctx.db, ctx.clinic, start, end, p.id),
                      "open": stats.open_amounts(ctx.db, ctx.clinic, today, p.id)}}


@router.put("/professionals/{professional_id}/hours")
def set_hours(professional_id: uuid.UUID, body: HoursIn, ctx: Ctx = Staff):
    prof = fetch(ctx, Professional, professional_id, "Profissional")
    if ctx.role != "admin" and (not ctx.professional or ctx.professional.id != prof.id):
        raise forbidden()
    prof.working_hours = body.working_hours
    ctx.audit("professional.hours", "professional", prof.id)
    ctx.db.commit()
    return {"ok": True}


@router.get("/team")
def team(ctx: Ctx = Admin):
    profs = {p.user_id: p for p in ctx.db.scalars(select(Professional).where(Professional.clinic_id == ctx.clinic.id))}
    users = ctx.db.scalars(select(User).where(User.clinic_id == ctx.clinic.id, User.role != "patient").order_by(User.name)).all()
    out = []
    for u in users:
        p = profs.get(u.id)
        out.append({"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "role": u.role, "active": u.active,
                    "pending": u.password_hash is None, "last_login_at": u.last_login_at, "totp_enabled": u.totp_enabled,
                    "professional": None if not p else {"id": p.id, "crp": p.crp, "specialty": p.specialty, "active": p.active}})
    return out


@router.post("/team", status_code=201)
def invite(body: InviteIn, ctx: Ctx = Admin):
    ctx.require_feature("team")
    crp = _check_role(body)
    if count(ctx.db, select(User.id).where(func.lower(User.email) == body.email.lower(), User.role != "patient",
                                           User.clinic_id == ctx.clinic.id)):
        raise AppError(409, "email_taken", "Este e-mail já faz parte da equipe.")
    user = User(clinic_id=ctx.clinic.id, role=body.role, name=body.name, email=body.email.lower(), phone=body.phone)
    ctx.db.add(user)
    try:
        ctx.db.flush()
    except IntegrityError:
        ctx.db.rollback()
        raise AppError(409, "email_taken", "Este e-mail já é usado em outra conta. Informe outro e-mail.") from None
    if crp:
        _attach_professional(ctx, user, crp, body.specialty)
    ctx.audit("team.invited", "user", user.id, role=body.role)
    return accounts.send_invite(ctx.db, user, ctx.clinic)


def _member(ctx: Ctx, user_id: uuid.UUID) -> User:
    user = fetch(ctx, User, user_id, "Usuário")
    if user.role == "patient":
        raise forbidden()
    return user


@router.put("/team/{user_id}")
def update_member(user_id: uuid.UUID, body: MemberUpdate, ctx: Ctx = Admin):
    user = _member(ctx, user_id)
    crp = _check_role(body)
    if user.id == ctx.user.id and (body.role != "admin" or not body.active):
        raise AppError(422, "self_lockout", "Você não pode remover o próprio acesso de administrador.")
    if body.active and not user.active:
        ctx.require_feature("team")
    prof = ctx.db.scalar(select(Professional).where(Professional.user_id == user.id))
    if prof and prof.active and (not body.active or not crp):
        if ctx.db.scalar(select(exists().where(Appointment.professional_id == prof.id, Appointment.status == "scheduled",
                                               Appointment.starts_at > func.now()))):
            raise AppError(409, "has_sessions", "Este profissional ainda tem sessões futuras. Cancele ou conclua antes.")
        prof.active = False
    elif crp and body.active:
        _attach_professional(ctx, user, crp, body.specialty)
    if user.role != body.role or not body.active:
        accounts.revoke_sessions(ctx.db, user.id)
    user.name, user.phone, user.role, user.active = body.name, body.phone, body.role, body.active
    ctx.audit("team.updated", "user", user.id, role=body.role, active=body.active)
    ctx.db.commit()
    return {"ok": True}


@router.post("/team/{user_id}/invite")
def resend(user_id: uuid.UUID, ctx: Ctx = Admin):
    user = _member(ctx, user_id)
    ctx.audit("team.invited", "user", user.id)
    return accounts.send_invite(ctx.db, user, ctx.clinic)
