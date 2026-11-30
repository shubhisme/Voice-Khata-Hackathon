"""Seed hook idempotency, and that the Alembic chain applies (on SQLite, not Postgres)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.models import Base, Customer, Shop
from app.seed import DEMO_PASSWORD, DEMO_SHOPS, run_seed
from app.tenancy import unscoped_session

BACKEND_DIR = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------------------ seed


def _shops(factory: sessionmaker[Session]) -> list[Shop]:
    with unscoped_session(factory) as db:
        return list(db.scalars(select(Shop).order_by(Shop.email)))


def test_seed_demo_creates_two_shops_exactly_once(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings()  # SEED_DEMO defaults to true
    assert settings.seed_demo is True
    first = run_seed(settings, db_factory)
    second = run_seed(settings, db_factory)
    assert first.shops == 2
    assert first.created == first.shops + first.customers + first.entries
    assert second.created == 0
    shops = _shops(db_factory)
    assert [s.email for s in shops] == [
        "patil@demo.voicekhata.test",
        "sharma@demo.voicekhata.test",
    ]
    by_email = {s.email: s for s in shops}
    sharma = by_email["sharma@demo.voicekhata.test"]
    assert (sharma.name, sharma.owner_name, sharma.preferred_language) == (
        "Sharma General Store",
        "Ramesh Sharma",
        "hinglish",
    )
    assert sharma.default_credit_limit_paise == 200000
    patil = by_email["patil@demo.voicekhata.test"]
    assert (patil.name, patil.owner_name, patil.preferred_language) == (
        "Patil Kirana",
        "Suresh Patil",
        "marathi",
    )
    assert patil.default_credit_limit_paise == 150000
    assert all(s.upi_id is None for s in shops)
    assert all(s.timezone == "Asia/Kolkata" for s in shops)
    with unscoped_session(db_factory) as db:
        # Customers and history are feature 11 (see tests/test_seed_data.py).
        assert len(db.scalars(select(Customer)).all()) == first.customers > 0


def test_seed_demo_false_creates_nothing(
    db_factory: sessionmaker[Session], make_settings: Callable[..., Settings]
) -> None:
    result = run_seed(make_settings(seed_demo="false"), db_factory)
    assert result.created == 0
    assert result.skipped_reason == "SEED_DEMO=false"
    assert _shops(db_factory) == []


def test_blank_seed_demo_means_default_true(make_settings: Callable[..., Settings]) -> None:
    assert make_settings(seed_demo="").seed_demo is True


def test_demo_logins_work(
    db_factory: sessionmaker[Session],
    make_settings: Callable[..., Settings],
    client: TestClient,
) -> None:
    run_seed(make_settings(), db_factory)
    for demo in DEMO_SHOPS:
        response = client.post(
            "/api/auth/login", json={"email": demo.email, "password": DEMO_PASSWORD}
        )
        assert response.status_code == 200, demo.email
        assert response.json()["name"] == demo.name


# ------------------------------------------------------------------------ migrations


def _alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


def _version(url: str) -> str | None:
    engine = create_engine(url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
    return version


def _tables(url: str) -> set[str]:
    engine = create_engine(url)
    names = set(inspect(engine).get_table_names())
    engine.dispose()
    return names


def _sqlite_triggers(url: str) -> set[str]:
    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'"))
        names = {row[0] for row in rows}
    engine.dispose()
    return names


def test_alembic_upgrade_and_downgrade_whole_chain(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    cfg = _alembic_config(url)

    command.upgrade(cfg, "0001")
    assert _version(url) == "0001"
    assert _tables(url) == {"alembic_version"}

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # re-running is a no-op
    assert _version(url) == "0009"
    assert _tables(url) == {
        "alembic_version",
        "shops",
        "sessions",
        "customers",
        "entries",
        "customer_aliases",
        "reminders",
        "outbound_messages",
        "inbound_messages",
        "entry_confirmations",
        "turns",
    }

    command.downgrade(cfg, "0001")
    assert _version(url) == "0001"
    assert _tables(url) == {"alembic_version"}

    command.upgrade(cfg, "head")  # and back up again cleanly
    assert _version(url) == "0009"


def test_alembic_0002_to_0003_adds_and_removes_entries_and_triggers(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'entries.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0002")
    assert "entries" not in _tables(url)
    assert _sqlite_triggers(url) == set()

    command.upgrade(cfg, "0003")
    assert "entries" in _tables(url)
    assert _sqlite_triggers(url) == {"entries_no_update", "entries_no_delete"}

    command.downgrade(cfg, "0002")
    assert _version(url) == "0002"
    assert "entries" not in _tables(url)
    assert _sqlite_triggers(url) == set()
    assert {"shops", "sessions", "customers"} <= _tables(url)  # 0002's tables untouched

    command.upgrade(cfg, "0003")
    assert _sqlite_triggers(url) == {"entries_no_update", "entries_no_delete"}


def test_alembic_has_exactly_one_head() -> None:
    from alembic.script import ScriptDirectory

    heads = ScriptDirectory.from_config(_alembic_config("sqlite://")).get_heads()
    assert heads == ["0009"]


def test_postgres_offline_sql_creates_and_drops_the_triggers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Postgres cannot run here; check the DDL that ``alembic upgrade --sql`` emits."""
    cfg = _alembic_config("postgresql+psycopg://u:p@localhost/x")
    command.upgrade(cfg, "0002:0003", sql=True)
    up = capsys.readouterr().out
    assert "CREATE FUNCTION entries_append_only() RETURNS trigger LANGUAGE plpgsql" in up
    for trigger, event in (
        ("entries_no_update", "BEFORE UPDATE ON entries FOR EACH ROW"),
        ("entries_no_delete", "BEFORE DELETE ON entries FOR EACH ROW"),
        ("entries_no_truncate", "BEFORE TRUNCATE ON entries FOR EACH STATEMENT"),
    ):
        assert f"CREATE TRIGGER {trigger} {event} EXECUTE FUNCTION entries_append_only()" in up
    assert "%" not in up.split("CREATE FUNCTION", 1)[1].split("$$;", 1)[0]

    command.downgrade(cfg, "0003:0002", sql=True)
    down = capsys.readouterr().out
    for trigger in ("entries_no_truncate", "entries_no_delete", "entries_no_update"):
        assert f"DROP TRIGGER IF EXISTS {trigger} ON entries;" in down
    assert "DROP FUNCTION IF EXISTS entries_append_only();" in down
    assert "DROP TABLE entries;" in down


def test_postgres_offline_sql_for_0004_is_plain_add_column_and_index(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = _alembic_config("postgresql+psycopg://u:p@localhost/x")
    command.upgrade(cfg, "0003:0004", sql=True)
    up = capsys.readouterr().out
    assert "ALTER TABLE customers ADD COLUMN area VARCHAR(60);" in up
    assert "ALTER TABLE customers ADD COLUMN seed_key VARCHAR(40);" in up
    assert (
        "CREATE UNIQUE INDEX uq_customers_shop_id_seed_key ON customers (shop_id, seed_key);" in up
    )
    command.downgrade(cfg, "0004:0003", sql=True)
    down = capsys.readouterr().out
    assert "DROP INDEX uq_customers_shop_id_seed_key;" in down
    assert "ALTER TABLE customers DROP COLUMN seed_key;" in down
    assert "ALTER TABLE customers DROP COLUMN area;" in down


def _customer_columns(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return {c["name"] for c in inspect(engine).get_columns("customers")}
    finally:
        engine.dispose()


def test_alembic_0005_to_0006_swaps_the_json_column_for_the_aliases_table(tmp_path: Path) -> None:
    """0005 (PR #8) added a JSON ``customers.aliases`` column; 0006 replaces it with a table."""
    url = f"sqlite:///{tmp_path / 'aliases.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0005")
    assert "aliases" in _customer_columns(url)
    assert "customer_aliases" not in _tables(url)

    command.upgrade(cfg, "0006")
    assert "aliases" not in _customer_columns(url)
    engine = create_engine(url)
    inspector = inspect(engine)
    assert {c["name"] for c in inspector.get_columns("customer_aliases")} == {
        "id",
        "shop_id",
        "customer_id",
        "alias_key",
        "alias_display",
        "source",
        "created_at",
    }
    uniques = [set(u["column_names"]) for u in inspector.get_unique_constraints("customer_aliases")]
    assert {"shop_id", "alias_key"} in uniques
    engine.dispose()

    command.downgrade(cfg, "0005")
    assert _version(url) == "0005"
    assert "customer_aliases" not in _tables(url)
    assert "aliases" in _customer_columns(url)
    assert {"shops", "customers", "entries"} <= _tables(url)  # untouched
    command.upgrade(cfg, "0006")
    assert "customer_aliases" in _tables(url)


def test_alembic_0006_refuses_to_drop_a_filled_json_aliases_column(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'filled.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0005")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO shops (id, email, password_hash, name, owner_name, preferred_language,"
                " default_credit_limit_paise, timezone, created_at) VALUES (:id, 'a@x.in', 'h',"
                " 'n', 'o', 'hinglish', 0, 'Asia/Kolkata', '2026-01-01')"
            ),
            {"id": "a" * 32},
        )
        conn.execute(
            text(
                "INSERT INTO customers (id, shop_id, name, aliases, created_at)"
                " VALUES (:id, :shop, 'Rakesh Sharma', '[\"Sharma ji\"]', '2026-01-01')"
            ),
            {"id": "c" * 32, "shop": "a" * 32},
        )
    engine.dispose()
    with pytest.raises(RuntimeError, match=r"customers\.aliases holds data"):
        command.upgrade(cfg, "0006")
    assert _version(url) == "0005"


def test_migrated_aliases_table_enforces_one_customer_per_key_per_shop(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'alias_ck.db'}"
    command.upgrade(_alembic_config(url), "head")
    engine = create_engine(url)
    shop = (
        "INSERT INTO shops (id, email, password_hash, name, owner_name, preferred_language,"
        " default_credit_limit_paise, timezone, created_at) VALUES"
        " (:id, :email, 'h', 'n', 'o', 'hinglish', 0, 'Asia/Kolkata', '2026-01-01')"
    )
    customer = (
        "INSERT INTO customers (id, shop_id, name, created_at)"
        " VALUES (:id, :shop, 'Rakesh Sharma', '2026-01-01')"
    )
    alias = (
        "INSERT INTO customer_aliases (id, shop_id, customer_id, alias_key, alias_display,"
        " source, created_at) VALUES (:id, :shop, :customer, :key, 'Sharma ji', :source,"
        " '2026-01-01')"
    )
    a, b = "a" * 32, "b" * 32
    with engine.begin() as conn:
        conn.execute(text(shop), {"id": a, "email": "a@x.in"})
        conn.execute(text(shop), {"id": b, "email": "b@x.in"})
        conn.execute(text(customer), {"id": "c" * 32, "shop": a})
        conn.execute(text(customer), {"id": "d" * 32, "shop": b})
        conn.execute(
            text(alias),
            {"id": "1" * 32, "shop": a, "customer": "c" * 32, "key": "sarma", "source": "manual"},
        )
        # The same key in another shop is fine.
        conn.execute(
            text(alias),
            {"id": "2" * 32, "shop": b, "customer": "d" * 32, "key": "sarma", "source": "manual"},
        )
    bad = [
        {"key": "sarma", "source": "manual"},  # the same key twice in one shop
        {"key": "other", "source": "guess"},  # not a known source
    ]
    for n, params in enumerate(bad):
        row = {"id": str(n + 3) * 32, "shop": a, "customer": "c" * 32, **params}
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(text(alias), row)
    engine.dispose()


def test_postgres_offline_sql_for_0006_creates_the_aliases_table(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = _alembic_config("postgresql+psycopg://u:p@localhost/x")
    command.upgrade(cfg, "0005:0006", sql=True)
    up = capsys.readouterr().out
    assert "DROP INDEX IF EXISTS ix_customers_aliases" in up
    assert "ALTER TABLE customers DROP COLUMN aliases;" in up
    assert "CREATE TABLE customer_aliases" in up
    assert "CONSTRAINT uq_customer_aliases_shop_id_alias_key UNIQUE (shop_id, alias_key)" in up
    assert "CREATE INDEX ix_customer_aliases_customer_id ON customer_aliases (customer_id);" in up
    command.downgrade(cfg, "0006:0005", sql=True)
    down = capsys.readouterr().out
    assert "DROP TABLE customer_aliases;" in down
    assert "ALTER TABLE customers ADD COLUMN aliases JSONB;" in down
    assert (
        "CREATE INDEX IF NOT EXISTS ix_customers_aliases ON customers USING GIN (aliases)" in down
    )


def test_alembic_0007_to_0008_adds_and_removes_the_whatsapp_tables(tmp_path: Path) -> None:
    """Feature 08: three new shop-scoped tables, and no change to ``entries``."""
    url = f"sqlite:///{tmp_path / 'whatsapp.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0007")
    new_tables = {"outbound_messages", "inbound_messages", "entry_confirmations"}
    assert not new_tables & _tables(url)
    engine = create_engine(url)
    entry_columns = {c["name"] for c in inspect(engine).get_columns("entries")}
    engine.dispose()

    command.upgrade(cfg, "0008")
    assert _version(url) == "0008"
    assert new_tables <= _tables(url)
    engine = create_engine(url)
    inspector = inspect(engine)
    assert {c["name"] for c in inspector.get_columns("entries")} == entry_columns
    assert {c["name"] for c in inspector.get_columns("outbound_messages")} == {
        "id",
        "shop_id",
        "customer_id",
        "entry_id",
        "kind",
        "language",
        "body",
        "channel",
        "to_number",
        "status",
        "status_reason",
        "provider_sid",
        "attempts",
        "created_at",
        "updated_at",
    }
    assert {c["name"] for c in inspector.get_columns("entry_confirmations")} == {
        "id",
        "shop_id",
        "entry_id",
        "state",
        "inbound_message_id",
        "created_at",
    }
    inbound_uniques = [
        set(u["column_names"]) for u in inspector.get_unique_constraints("inbound_messages")
    ]
    assert {"provider_sid"} in inbound_uniques
    engine.dispose()

    command.downgrade(cfg, "0007")
    assert _version(url) == "0007"
    assert not new_tables & _tables(url)
    assert {"shops", "customers", "entries", "customer_aliases", "reminders"} <= _tables(url)
    command.upgrade(cfg, "0008")
    assert new_tables <= _tables(url)


def test_alembic_0008_to_0009_adds_and_removes_the_turns_table(tmp_path: Path) -> None:
    """UI redesign B-5: one new shop-scoped table, and no change to the ledger tables."""
    url = f"sqlite:///{tmp_path / 'turns.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0008")
    assert "turns" not in _tables(url)
    engine = create_engine(url)
    entry_columns = {c["name"] for c in inspect(engine).get_columns("entries")}
    engine.dispose()

    command.upgrade(cfg, "0009")
    assert _version(url) == "0009"
    assert "turns" in _tables(url)
    engine = create_engine(url)
    inspector = inspect(engine)
    assert {c["name"] for c in inspector.get_columns("entries")} == entry_columns
    assert {c["name"] for c in inspector.get_columns("turns")} == {
        "id",
        "shop_id",
        "turn_id",
        "source",
        "input_text",
        "reply_text",
        "reply_language",
        "status",
        "intent",
        "customer_id",
        "entry_ids",
        "created_at",
    }
    indexed = {tuple(i["column_names"]) for i in inspector.get_indexes("turns")}
    assert {("shop_id",), ("turn_id",), ("customer_id",), ("created_at",)} <= indexed
    engine.dispose()

    command.downgrade(cfg, "0008")
    assert _version(url) == "0008"
    assert "turns" not in _tables(url)
    assert {"shops", "customers", "entries", "reminders", "outbound_messages"} <= _tables(url)
    command.upgrade(cfg, "0009")
    assert "turns" in _tables(url)


def test_postgres_offline_sql_for_0009_creates_and_drops_the_turns_table(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = _alembic_config("postgresql+psycopg://u:p@localhost/x")
    command.upgrade(cfg, "0008:0009", sql=True)
    up = capsys.readouterr().out
    assert "CREATE TABLE turns" in up
    command.downgrade(cfg, "0009:0008", sql=True)
    down = capsys.readouterr().out
    assert "DROP TABLE turns;" in down


def test_postgres_offline_sql_for_0008_creates_the_whatsapp_tables(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = _alembic_config("postgresql+psycopg://u:p@localhost/x")
    command.upgrade(cfg, "0007:0008", sql=True)
    up = capsys.readouterr().out
    for table in ("outbound_messages", "inbound_messages", "entry_confirmations"):
        assert f"CREATE TABLE {table}" in up
    assert "ALTER TABLE entries" not in up
    command.downgrade(cfg, "0008:0007", sql=True)
    down = capsys.readouterr().out
    for table in ("entry_confirmations", "inbound_messages", "outbound_messages"):
        assert f"DROP TABLE {table};" in down


def test_migrations_match_the_models(tmp_path: Path) -> None:
    """Autogenerate finds nothing to change: the migrations and the ORM models agree."""
    url = f"sqlite:///{tmp_path / 'diff.db'}"
    command.upgrade(_alembic_config(url), "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        assert compare_metadata(ctx, Base.metadata) == []
    engine.dispose()


def test_migrated_schema_enforces_constraints(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'ck.db'}"
    command.upgrade(_alembic_config(url), "head")
    engine = create_engine(url)
    insert = (
        "INSERT INTO shops (id, email, password_hash, name, owner_name, preferred_language,"
        " default_credit_limit_paise, timezone, created_at) VALUES"
        " (:id, :email, 'h', 'n', 'o', :lang, :limit, :tz, '2026-01-01')"
    )
    ok = {"id": "1" * 32, "email": "a@x.in", "lang": "hindi", "limit": 0, "tz": "Asia/Kolkata"}
    bad_cases = [
        {**ok, "id": "2" * 32, "email": "b@x.in", "tz": "UTC"},
        {**ok, "id": "3" * 32, "email": "c@x.in", "lang": "english"},
        {**ok, "id": "4" * 32, "email": "d@x.in", "limit": -1},
        {**ok, "id": "5" * 32},  # duplicate email
    ]
    with engine.begin() as conn:
        conn.execute(text(insert), ok)
    for params in bad_cases:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(text(insert), params)
    engine.dispose()
