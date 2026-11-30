"""Cross-tenant isolation for the UI redesign A1 reads: shop A never sees shop B's data on
``/api/dashboard``, ``/api/customers/summary`` or ``/api/entries`` (with every new filter)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy.orm import Session, sessionmaker
from test_ui_a1_support import (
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


@dataclass
class TwoShops:
    a: TestClient
    b: TestClient
    a_customer: str
    b_customer: str
    a_entry: str
    b_entry: str
    b_ids: dict[str, uuid.UUID]


@pytest.fixture
def shops(api: Callable[[], TestClient], db_factory: sessionmaker[Session]) -> TwoShops:
    """Shop A: one small customer. Shop B: the full dashboard history (a risky, overdue
    customer, a reversal, a payment today) plus a WhatsApp message on its newest entry."""
    a, b = api(), api()
    a_id = signup(a, shop_name="Shop A")["id"]
    b_id = signup(b, shop_name="Shop B")["id"]
    with shop_db(db_factory, a_id) as db:
        mine = new_customer(db, "Anil A", "Lane A")
        a_entry = udhaar(db, mine, 1234, at("2026-11-29", 6))
        db.commit()
    with shop_db(db_factory, b_id) as db:
        b_ids = seed_history(db)
        b_entry = udhaar(db, b_ids["sharma"], 99999, at("2026-11-30", 3, 45))
        message(
            db, b_ids["sharma"], b_entry, MessageKind.CONFIRMATION, OutboundStatus.SENT,
            at("2026-11-30", 3, 46),
        )
        payment(db, b_ids["gupta"], 100, at("2026-11-30", 3, 50))
        db.commit()
    return TwoShops(
        a=a,
        b=b,
        a_customer=str(mine),
        b_customer=str(b_ids["verma"]),
        a_entry=str(a_entry),
        b_entry=str(b_entry),
        b_ids=b_ids,
    )


def _text(value: Any) -> str:
    return str(value)


def test_a_dashboard_shows_only_a(shops: TwoShops) -> None:
    body = shops.a.get("/api/dashboard").json()
    assert body["total_outstanding_paise"] == 1234
    assert body["collected_today_paise"] == 0
    assert body["overdue_paise"] == 0
    assert body["overdue_count"] == 0
    assert body["risky_count"] == 0
    assert body["today_entry_count"] == 0
    assert body["remind_today"] == []
    assert [row["customer_name"] for row in body["activity"]] == ["Anil A"]
    assert [row["entry_id"] for row in body["activity"]] == [shops.a_entry]
    assert sum(row["udhaar_paise"] for row in body["series_30d"]) == 1234
    assert sum(row["payment_paise"] for row in body["series_30d"]) == 0
    text = _text(body)
    for name in ("Verma", "Gupta", "Sharma", "Gali 4", shops.b_entry, shops.b_customer):
        assert name not in text


def test_b_dashboard_shows_only_b(shops: TwoShops) -> None:
    body = shops.b.get("/api/dashboard").json()
    assert body["risky_count"] == 1
    assert body["overdue_count"] == 2
    assert "Anil A" not in _text(body)
    assert shops.a_entry not in _text(body)


def test_a_client_sent_shop_id_changes_nothing_on_the_dashboard(shops: TwoShops) -> None:
    plain = shops.a.get("/api/dashboard").json()
    spoofed = shops.a.get(
        "/api/dashboard",
        params={"shop_id": str(uuid.uuid4())},
        headers={"X-Shop-Id": str(uuid.uuid4())},
    ).json()
    assert spoofed == plain


def test_a_summary_lists_only_a_customers(shops: TwoShops) -> None:
    response = shops.a.get("/api/customers/summary")
    assert response.status_code == 200
    rows = response.json()
    assert [row["name"] for row in rows] == ["Anil A"]
    assert rows[0]["reliability"] == {"badge": "new", "score": None}
    assert shops.b_customer not in _text(rows)
    # Verma is risky in shop B; nothing of that reaches A.
    assert "risky" not in _text(rows)


def test_a_entries_list_never_contains_b_entries(shops: TwoShops) -> None:
    for params in (
        {},
        {"kind": "udhaar"},
        {"kind": "payment"},
        {"kind": "reversal"},
        {"date_from": "2026-01-01", "date_to": "2026-12-31"},
        {"date_from": "2026-11-30"},
        {"limit": 500, "offset": 0},
    ):
        response = shops.a.get("/api/entries", params=params)
        assert response.status_code == 200, (params, response.text)
        rows = response.json()
        assert all(row["id"] == shops.a_entry for row in rows), params
        assert all(row["customer_name"] == "Anil A" for row in rows), params
        assert "Verma" not in _text(rows) and "Gupta" not in _text(rows)


def test_a_cannot_list_bs_customer_entries_even_with_filters(shops: TwoShops) -> None:
    unknown = shops.a.get("/api/entries", params={"customer_id": str(uuid.uuid4())})
    assert unknown.status_code == 404
    for extra in ({}, {"kind": "udhaar"}, {"date_from": "2026-01-01"}, {"offset": 1}):
        response = shops.a.get("/api/entries", params={"customer_id": shops.b_customer, **extra})
        assert response.status_code == 404, extra
        # Same answer as for an id that does not exist at all: existence does not leak.
        assert response.json() == unknown.json()
    # B itself still gets the rows (with their running balance).
    own = shops.b.get("/api/entries", params={"customer_id": shops.b_customer})
    assert own.status_code == 200
    assert own.json() and all(row["balance_after_paise"] is not None for row in own.json())


def test_a_cannot_read_bs_entry_or_its_whatsapp_status(shops: TwoShops) -> None:
    assert shops.a.get(f"/api/entries/{shops.b_entry}").status_code == 404
    mine = shops.a.get(f"/api/entries/{shops.a_entry}").json()
    assert mine["whatsapp_status"] is None
    theirs = shops.b.get(f"/api/entries/{shops.b_entry}").json()
    assert theirs["whatsapp_status"] == "sent"
    assert theirs["customer_name"] == "Sharma ji"


def test_the_dashboards_do_not_leak_in_the_other_direction_either(shops: TwoShops) -> None:
    activity = shops.b.get("/api/dashboard").json()["activity"]
    assert shops.a_entry not in [row["entry_id"] for row in activity]
    entries = shops.b.get("/api/entries", params={"limit": 500}).json()
    assert shops.a_entry not in [row["id"] for row in entries]
