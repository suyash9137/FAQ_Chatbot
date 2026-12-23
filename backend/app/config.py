"""Environment-driven application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEV_PLACEHOLDER_KEY = "dev-admin-key-change-me"
DEV_PLACEHOLDER_SESSION = "dev-session-secret-change-me-32chars"
DEV_PLACEHOLDER_WEBHOOK = "dev-webhook-enc-key-change-me-32c"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://citefaq:citefaq_dev@127.0.0.1:5432/citefaq"
    admin_api_key: str = ""
    session_secret: str = DEV_PLACEHOLDER_SESSION
    webhook_encryption_key: str = DEV_PLACEHOLDER_WEBHOOK

    enable_legacy_admin_key: bool = True
    enable_dev_reset_preview: bool = False
    enable_demo_login: bool = True
    demo_user_email: str = "demo@citefaq.example"
    demo_user_password: str = "CiteFAQ-Demo-2026!"
    demo_user_name: str = "Demo Owner"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_ttl_days: int = 7

    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5175,http://127.0.0.1:5175,"
        "http://localhost:4173,http://127.0.0.1:4173,"
        "http://localhost:5500,http://127.0.0.1:5500,"
        "http://localhost:8000,http://127.0.0.1:8000"
    )

    rate_limit_chat_per_min: int = 60
    rate_limit_admin_per_min: int = 240

    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_model: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    widget_dist_dir: Path = PROJECT_ROOT / "widget" / "dist"

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, value: str) -> str:
        normalized = value.strip()
        if normalized.startswith("postgres://"):
            normalized = "postgresql+psycopg://" + normalized[len("postgres://"):]
        elif normalized.startswith("postgresql://"):
            normalized = "postgresql+psycopg://" + normalized[len("postgresql://"):]
        elif not normalized.startswith("postgresql+"):
            raise ValueError(
                "DATABASE_URL must be a PostgreSQL URL (postgresql+psycopg://...). SQLite is forbidden."
            )
        return normalized

    @model_validator(mode="after")
    def validate_secrets(self) -> "Settings":
        if not self.admin_api_key.strip() and self.enable_legacy_admin_key:
            raise ValueError("ADMIN_API_KEY must be set when ENABLE_LEGACY_ADMIN_KEY=true.")
        if self.environment == "production":
            if self.enable_legacy_admin_key and self.admin_api_key == DEV_PLACEHOLDER_KEY:
                raise ValueError("ADMIN_API_KEY cannot use the development placeholder in production.")
            if self.session_secret == DEV_PLACEHOLDER_SESSION or len(self.session_secret) < 24:
                raise ValueError("SESSION_SECRET must be a strong secret in production.")
            if self.webhook_encryption_key == DEV_PLACEHOLDER_WEBHOOK or len(self.webhook_encryption_key) < 24:
                raise ValueError("WEBHOOK_ENCRYPTION_KEY must be a strong secret in production.")
            origins = self.cors_origin_list
            if not origins or "*" in origins:
                raise ValueError(
                    "CORS_ORIGINS must list explicit frontend origin(s) in production (wildcards are forbidden with credentials)."
                )
            self.cookie_secure = True
            self.enable_dev_reset_preview = False
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true (HTTPS).")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip() and self.smtp_from.strip())

    @property
    def llm_configured(self) -> bool:
        return self.llm_provider.strip().lower() not in ("", "none") and bool(self.llm_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
