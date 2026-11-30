"""Cross-tenant isolation for the UI redesign additions: reminders list and the turns log.

Shop A's session never sees shop B's rows, and a turn run by shop A is not listed for shop B.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import Reminder, ReminderStatus, ReminderTone, Turn
from app.tenancy import unscoped_session


@dataclass
class Shops:
    a: TestClient
    b: TestClient
    a_id: str
    b_id: str


@pytest.fixture
def shops(api: Callable[[], TestClient]) -> Shops:
    a, b = api(), api()
    a_id = signup(a, shop_name="Shop A")["id"]
    b_id = signup(b, shop_name="Shop B")["id"]
    return Shops(a=a, b=b, a_id=a_id, b_id=b_id)


def customer_with_entry(client: TestClient, name: str) -> tuple[str, str]:
    created = client.post("/api/customers", json={"name": name, "credit_limit_paise": 10**7})
    assert created.status_code == 201, created.text
    customer_id: str = created.json()["id"]
    entry = client.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": "udhaar", "amount_paise": 45_000},
    )
    assert entry.status_code == 201, entry.text
    return customer_id, entry.json()["entry"]["id"]


def add_reminder(
    factory: sessionmaker[Session], shop_id: str, customer_id: str, entry_id: str
) -> str:
    reminder_id = uuid.uuid4()
    with unscoped_session(factory) as db:
        db.add(
            Reminder(
                id=reminder_id,
                shop_id=uuid.UUID(shop_id),
                entry_id=uuid.UUID(entry_id),
                customer_id=uuid.UUID(customer_id),
                tone=ReminderTone.GENTLE,
                status=ReminderStatus.QUEUED,
                seq=0,
                due_date=date(2026, 11, 30),
            )
        )
        db.commit()
    return str(reminder_id)


def turn(client: TestClient, text: str) -> dict[str, Any]:
    response = client.post("/api/turn", json={"text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# ------------------------------------------------------------------------------ reminders


def test_shop_a_never_sees_shop_bs_reminders(
    shops: Shops, db_factory: sessionmaker[Session]
) -> None:
    a_customer, a_entry = customer_with_entry(shops.a, "Anil Verma")
    b_customer, b_entry = customer_with_entry(shops.b, "Anil Verma")
    a_reminder = add_reminder(db_factory, shops.a_id, a_customer, a_entry)
    b_reminder = add_reminder(db_factory, shops.b_id, b_customer, b_entry)

    a_rows = shops.a.get("/api/reminders").json()
    b_rows = shops.b.get("/api/reminders").json()
    assert [r["id"] for r in a_rows] == [a_reminder]
    assert [r["id"] for r in b_rows] == [b_reminder]

    # Filtering by the other shop's customer id answers nothing, not an error that leaks.
    assert shops.a.get("/api/reminders", params={"customer_id": b_customer}).json() == []
    assert shops.b.get("/api/reminders", params={"customer_id": a_customer}).json() == []


def test_a_shop_with_no_reminders_sees_none_of_the_others(
    shops: Shops, db_factory: sessionmaker[Session]
) -> None:
    customer, entry = customer_with_entry(shops.a, "Anil Verma")
    add_reminder(db_factory, shops.a_id, customer, entry)
    assert shops.b.get("/api/reminders").json() == []
    assert shops.b.get("/api/reminders", params={"customer_id": customer}).json() == []


# ---------------------------------------------------------------------------------- turns


def test_a_turn_run_by_shop_a_is_not_listed_for_shop_b(
    shops: Shops, db_factory: sessionmaker[Session]
) -> None:
    a_customer, _ = customer_with_entry(shops.a, "Anil Verma")
    shops.b.post("/api/customers", json={"name": "Anil Verma"})
    turn(shops.a, "Verma ji ke 450 udhaar, kal denge")
    turn(shops.b, "Aaj ka hisaab batao")

    a_rows = shops.a.get("/api/turns").json()
    b_rows = shops.b.get("/api/turns").json()
    assert [r["input_text"] for r in a_rows] == ["Verma ji ke 450 udhaar, kal denge"]
    assert [r["input_text"] for r in b_rows] == ["Aaj ka hisaab batao"]

    # The rows are physically two, each stamped with its own shop.
    with unscoped_session(db_factory) as db:
        counts = db.execute(select(Turn.shop_id, func.count()).group_by(Turn.shop_id))
        stamped = {str(shop_id): count for shop_id, count in counts}
    assert stamped == {shops.a_id: 1, shops.b_id: 1}

    # No filter reaches across: not by customer, text, type, date or limit.
    assert shops.b.get("/api/turns", params={"customer_id": a_customer}).json() == []
    assert shops.b.get("/api/turns", params={"q": "Verma"}).json() == []
    assert shops.b.get("/api/turns", params={"type": "udhaar"}).json() == []
    assert shops.b.get("/api/turns", params={"limit": 200}).json() == b_rows


def test_another_shops_row_id_is_an_unknown_cursor(shops: Shops) -> None:
    customer_with_entry(shops.a, "Anil Verma")
    turn(shops.a, "Verma ji ke 450 udhaar")
    [a_row] = shops.a.get("/api/turns").json()
    turn(shops.b, "Aaj ka hisaab batao")
    # Another shop's row id is an unknown cursor, never a hint that the row exists.
    assert shops.b.get("/api/turns", params={"before": a_row["id"]}).status_code == 404
    assert shops.b.get("/api/turns", params={"before": str(uuid.uuid4())}).status_code == 404


def test_turn_log_rows_carry_the_session_shop_not_a_client_value(
    shops: Shops, db_factory: sessionmaker[Session]
) -> None:
    turn(shops.a, "Aaj ka hisaab batao")
    with unscoped_session(db_factory) as db:
        [row] = db.scalars(select(Turn)).all()
        assert str(row.shop_id) == shops.a_id
    # No request parameter can name a shop: an unknown one is ignored, not honoured.
    assert shops.b.get("/api/turns", params={"shop_id": shops.a_id}).json() == []


def test_the_turns_and_reminders_routes_reject_anonymous_callers(
    api: Callable[[], TestClient],
) -> None:
    anonymous = api()
    assert anonymous.get("/api/turns").status_code == 401
    assert anonymous.get("/api/reminders").status_code == 401
