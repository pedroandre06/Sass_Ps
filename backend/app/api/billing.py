import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.core.deps import Admin, Ctx, PlatformAdmin, count, subscription_state
from app.core.errors import AppError, not_found
from app.models import Appointment, Clinic, Patient, Plan, Professional, Subscription, User
from app.services import gateways

router = APIRouter(tags=["Assinatura"])
platform = APIRouter(prefix="/platform", tags=["Plataforma"])
FEATURES = ["reminders", "reports", "portal", "online_payments", "google_calendar", "team"]


def plan_view(p: Plan) -> dict:
    return {c.key: getattr(p, c.key) for c in Plan.__table__.columns}


def _plans(db) -> list[dict]:
    return [plan_view(p) for p in db.scalars(select(Plan).order_by(Plan.position))]


@router.get("/plans")
def public_plans():
    with SessionLocal() as db:
        return _plans(db)


def usage(db, clinic_id) -> dict:
    return {"patients": count(db, select(Patient.id).where(Patient.clinic_id == clinic_id, Patient.status == "active")),
            "professionals": count(db, select(Professional.id).where(Professional.clinic_id == clinic_id, Professional.active))}


class PlanIn(BaseModel):
    plan: str
    provider: Literal["stripe", "mercadopago"] | None = None


def _target(ctx: Ctx, code: str) -> Plan:
    plan = ctx.db.get(Plan, code)
    if not plan:
        raise not_found("Plano")
    used = usage(ctx.db, ctx.clinic.id)
    if plan.max_patients is not None and used["patients"] > plan.max_patients:
        raise AppError(422, "over_limit", f"O plano {plan.name} aceita {plan.max_patients} pacientes ativos e você tem {used['patients']}.")
    if plan.max_professionals is not None and used["professionals"] > plan.max_professionals:
        raise AppError(422, "over_limit", f"O plano {plan.name} aceita {plan.max_professionals} profissional e você tem {used['professionals']}.")
    return plan


def _renewing(sub: Subscription) -> bool:
    return bool(sub.external_id) and sub.status in ("active", "past_due")


@router.get("/billing")
def billing(ctx: Ctx = Admin):
    s = ctx.subscription
    return {"plan": s.plan_code, "status": s.status, "state": subscription_state(s), "renewing": _renewing(s),
            "ends_at": s.trial_ends_at if s.status == "trial" else s.current_period_end, "provider": s.provider,
            "usage": usage(ctx.db, ctx.clinic.id), "plans": _plans(ctx.db), "providers": gateways.platform_providers()}


@router.post("/billing/checkout")
def subscribe(body: PlanIn, ctx: Ctx = Admin):
    plan = _target(ctx, body.plan)
    if _renewing(ctx.subscription):
        raise AppError(409, "already_subscribed", "Você já tem uma assinatura ativa. Use a troca de plano.")
    if body.provider not in gateways.platform_providers():
        raise AppError(422, "integration_missing", "A cobrança online ainda não está disponível. Fale com o suporte para assinar.")
    url = gateways.subscribe(ctx.subscription, plan, body.provider, ctx.user.email)
    ctx.audit("subscription.checkout", "plan", plan.code, provider=body.provider)
    ctx.db.commit()
    return {"url": url}


@router.post("/billing/plan")
def switch_plan(body: PlanIn, ctx: Ctx = Admin):
    plan, sub = _target(ctx, body.plan), ctx.subscription
    if _renewing(sub):
        gateways.change_plan(sub, plan)
    elif sub.status != "trial":
        raise AppError(422, "not_active", "Assine o plano escolhido para continuar.")
    sub.plan_code = plan.code
    ctx.audit("subscription.plan_changed", "plan", plan.code)
    ctx.db.commit()
    return {"ok": True}


@router.post("/billing/cancel")
def cancel(ctx: Ctx = Admin):
    sub = ctx.subscription
    if not _renewing(sub):
        raise AppError(422, "not_active", "Não há renovação automática para cancelar.")
    gateways.cancel_subscription(sub)
    sub.status = "canceled"
    ctx.audit("subscription.canceled")
    ctx.db.commit()
    return {"ok": True}


# -------------------------------------------------- painel do dono do SaaS
class SubscriptionIn(BaseModel):
    plan: str
    status: Literal["trial", "active", "past_due", "canceled"]
    until: date


class SuspendIn(BaseModel):
    suspended: bool


class PlanEdit(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field("", max_length=300)
    price_cents: int = Field(ge=0, le=10_000_000)
    max_professionals: int | None = Field(None, ge=1)
    max_patients: int | None = Field(None, ge=1)
    features: list[Literal["reminders", "reports", "portal", "online_payments", "google_calendar", "team"]]


@platform.get("/overview")
def overview(ctx: Ctx = PlatformAdmin):
    subs = ctx.db.execute(select(Subscription, Clinic).join(Clinic, Clinic.id == Subscription.clinic_id)).all()
    states = [subscription_state(s) for s, c in subs if not c.suspended]
    paying = [s for s, c in subs if s.status in ("active", "past_due") and subscription_state(s) in ("active", "grace") and not c.suspended]
    month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return {"clinics": len(subs), "trial": states.count("trial"), "paying": len(paying), "blocked": states.count("blocked"),
            "new_this_month": sum(c.created_at >= month for _, c in subs), "mrr_cents": sum(s.plan.price_cents for s in paying)}


@platform.get("/clinics")
def clinics(ctx: Ctx = PlatformAdmin, search: str = ""):
    """Só números de uso e contato do titular: nenhum dado de paciente aparece aqui."""
    per_clinic = lambda model, *cond: dict(ctx.db.execute(  # noqa: E731
        select(model.clinic_id, func.count()).where(*cond).group_by(model.clinic_id)).all())
    pats, profs = per_clinic(Patient, Patient.status == "active"), per_clinic(Professional, Professional.active)
    appts = per_clinic(Appointment, Appointment.starts_at > datetime.now(UTC) - timedelta(days=30), Appointment.starts_at <= datetime.now(UTC))
    owners = {}
    for u in ctx.db.scalars(select(User).where(User.role == "admin").order_by(User.created_at.desc())):
        owners[u.clinic_id] = u
    stmt = select(Subscription, Clinic).join(Clinic, Clinic.id == Subscription.clinic_id).order_by(Clinic.created_at.desc())
    if search.strip():
        stmt = stmt.where(func.unaccent(Clinic.name).ilike(func.unaccent(f"%{search.strip()}%")))
    return [{"id": c.id, "name": c.name, "created_at": c.created_at, "suspended": c.suspended, "plan": s.plan_code, "status": s.status,
             "state": subscription_state(s), "ends_at": s.trial_ends_at if s.status == "trial" else s.current_period_end, "provider": s.provider,
             "owner": {"name": owners[c.id].name, "email": owners[c.id].email} if c.id in owners else None,
             "patients": pats.get(c.id, 0), "professionals": profs.get(c.id, 0), "sessions_30d": appts.get(c.id, 0)}
            for s, c in ctx.db.execute(stmt).all()]


@platform.put("/clinics/{clinic_id}/subscription")
def edit_subscription(clinic_id: uuid.UUID, body: SubscriptionIn, ctx: Ctx = PlatformAdmin):
    sub = ctx.db.scalar(select(Subscription).where(Subscription.clinic_id == clinic_id))
    if not sub or not ctx.db.get(Plan, body.plan):
        raise not_found("Assinatura")
    until = datetime.combine(body.until, time(23, 59, 59), UTC)
    sub.plan_code, sub.status = body.plan, body.status
    if body.status == "trial":
        sub.trial_ends_at = until
    else:
        sub.current_period_end = until
    ctx.audit("platform.subscription", "clinic", clinic_id, plan=body.plan, status=body.status, until=str(body.until))
    ctx.db.commit()
    return {"ok": True}


@platform.put("/clinics/{clinic_id}/suspension")
def suspend(clinic_id: uuid.UUID, body: SuspendIn, ctx: Ctx = PlatformAdmin):
    clinic = ctx.db.get(Clinic, clinic_id)
    if not clinic:
        raise not_found("Clínica")
    clinic.suspended = body.suspended
    ctx.audit("platform.suspension", "clinic", clinic_id, suspended=body.suspended)
    ctx.db.commit()
    return {"ok": True}


@platform.put("/plans/{code}")
def edit_plan(code: str, body: PlanEdit, ctx: Ctx = PlatformAdmin):
    plan = ctx.db.get(Plan, code)
    if not plan:
        raise not_found("Plano")
    for field, value in body.model_dump().items():
        setattr(plan, field, value)
    ctx.audit("platform.plan", "plan", code, price_cents=body.price_cents)
    ctx.db.commit()
    return {"ok": True}
