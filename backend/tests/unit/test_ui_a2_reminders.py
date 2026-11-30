"""UI redesign B-6: ``GET /api/reminders`` (read only, shop-scoped, newest first)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy.orm import Session, sessionmaker

from app.models import Reminder, ReminderStatus, ReminderTone
from app.tenancy import unscoped_session

KEYS = {"id", "customer_id", "entry_id", "tone", "status", "due_date", "sent_at", "failure_reason"}
BASE = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)


def make_customer_with_entry(client: TestClient, name: str) -> tuple[str, str]:
    """(customer id, entry id) created through the API, so both belong to the logged-in shop."""
    created = client.post("/api/customers", json={"name": name})
    assert created.status_code == 201, created.text
    customer_id: str = created.json()["id"]
    entry = client.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": "udhaar", "amount_paise": 45_000},
    )
    assert entry.status_code == 201, entry.text
    return customer_id, entry.json()["entry"]["id"]


def add_reminder(
    factory: sessionmaker[Session],
    shop_id: str,
    customer_id: str,
    entry_id: str,
    *,
    tone: ReminderTone,
    status: ReminderStatus,
    age_days: int = 0,
    due: date | None = None,
    sent_at: datetime | None = None,
    failure_reason: str | None = None,
) -> str:
    reminder_id = uuid.uuid4()
    with unscoped_session(factory) as db:
        db.add(
            Reminder(
                id=reminder_id,
                shop_id=uuid.UUID(shop_id),
                entry_id=uuid.UUID(entry_id),
                customer_id=uuid.UUID(customer_id),
                tone=tone,
                status=status,
                seq=list(ReminderTone).index(tone),
                due_date=due,
                sent_at=sent_at,
                failure_reason=failure_reason,
                created_at=BASE - timedelta(days=age_days),
            )
        )
        db.commit()
    return str(reminder_id)


def seed_two_customers(
    client: TestClient, factory: sessionmaker[Session]
) -> tuple[str, dict[str, str], dict[str, str]]:
    shop_id: str = signup(client)["id"]
    c1, e1 = make_customer_with_entry(client, "Anil Verma")
    c2, e2 = make_customer_with_entry(client, "Mohan Gupta")
    ids: dict[str, str] = {
        # Oldest first by created_at: gentle (3 days ago), firm (2), the other customer's (1).
        "gentle": add_reminder(
            factory, shop_id, c1, e1, tone=ReminderTone.GENTLE, status=ReminderStatus.QUEUED,
            age_days=3, due=date(2026, 11, 18),
        ),
        "firm": add_reminder(
            factory, shop_id, c1, e1, tone=ReminderTone.FIRM, status=ReminderStatus.FAILED,
            age_days=2, due=date(2026, 11, 19), failure_reason="63016 outside_24h_window",
        ),
        "other": add_reminder(
            factory, shop_id, c2, e2, tone=ReminderTone.GENTLE, status=ReminderStatus.SENT,
            age_days=1, due=date(2026, 11, 20), sent_at=BASE,
        ),
    }
    return shop_id, {"anil": c1, "mohan": c2}, ids


def test_lists_newest_first_with_statuses_exactly_as_stored(
    client: TestClient, db_factory: sessionmaker[Session]
) -> None:
    _, customers, ids = seed_two_customers(client, db_factory)
    response = client.get("/api/reminders")
    assert response.status_code == 200, response.text
    rows: list[dict[str, Any]] = response.json()
    assert [r["id"] for r in rows] == [ids["other"], ids["firm"], ids["gentle"]]
    assert all(set(r) == KEYS for r in rows)
    assert [r["status"] for r in rows] == ["sent", "failed", "queued"]  # as stored, not invented
    assert [r["tone"] for r in rows] == ["gentle", "firm", "gentle"]
    firm = rows[1]
    assert firm["customer_id"] == customers["anil"]
    assert firm["due_date"] == "2026-11-19"
    assert firm["failure_reason"] == "63016 outside_24h_window"
    assert firm["sent_at"] is None
    assert rows[0]["sent_at"] is not None


def test_customer_filter_and_limit(client: TestClient, db_factory: sessionmaker[Session]) -> None:
    _, customers, ids = seed_two_customers(client, db_factory)
    only_anil = client.get("/api/reminders", params={"customer_id": customers["anil"]}).json()
    assert [r["id"] for r in only_anil] == [ids["firm"], ids["gentle"]]
    only_mohan = client.get("/api/reminders", params={"customer_id": customers["mohan"]}).json()
    assert [r["id"] for r in only_mohan] == [ids["other"]]
    assert client.get("/api/reminders", params={"customer_id": str(uuid.uuid4())}).json() == []

    limited = client.get("/api/reminders", params={"limit": 1}).json()
    assert [r["id"] for r in limited] == [ids["other"]]


def test_limit_bounds_and_bad_customer_id(client: TestClient) -> None:
    signup(client)
    assert client.get("/api/reminders", params={"limit": 0}).status_code == 422
    assert client.get("/api/reminders", params={"limit": 201}).status_code == 422
    assert client.get("/api/reminders", params={"limit": 200}).status_code == 200
    assert client.get("/api/reminders", params={"customer_id": "nope"}).status_code == 422


def test_empty_for_a_shop_with_no_reminders(client: TestClient) -> None:
    signup(client)
    assert client.get("/api/reminders").json() == []


def test_reminders_need_a_session_and_have_no_write_route(client: TestClient) -> None:
    assert client.get("/api/reminders").status_code == 401
    signup(client)
    assert client.post("/api/reminders", json={}).status_code == 405
    assert client.put("/api/reminders", json={}).status_code == 405
