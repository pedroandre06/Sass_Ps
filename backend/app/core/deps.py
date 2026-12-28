"""Contexto da requisição: sessão isolada, usuário, clínica, plano e auditoria."""
import uuid
from datetime import UTC, datetime, timedelta
from functools import cached_property
from zoneinfo import ZoneInfo

from fastapi import Depends, Request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import Vault
from app.core.db import SessionLocal, system_session
from app.core.errors import AppError, forbidden, not_found
from app.core.security import read_jwt
from app.models import AuditLog, Clinic, Professional, RateLimit, RefreshSession, Subscription, User

ACCESS_COOKIE, REFRESH_COOKIE, RECORDS_COOKIE = "alento_at", "alento_rt", "alento_rec"
GRACE_DAYS = 5
# Mesmo com a assinatura vencida, estas rotas continuam aceitando alterações.
ALWAYS_WRITABLE = ("/api/auth", "/api/billing", "/api/notifications", "/api/portal/consents", "/api/records/unlock")


def client_ip(request: Request) -> str:
    if settings.trust_proxy and (fwd := request.headers.get("x-forwarded-for")):
        return fwd.split(",")[-1].strip()[:64]
    return request.client.host if request.client else "-"


def rate_limit(key: str, limit: int, minutes: int) -> None:
    now = datetime.now(UTC)
    size = minutes * 60
    window = datetime.fromtimestamp(int(now.timestamp()) // size * size, UTC)
    with system_session() as db:
        stmt = insert(RateLimit).values(key=key[:200], window_start=window, count=1)
        stmt = stmt.on_conflict_do_update(index_elements=["key", "window_start"],
                                          set_={"count": RateLimit.count + 1}).returning(RateLimit.count)
        count = db.scalar(stmt)
        db.commit()
    if count > limit:
        raise AppError(429, "rate_limited", "Muitas tentativas. Aguarde alguns minutos e tente de novo.")


def subscription_state(sub: Subscription, now: datetime | None = None) -> str:
    """trial | active | grace (vencida, dentro da tolerância) | blocked"""
    now = now or datetime.now(UTC)
    if sub.status == "trial":
        return "trial" if sub.trial_ends_at and now < sub.trial_ends_at else "blocked"
    end = sub.current_period_end
    if sub.status == "canceled":
        return "active" if end and now < end else "blocked"
    if end is None:
        return "active" if sub.status == "active" else "blocked"
    if now < end and sub.status == "active":
        return "active"
    return "grace" if now < end + timedelta(days=GRACE_DAYS) else "blocked"


class Ctx:
    def __init__(self, db: Session, request: Request, user: User, session_id: uuid.UUID):
        self.db, self.request, self.user, self.session_id = db, request, user, session_id

    @cached_property
    def clinic(self) -> Clinic:
        return self.db.get(Clinic, self.user.clinic_id)

    @cached_property
    def subscription(self) -> Subscription:
        return self.db.scalar(select(Subscription).where(Subscription.clinic_id == self.user.clinic_id))

    @cached_property
    def professional(self) -> Professional | None:
        return self.db.scalar(select(Professional).where(Professional.user_id == self.user.id))

    @cached_property
    def vault(self) -> Vault:
        return Vault(self.clinic)

    @cached_property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.clinic.timezone)

    @property
    def role(self) -> str:
        return self.user.role

    @property
    def own_only(self) -> uuid.UUID | None:
        """Psicólogos enxergam só a própria carteira; devolve o id que limita as consultas."""
        if self.role != "psychologist":
            return None
        if not self.professional:
            raise forbidden("Seu cadastro profissional não foi encontrado.")
        return self.professional.id

    def today(self):
        return datetime.now(self.tz).date()

    def audit(self, action: str, entity: str | None = None, entity_id=None, **data) -> None:
        self.db.add(AuditLog(clinic_id=self.user.clinic_id, user_id=self.user.id, user_name=self.user.name,
                             action=action, entity=entity, entity_id=str(entity_id) if entity_id else None,
                             ip=client_ip(self.request), data=data))

    def require_feature(self, feature: str) -> None:
        if feature not in self.subscription.plan.features:
            raise AppError(402, "plan_feature", "Este recurso não faz parte do seu plano atual.", feature=feature)


def current(request: Request):
    claims = read_jwt(request.cookies.get(ACCESS_COOKIE), "access")
    if not claims:
        raise AppError(401, "unauthenticated", "Sua sessão expirou. Entre novamente.")
    clinic_id = uuid.UUID(claims["cid"]) if claims.get("cid") else None
    db = SessionLocal(info={"clinic_id": clinic_id} if clinic_id else {"system": True})
    try:
        user = db.get(User, uuid.UUID(claims["sub"]))
        session = db.get(RefreshSession, uuid.UUID(claims["sid"]))
        if not user or not user.active or not session or session.revoked_at:
            raise AppError(401, "unauthenticated", "Sua sessão foi encerrada. Entre novamente.")
        ctx = Ctx(db, request, user, session.id)
        if clinic_id:
            if ctx.clinic.suspended:
                raise AppError(403, "suspended", "Esta conta está suspensa. Fale com o suporte.")
            if (request.method not in ("GET", "HEAD") and not request.url.path.startswith(ALWAYS_WRITABLE)
                    and subscription_state(ctx.subscription) == "blocked"):
                raise AppError(402, "subscription_blocked",
                               "A assinatura venceu. Seus dados continuam disponíveis para consulta; "
                               "renove o plano para voltar a editar.")
        yield ctx
    finally:
        db.close()


def require(*roles: str, feature: str | None = None):
    def checker(ctx: Ctx = Depends(current)) -> Ctx:
        if ctx.role not in roles:
            raise forbidden()
        if feature:
            ctx.require_feature(feature)
        return ctx
    return checker


Staff = Depends(require("admin", "psychologist", "receptionist"))
Admin = Depends(require("admin"))
PatientUser = Depends(require("patient", feature="portal"))
PlatformAdmin = Depends(require("platform"))


def fetch(ctx: Ctx, model, entity_id, label: str):
    obj = ctx.db.get(model, entity_id)
    if not obj or obj.clinic_id != ctx.user.clinic_id:
        raise not_found(label)
    return obj


def count(db: Session, stmt) -> int:
    return db.scalar(select(func.count()).select_from(stmt.subquery()))
