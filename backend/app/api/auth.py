import time
import uuid
from datetime import UTC, datetime, timedelta

import pyotp
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.core.config import settings
from app.core.crypto import Vault
from app.core.db import system_session
from app.core.deps import REFRESH_COOKIE, Ctx, client_ip, current, rate_limit, subscription_state
from app.core.errors import AppError
from app.core.security import check_password_strength, hash_password, hash_token, verify_password
from app.models import AuditLog, Clinic, OneTimeToken, Professional, RefreshSession, User
from app.services import accounts
from app.services.mail import try_send

router = APIRouter(prefix="/auth", tags=["Autenticação"])


class SignupIn(BaseModel):
    clinic_name: str = Field(min_length=2, max_length=160)
    name: str = Field(min_length=3, max_length=160)
    email: EmailStr
    password: str = Field(max_length=200)
    plan: str = "profissional"
    crp: str | None = Field(None, max_length=20)  # vazio: administra sem atender
    accept_terms: bool


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)
    code: str | None = Field(None, max_length=10)
    portal: bool = False
    clinic_id: uuid.UUID | None = None


class ForgotIn(BaseModel):
    email: EmailStr
    portal: bool = False


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=200)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class CodeIn(BaseModel):
    password: str = Field(max_length=200)
    code: str | None = Field(None, max_length=10)


def _log(db, user: User, action: str, ip: str) -> None:
    db.add(AuditLog(clinic_id=user.clinic_id, user_id=user.id, user_name=user.name, action=action, ip=ip, data={}))


@router.post("/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response):
    ip = client_ip(request)
    rate_limit(f"signup:{ip}", 10, 60)
    if not body.accept_terms:
        raise AppError(422, "terms_required", "Aceite os termos de uso e a política de privacidade para continuar.")
    check_password_strength(body.password)
    with system_session() as db:
        if db.scalar(select(User.id).where(func.lower(User.email) == body.email.lower(), User.role != "patient")):
            raise AppError(409, "email_taken", "Já existe uma conta com este e-mail. Entre ou recupere a senha.")
        clinic = accounts.create_clinic(db, body.clinic_name, body.plan)
        clinic.email = body.email
        user = User(clinic_id=clinic.id, role="admin", name=body.name, email=body.email.lower(),
                    password_hash=hash_password(body.password), last_login_at=datetime.now(UTC))
        db.add(user)
        db.flush()
        if body.crp and body.crp.strip():
            db.add(Professional(clinic_id=clinic.id, user_id=user.id, crp=body.crp.strip()))
        db.add(AuditLog(clinic_id=clinic.id, user_id=user.id, user_name=user.name, action="account.created", ip=ip,
                        data={"terms_accepted": True}))
        accounts.open_session(db, response, user, ip, request.headers.get("user-agent"))
        db.commit()
    return {"ok": True}


def _check_totp(db, user: User, code: str | None) -> None:
    if not code:
        raise AppError(401, "code_required", "Digite o código de 6 dígitos do seu aplicativo autenticador.")
    clinic = db.get(Clinic, user.clinic_id)
    totp = pyotp.TOTP(Vault(clinic).decrypt(user.totp_secret, "totp", user.id))
    step = int(time.time()) // 30
    for candidate in (step - 1, step, step + 1):
        if pyotp.utils.strings_equal(totp.at(candidate * 30), code.strip()) and candidate > (user.totp_last_step or 0):
            user.totp_last_step = candidate  # o mesmo código não vale duas vezes
            return
    raise AppError(401, "invalid_code", "Código incorreto ou expirado.")


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    ip = client_ip(request)
    rate_limit(f"login:{ip}", 30, 15)
    invalid = AppError(401, "invalid_credentials", "E-mail ou senha incorretos.")
    now = datetime.now(UTC)
    with system_session() as db:
        stmt = select(User).where(func.lower(User.email) == body.email.lower(), User.active,
                                  User.role == "patient" if body.portal else User.role != "patient")
        if body.clinic_id:
            stmt = stmt.where(User.clinic_id == body.clinic_id)
        users = db.scalars(stmt).all()
        if not users:
            verify_password(body.password, None)
            raise invalid
        open_users = [u for u in users if not u.locked_until or u.locked_until < now]
        if not open_users:
            raise AppError(429, "locked", "Acesso bloqueado por 15 minutos após várias tentativas.")
        matches = [u for u in open_users if verify_password(body.password, u.password_hash)]
        if not matches:
            for user in open_users:
                user.failed_logins += 1
                if user.failed_logins >= 8:
                    user.failed_logins, user.locked_until = 0, now + timedelta(minutes=15)
                    _log(db, user, "login.locked", ip)
            db.commit()
            raise invalid
        if len(matches) > 1:  # mesmo e-mail e senha no portal de duas clínicas
            names = db.execute(select(Clinic.id, Clinic.name).where(Clinic.id.in_([u.clinic_id for u in matches])))
            raise AppError(409, "choose_clinic", "Escolha o consultório.",
                           clinics=[{"id": str(i), "name": n} for i, n in names])
        user = matches[0]
        if user.totp_enabled:
            try:
                _check_totp(db, user, body.code)
            except AppError as exc:
                if exc.code == "invalid_code":
                    user.failed_logins += 1
                    if user.failed_logins >= 8:
                        user.failed_logins, user.locked_until = 0, now + timedelta(minutes=15)
                    db.commit()
                raise
        user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
        accounts.open_session(db, response, user, ip, request.headers.get("user-agent"))
        _log(db, user, "login", ip)
        db.commit()
        return {"role": user.role}


@router.post("/refresh")
def refresh(request: Request, response: Response):
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise AppError(401, "unauthenticated", "Entre para continuar.")
    with system_session() as db:
        accounts.rotate_session(db, response, raw)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    if raw := request.cookies.get(REFRESH_COOKIE):
        with system_session() as db:
            session = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == hash_token(raw)))
            if session:
                session.revoked_at = datetime.now(UTC)
                db.commit()
    accounts.clear_cookies(response)
    return {"ok": True}


@router.post("/forgot")
def forgot(body: ForgotIn, request: Request):
    rate_limit(f"forgot:{client_ip(request)}", 10, 60)
    rate_limit(f"forgot:{body.email.lower()}", 4, 60)
    with system_session() as db:
        users = db.scalars(select(User).where(func.lower(User.email) == body.email.lower(), User.active,
                                              User.password_hash.is_not(None),
                                              User.role == "patient" if body.portal else User.role != "patient")).all()
        for user in users:
            raw = accounts.issue_token(db, user, "reset")
            db.commit()
            try_send(user.email, "Redefinição de senha",
                     f"Olá, {user.name.split()[0]}!\n\nRecebemos um pedido para redefinir sua senha. O link vale por 1 hora."
                     "\n\nSe não foi você, ignore este e-mail: sua senha continua a mesma.",
                     button=("Criar nova senha", f"{settings.app_url}/definir-senha#{raw}"))
    # A resposta é sempre a mesma, exista ou não a conta.
    return {"ok": True, "email_configured": bool(settings.smtp_host)}


@router.post("/reset")
def reset(body: ResetIn, request: Request):
    rate_limit(f"reset:{client_ip(request)}", 20, 60)
    check_password_strength(body.password)
    with system_session() as db:
        token = db.scalar(select(OneTimeToken).where(OneTimeToken.token_hash == hash_token(body.token)).with_for_update())
        if not token or token.used_at or token.expires_at < datetime.now(UTC):
            raise AppError(410, "token_expired", "Este link expirou ou já foi usado. Peça um novo.")
        user = db.get(User, token.user_id)
        user.password_hash, token.used_at = hash_password(body.password), datetime.now(UTC)
        user.failed_logins, user.locked_until = 0, None
        accounts.revoke_sessions(db, user.id)
        _log(db, user, f"password.{token.kind}", client_ip(request))
        db.commit()
        return {"portal": user.role == "patient"}


@router.get("/me")
def me(ctx: Ctx = Depends(current)):
    data = {"id": ctx.user.id, "name": ctx.user.name, "email": ctx.user.email, "role": ctx.role,
            "totp_enabled": ctx.user.totp_enabled}
    if ctx.user.clinic_id:
        sub, prof = ctx.subscription, ctx.professional
        data |= {
            "professional_id": prof.id if prof else None,
            "clinic": {"id": ctx.clinic.id, "name": ctx.clinic.name, "timezone": ctx.clinic.timezone,
                       "default_duration": ctx.clinic.default_duration, "payment_methods": ctx.clinic.payment_methods,
                       "default_price_cents": ctx.clinic.default_price_cents, "today": ctx.today()},
            "plan": {"code": sub.plan_code, "name": sub.plan.name, "features": sub.plan.features,
                     "state": subscription_state(sub),
                     "ends_at": sub.trial_ends_at if sub.status == "trial" else sub.current_period_end},
        }
    return data


@router.post("/password")
def change_password(body: PasswordIn, ctx: Ctx = Depends(current)):
    rate_limit(f"password:{ctx.user.id}", 10, 15)
    if not verify_password(body.current_password, ctx.user.password_hash):
        raise AppError(422, "invalid_credentials", "A senha atual está incorreta.")
    ctx.user.password_hash = hash_password(check_password_strength(body.new_password))
    accounts.revoke_sessions(ctx.db, ctx.user.id, except_id=ctx.session_id)
    ctx.audit("password.changed")
    ctx.db.commit()
    return {"ok": True}


@router.post("/2fa/setup")
def totp_setup(body: CodeIn, ctx: Ctx = Depends(current)):
    rate_limit(f"password:{ctx.user.id}", 10, 15)
    if not ctx.user.clinic_id or ctx.user.totp_enabled:
        raise AppError(422, "not_available", "A verificação em duas etapas já está ativa ou não está disponível.")
    if not verify_password(body.password, ctx.user.password_hash):
        raise AppError(422, "invalid_credentials", "Senha incorreta.")
    secret = pyotp.random_base32()
    ctx.user.totp_secret = ctx.vault.encrypt(secret, "totp", ctx.user.id)
    ctx.db.commit()
    return {"secret": secret, "uri": pyotp.TOTP(secret).provisioning_uri(name=ctx.user.email, issuer_name=settings.app_name)}


@router.post("/2fa/enable")
def totp_enable(body: CodeIn, ctx: Ctx = Depends(current)):
    rate_limit(f"password:{ctx.user.id}", 10, 15)
    if not ctx.user.totp_secret or not verify_password(body.password, ctx.user.password_hash):
        raise AppError(422, "invalid_credentials", "Senha incorreta.")
    _check_totp(ctx.db, ctx.user, body.code)
    ctx.user.totp_enabled = True
    accounts.revoke_sessions(ctx.db, ctx.user.id, except_id=ctx.session_id)
    ctx.audit("2fa.enabled")
    ctx.db.commit()
    return {"ok": True}


@router.post("/2fa/disable")
def totp_disable(body: CodeIn, ctx: Ctx = Depends(current)):
    rate_limit(f"password:{ctx.user.id}", 10, 15)
    if not ctx.user.totp_enabled or not verify_password(body.password, ctx.user.password_hash):
        raise AppError(422, "invalid_credentials", "Senha incorreta.")
    _check_totp(ctx.db, ctx.user, body.code)
    ctx.user.totp_enabled, ctx.user.totp_secret = False, None
    ctx.audit("2fa.disabled")
    ctx.db.commit()
    return {"ok": True}


@router.get("/sessions")
def sessions(ctx: Ctx = Depends(current)):
    rows = ctx.db.scalars(select(RefreshSession).where(
        RefreshSession.user_id == ctx.user.id, RefreshSession.revoked_at.is_(None),
        RefreshSession.expires_at > datetime.now(UTC)).order_by(RefreshSession.created_at.desc())).all()
    return [{"id": s.id, "ip": s.ip, "user_agent": s.user_agent, "created_at": s.created_at,
             "current": s.id == ctx.session_id} for s in rows]


@router.post("/sessions/revoke-others")
def revoke_others(ctx: Ctx = Depends(current)):
    accounts.revoke_sessions(ctx.db, ctx.user.id, except_id=ctx.session_id)
    ctx.audit("sessions.revoked")
    ctx.db.commit()
    return {"ok": True}
