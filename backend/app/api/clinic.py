from typing import Annotated, Literal
from zoneinfo import ZoneInfo, available_timezones

import httpx
from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select, update

from app.core.config import settings
from app.core.deps import Admin, Ctx, Staff
from app.core.errors import AppError, forbidden, not_found
from app.core.security import make_jwt, read_jwt
from app.core.validators import OptEmailInput, Phone, WorkingHours
from app.models import Appointment, AuditLog, Integration, Notification
from app.services import google
from app.services.integrations import FIELDS, is_ready, load_config, save_config

router = APIRouter(tags=["Configurações"])
METHODS = Literal["pix", "cash", "credit_card", "debit_card", "transfer"]


class ClinicIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    document: str | None = Field(None, max_length=20)
    phone: Phone = None
    email: Annotated[EmailStr | None, OptEmailInput] = None
    address: str | None = Field(None, max_length=500)
    timezone: str = "America/Sao_Paulo"
    default_duration: int = Field(50, ge=10, le=480)
    default_price_cents: int = Field(0, ge=0, le=10_000_000)
    working_hours: WorkingHours
    payment_methods: list[METHODS] = Field(min_length=1)
    charge_no_show: bool = False
    retention_years: int = Field(5, ge=5, le=50)

    @field_validator("timezone")
    @classmethod
    def valid_tz(cls, value):
        if value not in available_timezones():
            raise ValueError("Fuso horário inválido.")
        return value


@router.get("/clinic")
def get_clinic(ctx: Ctx = Admin):
    return {f: getattr(ctx.clinic, f) for f in ClinicIn.model_fields} | {"id": ctx.clinic.id}


@router.put("/clinic")
def update_clinic(body: ClinicIn, ctx: Ctx = Admin):
    for field, value in body.model_dump(mode="json").items():
        setattr(ctx.clinic, field, value)
    ctx.audit("clinic.updated", "clinic", ctx.clinic.id)
    ctx.db.commit()
    return {"ok": True}


# -------------------------------------------------------------- integrações
@router.get("/integrations")
def integrations(ctx: Ctx = Admin):
    out = {}
    for provider, fields in FIELDS.items():
        config = load_config(ctx.db, ctx.clinic, provider) or {}
        out[provider] = {"ready": is_ready(config, provider),
                         "fields": {f: {"secret": s, "filled": bool(config.get(f)), "value": None if s else config.get(f)}
                                    for f, s in fields.items()},
                         "webhook_url": f"{settings.app_url}/api/webhooks/{provider}/{ctx.clinic.id}"}
    return {"providers": out, "email_ready": bool(settings.smtp_host), "google_available": bool(settings.google_client_id)}


@router.put("/integrations/{provider}")
def save_integration(provider: str, values: dict[str, str], ctx: Ctx = Admin):
    if provider not in FIELDS:
        raise not_found("Integração")
    if any(len(v) > 1000 for v in values.values()):
        raise AppError(422, "too_long", "Uma das credenciais é longa demais.")
    save_config(ctx.db, ctx.clinic, provider, values)
    ctx.audit("integration.saved", "integration", provider)
    ctx.db.commit()
    return {"ok": True}


@router.delete("/integrations/{provider}")
def remove_integration(provider: str, ctx: Ctx = Admin):
    ctx.db.execute(delete(Integration).where(Integration.clinic_id == ctx.clinic.id, Integration.provider == provider))
    ctx.audit("integration.removed", "integration", provider)
    ctx.db.commit()
    return {"ok": True}


@router.post("/integrations/google/connect")
def google_connect(ctx: Ctx = Staff):
    ctx.require_feature("google_calendar")
    if not ctx.professional:
        raise forbidden("Só profissionais com agenda podem conectar o Google Calendar.")
    if not settings.google_client_id:
        raise AppError(422, "integration_missing", "O Google Calendar ainda não foi habilitado nesta instalação.")
    return {"url": google.consent_url(make_jwt("google", 10, sub=str(ctx.user.id)))}


@router.get("/integrations/google/callback", include_in_schema=False)
def google_callback(state: str = "", code: str = "", ctx: Ctx = Staff):
    claims, back = read_jwt(state, "google"), f"{settings.app_url}/configuracoes/minha-agenda"
    if not claims or claims["sub"] != str(ctx.user.id) or not code or not ctx.professional:
        return RedirectResponse(back + "?google=erro", 303)
    try:
        tokens = google.exchange_code(code)
    except (httpx.HTTPError, KeyError):
        return RedirectResponse(back + "?google=erro", 303)
    prof = ctx.professional
    prof.google_tokens = ctx.vault.encrypt(tokens, "google", prof.id)
    ctx.db.execute(update(Appointment).where(Appointment.professional_id == prof.id).values(google_dirty=True))
    ctx.audit("google.connected", "professional", prof.id)
    ctx.db.commit()
    return RedirectResponse(back + "?google=ok", 303)


@router.delete("/integrations/google/connection")
def google_disconnect(ctx: Ctx = Staff):
    if ctx.professional:
        ctx.professional.google_tokens = None
        ctx.audit("google.disconnected", "professional", ctx.professional.id)
        ctx.db.commit()
    return {"ok": True}


# ----------------------------------------------------- auditoria e avisos
@router.get("/audit")
def audit(ctx: Ctx = Admin, action: str = "", before: int | None = None):
    stmt = select(AuditLog).where(AuditLog.clinic_id == ctx.clinic.id)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action, autoescape=True))
    if before:
        stmt = stmt.where(AuditLog.id < before)
    rows = ctx.db.scalars(stmt.order_by(AuditLog.id.desc()).limit(50)).all()
    return [{"id": r.id, "action": r.action, "user": r.user_name, "entity": r.entity, "entity_id": r.entity_id, "ip": r.ip,
             "data": r.data, "at": r.created_at.astimezone(ZoneInfo(ctx.clinic.timezone))} for r in rows]


@router.get("/notifications")
def notifications(ctx: Ctx = Staff):
    rows = ctx.db.scalars(select(Notification).where(Notification.user_id == ctx.user.id)
                          .order_by(Notification.created_at.desc()).limit(30)).all()
    return [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "read": n.read_at is not None,
             "at": n.created_at.astimezone(ctx.tz)} for n in rows]


@router.post("/notifications/read")
def mark_read(ctx: Ctx = Staff):
    ctx.db.execute(update(Notification).where(Notification.user_id == ctx.user.id, Notification.read_at.is_(None))
                   .values(read_at=func.now()))
    ctx.db.commit()
    return {"ok": True}
