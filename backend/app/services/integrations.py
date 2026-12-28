from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import Vault
from app.models import Clinic, Integration

# campo -> é segredo? Segredos nunca voltam para a tela.
FIELDS = {
    "whatsapp": {"phone_number_id": False, "waba_id": False, "access_token": True, "app_secret": True,
                 "verify_token": True},
    "mercadopago": {"access_token": True, "webhook_secret": True},
    "stripe": {"secret_key": True, "webhook_secret": True},
}


def load_config(db: Session, clinic: Clinic, provider: str) -> dict | None:
    row = db.scalar(select(Integration).where(Integration.clinic_id == clinic.id, Integration.provider == provider))
    return Vault(clinic).decrypt(row.config, "integration", provider) if row else None


def save_config(db: Session, clinic: Clinic, provider: str, values: dict) -> None:
    current = load_config(db, clinic, provider) or {}
    for field in FIELDS[provider]:
        if values.get(field):  # campo em branco mantém o valor atual
            current[field] = values[field].strip()
    row = db.scalar(select(Integration).where(Integration.clinic_id == clinic.id, Integration.provider == provider))
    if not row:
        row = Integration(clinic_id=clinic.id, provider=provider)
        db.add(row)
    row.config = Vault(clinic).encrypt(current, "integration", provider)


def is_ready(config: dict | None, provider: str) -> bool:
    return bool(config) and all(config.get(f) for f in FIELDS[provider])
