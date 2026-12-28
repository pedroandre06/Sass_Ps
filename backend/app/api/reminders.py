from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.deps import Admin, Ctx, Staff
from app.core.errors import AppError, not_found
from app.core.validators import Time
from app.models import Patient, ReminderMessage, ReminderRule
from app.services import reminders
from app.services.integrations import is_ready, load_config

router = APIRouter(prefix="/reminders", tags=["Lembretes"])
ORDER = ["before_long", "before_short", "same_day", "payment"]


class RuleIn(BaseModel):
    enabled: bool
    channels: list[Literal["whatsapp", "email"]]
    minutes_before: int | None = Field(None, ge=30, le=10080)
    send_time: Time | None = None
    days_after: int | None = Field(None, ge=0, le=60)
    repeat_days: int | None = Field(None, ge=1, le=60)
    max_sends: int = Field(1, ge=1, le=10)
    template: str = Field(min_length=10, max_length=1000)


def rule_view(r: ReminderRule) -> dict:
    name, _ = reminders.meta_template(r)
    return {"kind": r.kind, "enabled": r.enabled, "channels": r.channels, "minutes_before": r.minutes_before,
            "send_time": r.send_time, "days_after": r.days_after, "repeat_days": r.repeat_days, "max_sends": r.max_sends,
            "template": r.template, "whatsapp_status": r.whatsapp_status if r.whatsapp_template == name else None}


def get_rule(ctx: Ctx, kind: str) -> ReminderRule:
    rule = ctx.db.scalar(select(ReminderRule).where(ReminderRule.clinic_id == ctx.clinic.id, ReminderRule.kind == kind))
    if not rule:
        raise not_found("Lembrete")
    return rule


@router.get("/rules")
def rules(ctx: Ctx = Staff):
    rows = ctx.db.scalars(select(ReminderRule).where(ReminderRule.clinic_id == ctx.clinic.id)).all()
    return {"rules": [rule_view(r) for r in sorted(rows, key=lambda r: ORDER.index(r.kind))],
            "variables": reminders.VARIABLES, "email_ready": bool(settings.smtp_host),
            "whatsapp_ready": is_ready(load_config(ctx.db, ctx.clinic, "whatsapp"), "whatsapp")}


@router.put("/rules/{kind}")
def update_rule(kind: str, body: RuleIn, ctx: Ctx = Admin):
    ctx.require_feature("reminders")
    rule = get_rule(ctx, kind)
    reminders.used_variables(body.template)
    if body.enabled and not body.channels:
        raise AppError(422, "no_channel", "Escolha pelo menos um canal de envio.")
    if kind.startswith("before") and not body.minutes_before:
        raise AppError(422, "missing_time", "Informe a antecedência do lembrete.")
    if not kind.startswith("before") and not body.send_time:
        raise AppError(422, "missing_time", "Informe o horário de envio.")
    if kind == "payment" and body.days_after is None:
        raise AppError(422, "missing_time", "Informe quantos dias após o vencimento enviar.")
    for field, value in body.model_dump().items():
        setattr(rule, field, value)
    rule.channels = list(dict.fromkeys(body.channels))
    ctx.audit("reminder.updated", "reminder_rule", kind, enabled=body.enabled)
    ctx.db.commit()
    return rule_view(rule)


@router.post("/rules/{kind}/whatsapp-template")
def submit_template(kind: str, ctx: Ctx = Admin):
    ctx.require_feature("reminders")
    rule = get_rule(ctx, kind)
    reminders.submit_whatsapp_template(ctx.db, ctx.clinic, rule)
    ctx.db.commit()
    return rule_view(rule)


@router.get("/messages")
def messages(ctx: Ctx = Staff, status: str | None = None):
    stmt = select(ReminderMessage).where(ReminderMessage.clinic_id == ctx.clinic.id)
    if ctx.own_only:
        stmt = stmt.join(Patient, Patient.id == ReminderMessage.patient_id).where(Patient.professional_id == ctx.own_only)
    if status:
        stmt = stmt.where(ReminderMessage.status == status)
    rows = ctx.db.scalars(stmt.order_by(ReminderMessage.created_at.desc()).limit(100)).all()
    return [{"id": m.id, "kind": m.kind, "channel": m.channel, "status": m.status, "error": m.error, "body": m.body,
             "patient": {"id": m.patient_id, "name": m.patient.full_name}, "at": (m.sent_at or m.created_at).astimezone(ctx.tz)}
            for m in rows]
