"""Application settings, read from environment variables only.

Every variable here is documented in the repo-root ``.env.example``. Blank values
(``FOO=``), which Docker Compose produces for unset ``${FOO:-}`` interpolations,
are treated exactly like an unset variable.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL = "postgresql+psycopg://voicekhata:voicekhata@localhost:5432/voicekhata"
DEV_APP_SECRET = "dev-only-insecure-secret-change-me"  # noqa: S105 - documented dev default
DEFAULT_NGROK_API_URL = "http://ngrok:4040"


class Settings(BaseSettings):
    """Typed view over the process environment. Never logged as a whole."""

    model_config = SettingsConfigDict(env_file=None, case_sensitive=False, extra="ignore")

    # Modes / integrations (SPEC.md section 8)
    mock_mode: bool | None = None
    groq_api_key: SecretStr | None = None
    groq_llm_model: str | None = None
    groq_stt_model: str | None = None
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_whatsapp_from: str | None = None
    ngrok_authtoken: SecretStr | None = None
    indic_stt_url: str | None = None
    public_base_url: str | None = None

    # Core
    database_url: str = DEFAULT_DATABASE_URL
    app_secret: SecretStr = SecretStr(DEV_APP_SECRET)

    # Auth and seed (feature 01)
    session_ttl_hours: int = Field(default=168, ge=1, le=24 * 366)
    seed_demo: bool = True
    # Feature 11: comma-separated E.164 numbers for the demo customers marked with a phone slot.
    # Empty means those customers have no WhatsApp number ("number not added").
    demo_customer_phones: str | None = None

    # Operational
    ngrok_api_url: str = DEFAULT_NGROK_API_URL
    log_level: str = "INFO"
    worker_heartbeat_seconds: int = Field(default=60, ge=1)

    # Testing
    # FAKE_NOW: ISO 8601 datetime string (e.g., "2024-11-30T14:30:00+05:30") to override
    # the current time for testing reminders and date-sensitive logic. Used by tests and
    # the worker's --run-once mode.
    fake_now: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _blank_means_unset(cls, value: object, info: ValidationInfo) -> object:
        """Strip strings; an empty string falls back to the field default."""
        if isinstance(value, str):
            value = value.strip()
            if not value and info.field_name is not None:
                return cls.model_fields[info.field_name].default
        return value

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3_driver(cls, value: str) -> str:
        """Accept plain ``postgres://`` / ``postgresql://`` URLs and pin the psycopg v3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @property
    def uses_dev_app_secret(self) -> bool:
        return self.app_secret.get_secret_value() == DEV_APP_SECRET

    def secret_values(self) -> list[str]:
        """All secret values currently set, for log redaction. Never log this list."""
        secrets = [self.groq_api_key, self.twilio_auth_token, self.ngrok_authtoken, self.app_secret]
        return [s.get_secret_value() for s in secrets if s is not None and s.get_secret_value()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings. FastAPI routes depend on this so tests can override it."""
    return Settings()
