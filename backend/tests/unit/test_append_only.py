"""Acceptance 5: no ledger row is ever updated or deleted, at the ORM layer or the DB layer."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import cast

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, Table, create_engine, delete, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.models import AppendOnlyError, Customer, Entry, EntryKind, EntrySource, Language, Shop
from app.services import ledger
from app.tenancy import shop_scoped_session, unscoped_session

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENTRIES = cast(Table, Entry.__table__)


def _seed(factory: sessionmaker[Session]) -> tuple[uuid.UUID, uuid.UUID]:
    """One shop, one customer, one udhaar. Returns (shop id, entry id)."""
    with unscoped_session(factory) as db:
        shop = Shop(
            email="a@example.com",
            password_hash="x",
            name="A",
            owner_name="o",
            preferred_language=Language.HINDI,
        )
        db.add(shop)
        db.flush()
        customer = Customer(shop_id=shop.id, name="Sharma ji")
        db.add(customer)
        db.commit()
        shop_id = shop.id
        customer_id = customer.id
    with shop_scoped_session(shop_id, factory) as db:
        entry = ledger.record_udhaar(db, customer_id, 45000, raw_text="450 udhaar").created[0]
        db.commit()
        return shop_id, entry.id


def _stored(factory: sessionmaker[Session], entry_id: uuid.UUID) -> tuple[int, str | None]:
    with unscoped_session(factory) as db:
        entry = db.scalars(select(Entry).where(Entry.id == entry_id)).one()
        return entry.amount_paise, entry.raw_text


# --------------------------------------------------------------------------- ORM layer

ORM_WRITES: dict[str, Callable[[Session, uuid.UUID], object]] = {
    "attribute update": lambda db, eid: setattr(
        db.scalars(select(Entry).where(Entry.id == eid)).one(), "amount_paise", 54000
    ),
    "raw_text update": lambda db, eid: setattr(
        db.scalars(select(Entry).where(Entry.id == eid)).one(), "raw_text", "edited"
    ),
    "session delete": lambda db, eid: db.delete(
        db.scalars(select(Entry).where(Entry.id == eid)).one()
    ),
    "bulk update": lambda db, eid: db.execute(
        update(Entry).where(Entry.id == eid).values(amount_paise=1)
    ),
    "bulk delete": lambda db, eid: db.execute(delete(Entry).where(Entry.id == eid)),
    "core table update": lambda db, eid: db.execute(
        update(ENTRIES).where(ENTRIES.c.id == eid).values(amount_paise=1)
    ),
    "core table delete": lambda db, eid: db.execute(delete(ENTRIES).where(ENTRIES.c.id == eid)),
}


def _write_and_flush(
    write: Callable[[Session, uuid.UUID], object], db: Session, entry_id: uuid.UUID
) -> None:
    write(db, entry_id)  # bulk statements raise here; attribute changes raise on flush
    db.flush()


@pytest.mark.parametrize("scoped", [True, False], ids=["scoped", "unscoped"])
@pytest.mark.parametrize("write", ORM_WRITES.values(), ids=ORM_WRITES.keys())
def test_orm_refuses_update_and_delete(
    db_factory: sessionmaker[Session],
    write: Callable[[Session, uuid.UUID], object],
    scoped: bool,
) -> None:
    shop_id, entry_id = _seed(db_factory)
    sessions = shop_scoped_session(shop_id, db_factory) if scoped else unscoped_session(db_factory)
    with sessions as db, pytest.raises(AppendOnlyError, match="append-only"):
        _write_and_flush(write, db, entry_id)
    assert _stored(db_factory, entry_id) == (45000, "450 udhaar")


def test_orm_allows_inserts_and_reads(db_factory: sessionmaker[Session]) -> None:
    shop_id, entry_id = _seed(db_factory)
    with shop_scoped_session(shop_id, db_factory) as db:
        entry = db.scalars(select(Entry).where(Entry.id == entry_id)).one()
        entry.amount_paise = entry.amount_paise  # a no-op assignment is not a change
        ledger.reverse_entry(db, entry_id)
        db.commit()
        assert len(db.scalars(select(Entry)).all()) == 2


# ---------------------------------------------------------------------------- DB layer


@pytest.fixture
def migrated(tmp_path: Path) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    """A schema built by the Alembic migrations (with their triggers), not create_all."""
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")
    engine = create_engine(url, hide_parameters=True)
    yield engine, sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


RAW_WRITES = {
    "update": "UPDATE entries SET amount_paise = 1",
    "update raw_text": "UPDATE entries SET raw_text = 'edited'",
    "delete": "DELETE FROM entries",
}


@pytest.mark.parametrize("sql", RAW_WRITES.values(), ids=RAW_WRITES.keys())
def test_db_trigger_aborts_raw_update_and_delete(
    migrated: tuple[Engine, sessionmaker[Session]], sql: str
) -> None:
    """Bypasses the ORM guard on purpose: raw SQL through the escape hatch."""
    _engine, factory = migrated
    _shop_id, entry_id = _seed(factory)
    with unscoped_session(factory) as db:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(sql))
        db.rollback()
    assert _stored(factory, entry_id) == (45000, "450 udhaar")


def test_db_trigger_aborts_on_a_bare_connection(
    migrated: tuple[Engine, sessionmaker[Session]],
) -> None:
    """No Session at all, so no ORM hook can run: only the trigger stands in the way."""
    engine, factory = migrated
    _shop_id, entry_id = _seed(factory)
    for sql in RAW_WRITES.values():
        with pytest.raises(DBAPIError, match="append-only"), engine.begin() as conn:
            conn.execute(text(sql))
    assert _stored(factory, entry_id) == (45000, "450 udhaar")


def test_db_still_accepts_inserts(migrated: tuple[Engine, sessionmaker[Session]]) -> None:
    _engine, factory = migrated
    shop_id, _entry_id = _seed(factory)
    with shop_scoped_session(shop_id, factory) as db:
        result = ledger.undo_last(db, source=EntrySource.TEXT)
        db.commit()
    assert result.created[0].kind is EntryKind.REVERSAL
    assert result.settlement.balance_paise == 0
