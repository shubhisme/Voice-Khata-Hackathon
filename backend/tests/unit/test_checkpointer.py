"""Checkpointer selection. The Postgres saver itself is unverified here (no Postgres)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from app.graph import checkpointer as cp
from app.graph import engine as engine_module


@pytest.mark.parametrize(
    ("url", "plain"),
    [
        ("postgresql+psycopg://u:p@db:5432/vk", "postgresql://u:p@db:5432/vk"),
        ("postgresql://u:p@db/vk", "postgresql://u:p@db/vk"),
        ("postgres://u:p@db/vk", "postgresql://u:p@db/vk"),
        ("sqlite:///x.db", None),
    ],
)
def test_libpq_url_strips_the_driver_suffix(url: str, plain: str | None) -> None:
    assert cp.libpq_url(url) == plain


def test_non_postgres_urls_use_the_in_memory_saver() -> None:
    with cp.open_checkpointer("sqlite:///x.db") as opened:
        assert isinstance(opened.saver, InMemorySaver)


def test_an_unreachable_postgres_falls_back_to_memory(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import langgraph.checkpoint.postgres  # noqa: F401 - imported before the pool is replaced
    import psycopg_pool

    class Refusing:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            self.closed = False

        def open(self, **_kwargs: Any) -> None:
            raise psycopg_pool.PoolTimeout("no database")

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(psycopg_pool, "ConnectionPool", Refusing)
    with caplog.at_level("WARNING"):
        opened = cp.open_checkpointer("postgresql+psycopg://u:secret-pw@db:5432/vk")
    assert isinstance(opened.saver, InMemorySaver)
    assert "PoolTimeout" in caplog.text
    assert "secret-pw" not in caplog.text


def test_api_startup_installs_an_engine(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    from app.main import app

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'x.db'}")
    with TestClient(app):
        assert engine_module._engine is not None
        assert isinstance(engine_module._engine.checkpointer, InMemorySaver)
    assert engine_module._engine is None
