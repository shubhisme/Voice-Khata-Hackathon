"""``GET /api/dashboard`` (UI redesign B-1): numbers, series, activity, empty shop."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy.orm import Session, sessionmaker
from test_ui_a1_support import (
    FROZEN,
    at,
    ensure_dashboard_route,
    freeze_clock,
    message,
    new_customer,
    payment,
    seed_history,
    shop_db,
    udhaar,
)

from app.models import MessageKind, OutboundStatus


@pytest.fixture(autouse=True)
def _route_and_clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    ensure_dashboard_route()
    freeze_clock(monkeypatch)
    yield


@pytest.fixture
def owner(client: TestClient) -> TestClient:
    signup(client)
    return client


def _shop_id(client: TestClient) -> str:
    shop_id: str = client.get("/api/auth/me").json()["id"]
    return shop_id


def _dashboard(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/dashboard")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_dashboard_needs_a_session(api: Callable[[], TestClient]) -> None:
    assert api().get("/api/dashboard").status_code == 401


def test_new_shop_is_all_zeros_with_a_full_empty_series(owner: TestClient) -> None:
    body = _dashboard(owner)
    assert body["total_outstanding_paise"] == 0
    assert body["collected_today_paise"] == 0
    assert body["overdue_paise"] == 0
    assert body["overdue_count"] == 0
    assert body["risky_count"] == 0
    assert body["today_entry_count"] == 0
    assert body["remind_today"] == []
    assert body["activity"] == []
    series = body["series_30d"]
    assert len(series) == 30
    assert series[0]["day"] == "2026-11-01"
    assert series[-1]["day"] == "2026-11-30"
    assert all(row["udhaar_paise"] == 0 and row["payment_paise"] == 0 for row in series)
    assert body["as_of"].startswith("2026-11-30T04:30:00")


def test_numbers_on_a_hand_made_history(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        seed_history(db)
    body = _dashboard(owner)
    # Verma 25000 open + Gupta 30000 left + Sharma 7000 (the reversed 3000 does not count).
    assert body["total_outstanding_paise"] == 62000
    assert body["collected_today_paise"] == 20000
    # Overdue: Verma's 25000 (10 days late) and what Gupta still owes, 30000 (4 days late).
    assert body["overdue_paise"] == 55000
    assert body["overdue_count"] == 2
    assert body["risky_count"] == 1  # Verma: three udhaar paid 40 days late
    # Created today and not a reversal: Gupta's payment, Sharma's 7000 and the cancelled 3000.
    assert body["today_entry_count"] == 3
    assert [r["customer_name"] for r in body["remind_today"]] == ["Verma ji", "Gupta ji"]
    verma, gupta = body["remind_today"]
    assert (verma["amount_paise"], verma["days_late"]) == (25000, 10)
    assert (gupta["amount_paise"], gupta["days_late"]) == (30000, 4)
    assert verma["customer_area"] == "Gali 4"
    assert gupta["customer_area"] is None
    assert verma["reliability"]["badge"] == "risky"
    assert 0 <= verma["reliability"]["score"] < 40
    assert gupta["reliability"] == {"badge": "new", "score": None}


def test_series_is_30_days_oldest_first_and_nets_out_reversed_entries(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        seed_history(db)
    series = _dashboard(owner)["series_30d"]
    days = [row["day"] for row in series]
    assert len(series) == 30
    assert days == sorted(days)
    assert days[0] == "2026-11-01"
    by_day = {row["day"]: row for row in series}
    # 1 Nov is inside the window; Verma's September and October entries are not.
    assert by_day["2026-11-01"]["udhaar_paise"] == 25000
    assert by_day["2026-11-10"]["udhaar_paise"] == 50000
    # Today: Sharma's 7000 (the reversed 3000 and its reversal are excluded), Gupta's 20000.
    assert by_day["2026-11-30"] == {
        "day": "2026-11-30",
        "udhaar_paise": 7000,
        "payment_paise": 20000,
    }
    assert sum(row["udhaar_paise"] for row in series) == 25000 + 50000 + 7000
    assert sum(row["payment_paise"] for row in series) == 20000
    assert by_day["2026-11-15"] == {"day": "2026-11-15", "udhaar_paise": 0, "payment_paise": 0}


def test_series_uses_the_ist_day_not_the_utc_day(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        customer = new_customer(db, "Boundary ji")
        # 18:29 UTC on 28 Nov is 23:59 IST on 28 Nov; 18:30 UTC is 00:00 IST on 29 Nov.
        udhaar(db, customer, 1100, at("2026-11-28", 18, 29))
        udhaar(db, customer, 2200, at("2026-11-28", 18, 30))
        # 23:59 IST on 29 Nov is 18:29 UTC; the first minute of 30 Nov (IST) is 18:30 UTC.
        payment(db, customer, 300, at("2026-11-29", 18, 29))
        payment(db, customer, 400, at("2026-11-29", 18, 30))
        db.commit()
    body = _dashboard(owner)
    by_day = {row["day"]: row for row in body["series_30d"]}
    assert by_day["2026-11-28"]["udhaar_paise"] == 1100
    assert by_day["2026-11-29"]["udhaar_paise"] == 2200
    assert by_day["2026-11-29"]["payment_paise"] == 300
    assert by_day["2026-11-30"]["payment_paise"] == 400
    assert body["collected_today_paise"] == 400
    assert body["today_entry_count"] == 1


def test_series_drops_entries_older_than_30_days(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        customer = new_customer(db, "Old ji")
        udhaar(db, customer, 900, at("2026-10-31", 6))  # 30 days before today: outside
        udhaar(db, customer, 800, at("2026-11-01", 6))  # the oldest of the 30 days
        db.commit()
    series = _dashboard(owner)["series_30d"]
    assert series[0] == {"day": "2026-11-01", "udhaar_paise": 800, "payment_paise": 0}
    assert sum(row["udhaar_paise"] for row in series) == 800


def test_activity_is_newest_first_capped_at_8_with_names_and_kinds(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        seed_history(db)
    activity = _dashboard(owner)["activity"]
    assert len(activity) == 8
    assert [(a["customer_name"], a["kind"], a["amount_paise"]) for a in activity[:4]] == [
        ("Sharma ji", "reversal", 3000),
        ("Gupta ji", "payment", 20000),
        ("Sharma ji", "udhaar", 3000),
        ("Sharma ji", "udhaar", 7000),
    ]
    assert set(activity[0]) == {
        "entry_id",
        "customer_id",
        "customer_name",
        "kind",
        "amount_paise",
        "created_at",
        "confirmation",
        "whatsapp_status",
    }
    assert activity[0]["confirmation"] is None
    assert activity[0]["whatsapp_status"] is None


def test_activity_carries_the_latest_whatsapp_status(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        customer = new_customer(db, "Chat ji")
        entry = udhaar(db, customer, 5000, at("2026-11-30", 1, 0))
        kind = MessageKind.CONFIRMATION
        message(db, customer, entry, kind, OutboundStatus.SENT, at("2026-11-30", 1, 1))
        message(db, customer, entry, kind, OutboundStatus.DELIVERED, at("2026-11-30", 1, 2))
        db.commit()
    activity = _dashboard(owner)["activity"]
    assert activity[0]["whatsapp_status"] == "delivered"
