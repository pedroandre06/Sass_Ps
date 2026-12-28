"""Criptografia em envelope.

Cada clínica tem uma chave de dados (DEK) própria, guardada cifrada pela chave
mestra (KEK), que só existe no ambiente. Os campos sensíveis usam AES-256-GCM
com dados associados (AAD): um texto cifrado copiado para outro registro ou
outra clínica não decifra.
"""
import base64
import hashlib
import hmac
import json
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings


@lru_cache
def _master_keys() -> dict[str, bytes]:
    keys = {}
    for part in settings.master_keys.split(","):
        key_id, encoded = part.strip().split(":", 1)
        raw = base64.b64decode(encoded)
        if len(raw) != 32:
            raise ValueError(f"A chave mestra '{key_id}' precisa ter 32 bytes.")
        keys[key_id] = raw
    return keys


def _seal(key: bytes, data: bytes, aad: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad.encode())


def _open(key: bytes, blob: bytes, aad: str) -> bytes:
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad.encode())


def new_wrapped_key(clinic_id) -> str:
    return wrap_key(os.urandom(32), clinic_id)


def wrap_key(dek: bytes, clinic_id) -> str:
    key_id, kek = next(iter(_master_keys().items()))
    return f"{key_id}:{base64.b64encode(_seal(kek, dek, f'dek:{clinic_id}')).decode()}"


def unwrap_key(wrapped: str, clinic_id) -> bytes:
    key_id, blob = wrapped.split(":", 1)
    return _open(_master_keys()[key_id], base64.b64decode(blob), f"dek:{clinic_id}")


class Vault:
    """Cifra e decifra os campos de uma clínica."""

    def __init__(self, clinic):
        self.clinic_id = clinic.id
        self._key = unwrap_key(clinic.data_key, clinic.id)

    def encrypt(self, value, field: str, owner_id) -> bytes | None:
        if value in (None, "", {}):
            return None
        data = json.dumps(value, ensure_ascii=False).encode()
        return _seal(self._key, data, f"{self.clinic_id}:{field}:{owner_id}")

    def decrypt(self, blob: bytes | None, field: str, owner_id):
        if blob is None:
            return None
        return json.loads(_open(self._key, bytes(blob), f"{self.clinic_id}:{field}:{owner_id}"))

    def blind_index(self, value: str | None) -> str | None:
        """Hash com chave: permite buscar e impedir duplicidade sem guardar o valor."""
        if not value:
            return None
        return hmac.new(self._key, b"idx:" + value.encode(), hashlib.sha256).hexdigest()
