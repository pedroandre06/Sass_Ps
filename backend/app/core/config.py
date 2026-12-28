"""Configuração lida de variáveis de ambiente (veja .env.example)."""
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Alento"
    environment: str = "development"  # development | test | production
    app_url: str = "http://localhost:3000"

    # A API usa um papel sem privilégios (sujeito a RLS); migrations e
    # rotinas de retenção usam o papel dono das tabelas.
    database_url: str = "postgresql+psycopg://alento_app:app@localhost:5432/alento"
    database_owner_url: str = "postgresql+psycopg://alento_owner:owner@localhost:5432/alento"

    jwt_secret: str = "dev-only-change-me-dev-only-change-me"
    # "id:base64,id:base64": a primeira chave cifra, as demais só decifram.
    master_keys: str = "dev:ZGV2LW9ubHktZGV2LW9ubHktZGV2LW9ubHktZGV2LTA="
    access_minutes: int = 15
    refresh_days: int = 14
    records_unlock_minutes: int = 15
    trial_days: int = 14
    trust_proxy: bool = False

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_tls: bool = True
    smtp_from: str = "Alento <nao-responda@localhost>"

    whatsapp_api_version: str = "v26.0"

    # Cobrança das assinaturas da plataforma (contas do dono do SaaS)
    platform_stripe_secret_key: str = ""
    platform_stripe_webhook_secret: str = ""
    platform_stripe_prices: str = ""  # "basico=price_x,profissional=price_y"
    platform_mp_access_token: str = ""
    platform_mp_webhook_secret: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""

    message_retention_days: int = 180

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def stripe_prices(self) -> dict[str, str]:
        return dict(p.split("=", 1) for p in self.platform_stripe_prices.split(",") if "=" in p)

    @model_validator(mode="after")
    def _reject_dev_secrets(self):
        if self.is_production:
            if "dev-only" in self.jwt_secret or len(self.jwt_secret) < 32:
                raise ValueError("Defina JWT_SECRET com pelo menos 32 caracteres aleatórios.")
            if self.master_keys.startswith("dev:"):
                raise ValueError("Defina MASTER_KEYS (python -m app.cli generate-key).")
            if not self.app_url.startswith("https://"):
                raise ValueError("Em produção, APP_URL precisa usar https://.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
