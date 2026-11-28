"""Seed hook idempotency, and that the Alembic chain applies (on SQLite, not Postgres)."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.seed import run_seed

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_seed_hook_is_an_idempotent_noop() -> None:
    first = run_seed()
    second = run_seed()
    assert first == second
    assert first.created == 0


def test_alembic_upgrade_head_applies_baseline(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # re-running is a no-op

    engine = create_engine(url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001"
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    engine.dispose()
