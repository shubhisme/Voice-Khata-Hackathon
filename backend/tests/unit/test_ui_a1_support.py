"""Shared helpers for the UI redesign A1 tests (``test_ui_a1_*.py``). Has no tests itself.

Data with chosen timestamps goes in through ``app.services.ledger`` on a session scoped to
the shop (the HTTP API always stamps "now"). The dashboard and the summary read "now" from
``app.clock.now_utc`` as imported by their modules, so ``freeze_clock`` replaces it there.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime

import pytest
from fastapi.routing import iter_route_contexts
from sqlalchemy.orm import Session, sessionmaker

from app.main import app
from app.models import (
    Customer,
    Language,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
)
from app.services import ledger
from app.tenancy import shop_scoped_session

# 30 Nov 2026, 10:00 in Asia/Kolkata.
FROZEN = datetime(2026, 11, 30, 4, 30, tzinfo=UTC)
TODAY = date(2026, 11, 30)


def ensure_dashboard_route() -> None:
    """The lead registers the router in ``main.py``; until then, add it here (once)."""
    from app.api import dashboard

    if not any(r.path == "/api/dashboard" for r in iter_route_contexts(app.routes)):
        app.include_router(dashboard.router)


def freeze_clock(monkeypatch: pytest.MonkeyPatch, now: datetime = FROZEN) -> None:
    monkeypatch.setattr("app.api.dashboard.now_utc", lambda: now)
    monkeypatch.setattr("app.api.customers.now_utc", lambda: now)


def at(day: str, hour: int = 6, minute: int = 0) -> datetime:
    """A UTC instant on ``day`` (``YYYY-MM-DD``)."""
    year, month, date_ = (int(part) for part in day.split("-"))
    return datetime(year, month, date_, hour, minute, tzinfo=UTC)


def day(value: str) -> date:
    return date.fromisoformat(value)


@contextmanager
def shop_db(db_factory: sessionmaker[Session], shop_id: str) -> Iterator[Session]:
    """A session scoped to the shop (what ``TenantDb`` gives a request), for seeding."""
    with shop_scoped_session(uuid.UUID(shop_id), db_factory) as db:
        yield db


def new_customer(db: Session, name: str, area: str | None = None) -> uuid.UUID:
    customer = Customer(name=name, area=area)
    db.add(customer)
    db.flush()
    return customer.id


def udhaar(
    db: Session,
    customer_id: uuid.UUID,
    paise: int,
    when: datetime,
    *,
    promise: str | None = None,
    seq: int = 0,
) -> uuid.UUID:
    result = ledger.record_udhaar(
        db,
        customer_id,
        paise,
        promise_date=day(promise) if promise else None,
        created_at=when,
        seq_in_turn=seq,
    )
    return result.created[0].id


def payment(
    db: Session, customer_id: uuid.UUID, paise: int, when: datetime, *, seq: int = 0
) -> uuid.UUID:
    result = ledger.record_payment(db, customer_id, paise, created_at=when, seq_in_turn=seq)
    return result.created[0].id


def reverse(db: Session, entry_id: uuid.UUID, when: datetime) -> uuid.UUID:
    return ledger.reverse_entry(db, entry_id, created_at=when).created[0].id


def message(
    db: Session,
    customer_id: uuid.UUID,
    entry_id: uuid.UUID | None,
    kind: MessageKind,
    status: OutboundStatus,
    when: datetime,
    *,
    reason: str | None = None,
) -> None:
    """One outbox row, written directly so a test controls kind, status and time."""
    db.add(
        OutboundMessage(
            customer_id=customer_id,
            entry_id=entry_id,
            kind=kind,
            language=Language.HINGLISH,
            body="test message",
            channel=MessageChannel.MOCK,
            to_number=None,
            status=status,
            status_reason=reason,
            attempts=0,
            created_at=when,
            updated_at=when,
        )
    )
    db.flush()


def seed_history(db: Session) -> dict[str, uuid.UUID]:
    """The dataset of the dashboard test (today is 30 Nov 2026 IST). Returns the customers.

    * Verma ji (risky): three udhaar of Rs 100 promised 10 Sep, each paid on 20 Oct (40 days
      late), plus an open Rs 250 udhaar of 1 Nov promised 20 Nov (10 days late).
    * Gupta ji: Rs 500 udhaar of 10 Nov promised 26 Nov (4 days late); Rs 200 paid today.
    * Sharma ji: Rs 70 udhaar today (promise 5 Dec), and a Rs 30 udhaar today that was reversed.
    * Empty Wala: no entries at all.
    """
    ids = {
        "verma": new_customer(db, "Verma ji", "Gali 4"),
        "gupta": new_customer(db, "Gupta ji"),
        "sharma": new_customer(db, "Sharma ji", "Station Road"),
        "empty": new_customer(db, "Empty Wala"),
    }
    for number in range(3):
        udhaar(db, ids["verma"], 10000, at(f"2026-09-0{number + 1}"), promise="2026-09-10")
    for number in range(3):
        payment(db, ids["verma"], 10000, at("2026-10-20", 6, number))
    udhaar(db, ids["verma"], 25000, at("2026-11-01"), promise="2026-11-20")
    udhaar(db, ids["gupta"], 50000, at("2026-11-10"), promise="2026-11-26")
    payment(db, ids["gupta"], 20000, at("2026-11-30", 3, 0))
    udhaar(db, ids["sharma"], 7000, at("2026-11-30", 2, 0), promise="2026-12-05")
    cancelled = udhaar(db, ids["sharma"], 3000, at("2026-11-30", 2, 30))
    reverse(db, cancelled, at("2026-11-30", 3, 30))
    db.commit()
    return ids

