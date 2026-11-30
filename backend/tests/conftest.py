"""Shared fixtures. Tests never touch the network or a real Postgres."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db, get_session_factory
from app.config import Settings, get_settings
from app.graph.engine import configure_turn_engine
from app.main import app
from app.models import Base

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
    "SESSION_TTL_HOURS",
    "SEED_DEMO",
    "DEMO_CUSTOMER_PHONES",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keys exported in the developer's shell must not leak into tests. With no Groq key the
    turn graph runs in mock mode, so no test can reach Groq. With no Twilio variables WhatsApp
    is mock, and the Twilio transport refuses every request unless a test installs its own,
    so no test can reach Twilio either."""
    for name in APP_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    from app.services import whatsapp

    def _no_network(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"unexpected network call to {request.url.host}")

    monkeypatch.setattr(whatsapp, "TWILIO_TRANSPORT", httpx.MockTransport(_no_network))
    monkeypatch.setattr(whatsapp, "NGROK_TRANSPORT", httpx.MockTransport(_no_network))
    get_settings.cache_clear()
    configure_turn_engine(None)  # a fresh in-memory checkpointer for every test
    yield
    configure_turn_engine(None)
    get_settings.cache_clear()


@pytest.fixture
def make_settings(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Settings]:
    """Build Settings the way production does: from environment variables."""

    def _make(**env: Any) -> Settings:
        for name, value in env.items():
            monkeypatch.setenv(name.upper(), str(value))
        return Settings()

    return _make


# --------------------------------------------------------------------------- database


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """A fresh SQLite file per test, with the full schema. Stands in for Postgres."""
    eng = create_engine(
        f"sqlite:///{tmp_path / 'app.db'}",
        connect_args={"check_same_thread": False},
        hide_parameters=True,
    )
    event.listen(eng, "connect", _enable_sqlite_foreign_keys)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


# -------------------------------------------------------------------------------- api


@pytest.fixture
def api(db_factory: sessionmaker[Session]) -> Iterator[Callable[[], TestClient]]:
    """Factory of TestClients, each with its own cookie jar, sharing one test database."""

    def _get_db() -> Iterator[Session]:
        session = db_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_db
    # Feature 08: the Twilio webhooks build their own scoped sessions from the factory.
    app.dependency_overrides[get_session_factory] = lambda: db_factory
    clients: list[TestClient] = []

    def _make() -> TestClient:
        client = TestClient(app)
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.close()
    app.dependency_overrides.clear()


@pytest.fixture
def client(api: Callable[[], TestClient]) -> TestClient:
    return api()
