"""Shared fixtures. Tests never touch the network or a real Postgres."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest

from app.config import Settings, get_settings

APP_ENV_VARS = [
    "MOCK_MODE",
    "GROQ_API_KEY",
    "GROQ_LLM_MODEL",
    "GROQ_STT_MODEL",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_WHATSAPP_FROM",
    "NGROK_AUTHTOKEN",
    "NGROK_API_URL",
    "INDIC_STT_URL",
    "PUBLIC_BASE_URL",
    "DATABASE_URL",
    "APP_SECRET",
    "LOG_LEVEL",
    "WORKER_HEARTBEAT_SECONDS",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keys exported in the developer's shell must not leak into tests."""
    for name in APP_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def make_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Settings]:
    """Build Settings the way production does: from environment variables."""

    def _make(**env: Any) -> Settings:
        for name, value in env.items():
            monkeypatch.setenv(name.upper(), str(value))
        return Settings()

    return _make
