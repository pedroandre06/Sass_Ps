"""Contas, sessões e tokens de uso único."""
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import new_wrapped_key
from app.core.deps import ACCESS_COOKIE, RECORDS_COOKIE, REFRESH_COOKIE
from app.core.errors import AppError
from app.core.security import hash_token, make_jwt, new_token
from app.models import Clinic, OneTimeToken, Plan, RefreshSession, Subscription, User
from app.services.mail import try_send
from app.services.reminders import default_rules

DEFAULT_HOURS = {str(d): [["08:00", "12:00"], ["13:00", "18:00"]] for d in range(5)}


def create_clinic(db: Session, name: str, plan_code: str) -> Clinic:
    plan = db.get(Plan, plan_code)
    if not plan:
        raise AppError(422, "invalid_plan", "Plano inválido.")
    clinic_id = uuid.uuid4()
    clinic = Clinic(id=clinic_id, name=name, data_key=new_wrapped_key(clinic_id), working_hours=DEFAULT_HOURS,
                    payment_methods=["pix", "cash", "credit_card", "debit_card", "transfer"])
    db.add(clinic)
    db.flush()
    db.add(Subscription(clinic_id=clinic.id, plan_code=plan.code, status="trial",
                        trial_ends_at=datetime.now(UTC) + timedelta(days=settings.trial_days)))
    db.add_all(default_rules(clinic.id))
    return clinic


def _cookie(response: Response, name: str, value: str, path: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, path=path, httponly=True, samesite="lax",
                        secure=settings.is_production)


def set_access(response: Response, user: User, session: RefreshSession) -> None:
    token = make_jwt("access", settings.access_minutes, sub=str(user.id), sid=str(session.id),
                     cid=str(user.clinic_id) if user.clinic_id else None)
    _cookie(response, ACCESS_COOKIE, token, "/api", settings.access_minutes * 60)


def open_session(db: Session, response: Response, user: User, ip: str, agent: str | None) -> RefreshSession:
    raw, hashed = new_token()
    session = RefreshSession(user_id=user.id, clinic_id=user.clinic_id, token_hash=hashed, ip=ip,
                             user_agent=(agent or "")[:300],
                             expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_days))
    db.add(session)
    db.flush()
    _cookie(response, REFRESH_COOKIE, raw, "/api/auth", settings.refresh_days * 86400)
    set_access(response, user, session)
    return session


def rotate_session(db: Session, response: Response, raw: str) -> None:
    expired = AppError(401, "unauthenticated", "Sua sessão expirou. Entre novamente.")
    hashed, now = hash_token(raw), datetime.now(UTC)
    session = db.scalar(select(RefreshSession).where(
        (RefreshSession.token_hash == hashed) | (RefreshSession.previous_hash == hashed)).with_for_update())
    if not session or session.revoked_at or session.expires_at < now:
        raise expired
    user = db.get(User, session.user_id)
    if not user.active:
        raise expired
    if session.token_hash != hashed:
        # Token antigo: tolera abas simultâneas por 30 s; depois disso é sinal de cópia.
        if now - session.rotated_at > timedelta(seconds=30):
            session.revoked_at = now
            db.commit()
            raise expired
    else:
        new_raw, session.token_hash = new_token()
        session.previous_hash, session.rotated_at = hashed, now
        _cookie(response, REFRESH_COOKIE, new_raw, "/api/auth", settings.refresh_days * 86400)
    set_access(response, user, session)
    db.commit()


def clear_cookies(response: Response) -> None:
    for name, path in ((ACCESS_COOKIE, "/api"), (REFRESH_COOKIE, "/api/auth"), (RECORDS_COOKIE, "/api/records")):
        response.delete_cookie(name, path=path)


def revoke_sessions(db: Session, user_id, except_id=None) -> None:
    stmt = update(RefreshSession).where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
    if except_id:
        stmt = stmt.where(RefreshSession.id != except_id)
    db.execute(stmt.values(revoked_at=datetime.now(UTC)))


def issue_token(db: Session, user: User, kind: str) -> str:
    db.execute(update(OneTimeToken).where(OneTimeToken.user_id == user.id, OneTimeToken.used_at.is_(None))
               .values(used_at=datetime.now(UTC)))
    raw, hashed = new_token()
    ttl = timedelta(days=7) if kind == "invite" else timedelta(hours=1)
    db.add(OneTimeToken(user_id=user.id, clinic_id=user.clinic_id, kind=kind, token_hash=hashed,
                        expires_at=datetime.now(UTC) + ttl))
    return raw


def send_invite(db: Session, user: User, clinic: Clinic) -> dict:
    """Cria o convite. Sem SMTP, devolve o link para quem convidou enviar por conta própria.

    Só é usado em contas sem senha, então o link nunca dá acesso a uma conta já ativa.
    """
    if user.password_hash:
        raise AppError(409, "already_active", "Esta pessoa já ativou o acesso.")
    raw = issue_token(db, user, "invite")
    db.commit()
    link = f"{settings.app_url}/definir-senha#{raw}"
    where = "acompanhar suas sessões" if user.role == "patient" else "acessar a agenda"
    sent = try_send(user.email, f"{clinic.name}: ative seu acesso",
                    f"Olá, {user.name.split()[0]}!\n\n{clinic.name} criou um acesso para você {where} pelo "
                    f"{settings.app_name}. Defina sua senha para começar. O link vale por 7 dias.",
                    from_name=clinic.name, reply_to=clinic.email, button=("Definir senha", link))
    return {"email_sent": sent, "link": None if sent else link}
