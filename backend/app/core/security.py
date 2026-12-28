import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import settings
from app.core.errors import AppError

_hasher = PasswordHasher()
# Usado quando o e-mail não existe, para que o tempo de resposta não o revele.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def check_password_strength(password: str) -> str:
    if len(password) < 10:
        raise AppError(422, "weak_password", "Use uma senha com pelo menos 10 caracteres.")
    if password.isdigit() or password.isalpha():
        raise AppError(422, "weak_password", "Misture letras com números ou símbolos na senha.")
    return password


def new_token() -> tuple[str, str]:
    """Devolve (token enviado ao usuário, hash guardado no banco)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def make_jwt(kind: str, minutes: int, **claims) -> str:
    exp = datetime.now(UTC) + timedelta(minutes=minutes)
    return jwt.encode({"typ": kind, "exp": exp, **claims}, settings.jwt_secret, "HS256")


def read_jwt(token: str | None, kind: str) -> dict | None:
    if not token:
        return None
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"],
                          options={"require": ["exp", "typ"]})
    except jwt.PyJWTError:
        return None
    return data if data["typ"] == kind else None
