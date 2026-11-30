"""``GET /api/entries`` filters, names, ``balance_after_paise``, ``whatsapp_status``
(UI redesign B-3 and B-4)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy.orm import Session, sessionmaker
from test_ui_a1_support import at, message, new_customer, payment, reverse, shop_db, udhaar

from app.models import MessageKind, OutboundStatus


@pytest.fixture
def owner(client: TestClient) -> TestClient:
    signup(client)
    return client


def _shop_id(client: TestClient) -> str:
    shop_id: str = client.get("/api/auth/me").json()["id"]
    return shop_id


def _list(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    response = client.get("/api/entries", params=params)
    assert response.status_code == 200, response.text
    rows: list[dict[str, Any]] = response.json()
    return rows


def _api_customer(client: TestClient, name: str = "Sharma ji", area: str | None = None) -> str:
    response = client.post("/api/customers", json={"name": name, "area": area})
    assert response.status_code == 201, response.text
    customer_id: str = response.json()["id"]
    return customer_id


def _api_entry(client: TestClient, customer_id: str, kind: str, paise: int) -> str:
    response = client.post(
        "/api/entries", json={"customer_id": customer_id, "kind": kind, "amount_paise": paise}
    )
    assert response.status_code == 201, response.text
    entry_id: str = response.json()["entry"]["id"]
    return entry_id


# ------------------------------------------------------------------------ B-3: filters


@pytest.fixture
def dated(owner: TestClient, db_factory: sessionmaker[Session]) -> dict[str, Any]:
    """One customer with four entries on chosen IST days, and another with one."""
    with shop_db(db_factory, _shop_id(owner)) as db:
        sharma = new_customer(db, "Sharma ji", "Station Road")
        verma = new_customer(db, "Verma ji")
        first = udhaar(db, sharma, 10000, at("2026-11-10", 6))  # 10 Nov IST
        paid = payment(db, sharma, 4000, at("2026-11-12", 6))  # 12 Nov IST
        late = udhaar(db, sharma, 3000, at("2026-11-12", 20, 0))  # 13 Nov 01:30 IST
        last = udhaar(db, sharma, 2000, at("2026-11-20", 6))  # 20 Nov IST
        other = udhaar(db, verma, 999, at("2026-11-12", 7))
        db.commit()
    return {
        "sharma": str(sharma),
        "verma": str(verma),
        "first": str(first),
        "paid": str(paid),
        "late": str(late),
        "last": str(last),
        "other": str(other),
    }


def test_no_filters_still_lists_everything_newest_first(
    owner: TestClient, dated: dict[str, Any]
) -> None:
    ids = [row["id"] for row in _list(owner)]
    assert ids == [dated["last"], dated["late"], dated["other"], dated["paid"], dated["first"]]


def test_rows_carry_the_customer_name_and_area(owner: TestClient, dated: dict[str, Any]) -> None:
    rows = {row["id"]: row for row in _list(owner)}
    assert rows[dated["first"]]["customer_name"] == "Sharma ji"
    assert rows[dated["first"]]["customer_area"] == "Station Road"
    assert rows[dated["other"]]["customer_name"] == "Verma ji"
    assert rows[dated["other"]]["customer_area"] is None


def test_date_range_is_inclusive_and_uses_ist_days(
    owner: TestClient, dated: dict[str, Any]
) -> None:
    one_day = _list(owner, date_from="2026-11-12", date_to="2026-11-12")
    # The 20:00 UTC udhaar is already 13 Nov in India.
    assert [row["id"] for row in one_day] == [dated["other"], dated["paid"]]
    next_day = _list(owner, date_from="2026-11-13", date_to="2026-11-13")
    assert [row["id"] for row in next_day] == [dated["late"]]
    span = _list(owner, date_from="2026-11-12", date_to="2026-11-13")
    assert [row["id"] for row in span] == [dated["late"], dated["other"], dated["paid"]]
    only_from = _list(owner, date_from="2026-11-13")
    assert [row["id"] for row in only_from] == [dated["last"], dated["late"]]
    only_to = _list(owner, date_to="2026-11-10")
    assert [row["id"] for row in only_to] == [dated["first"]]


def test_kind_filter(owner: TestClient, dated: dict[str, Any]) -> None:
    payments = _list(owner, kind="payment")
    assert [row["id"] for row in payments] == [dated["paid"]]
    assert len(_list(owner, kind="udhaar")) == 4
    assert _list(owner, kind="reversal") == []


def test_reversal_kind_lists_reversals(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        customer = new_customer(db, "Sharma ji")
        entry = udhaar(db, customer, 500, at("2026-11-10"))
        reversal = reverse(db, entry, at("2026-11-11"))
        db.commit()
    assert [row["id"] for row in _list(owner, kind="reversal")] == [str(reversal)]


def test_offset_and_limit_page_through_the_list(owner: TestClient, dated: dict[str, Any]) -> None:
    everything = [row["id"] for row in _list(owner)]
    assert [row["id"] for row in _list(owner, limit=2)] == everything[:2]
    assert [row["id"] for row in _list(owner, limit=2, offset=1)] == everything[1:3]
    assert [row["id"] for row in _list(owner, limit=2, offset=4)] == everything[4:]
    assert _list(owner, offset=50) == []


def test_filters_combine_with_customer_id(owner: TestClient, dated: dict[str, Any]) -> None:
    rows = _list(owner, customer_id=dated["sharma"], kind="udhaar", date_from="2026-11-12")
    assert [row["id"] for row in rows] == [dated["last"], dated["late"]]


@pytest.mark.parametrize(
    "params",
    [
        {"date_from": "2026-13-45"},
        {"date_to": "not-a-date"},
        {"date_from": "2026-11-20", "date_to": "2026-11-10"},
        {"kind": "bogus"},
        {"offset": -1},
    ],
)
def test_bad_filters_are_422(owner: TestClient, params: dict[str, Any]) -> None:
    assert owner.get("/api/entries", params=params).status_code == 422


# ------------------------------------------------------------- B-4: balance after entry


def test_balance_after_replays_udhaar_payment_and_reversal(owner: TestClient) -> None:
    customer = _api_customer(owner)
    first = _api_entry(owner, customer, "udhaar", 20000)
    second = _api_entry(owner, customer, "udhaar", 45000)
    paid = _api_entry(owner, customer, "payment", 30000)
    reversed_response = owner.post(f"/api/entries/{paid}/reverse", json={})
    assert reversed_response.status_code == 200, reversed_response.text
    reversal = reversed_response.json()["created"][0]["id"]

    rows = _list(owner, customer_id=customer)
    assert [(row["id"], row["balance_after_paise"]) for row in rows] == [
        (reversal, 65000),  # the payment is undone
        (paid, 35000),  # as it was right after the payment, whatever happened later
        (second, 65000),
        (first, 20000),
    ]
    balance = owner.get(f"/api/customers/{customer}/balance").json()["balance_paise"]
    assert rows[0]["balance_after_paise"] == balance


def test_balance_after_goes_negative_for_an_advance(owner: TestClient) -> None:
    customer = _api_customer(owner)
    _api_entry(owner, customer, "udhaar", 10000)
    advance = _api_entry(owner, customer, "payment", 25000)
    rows = {row["id"]: row for row in _list(owner, customer_id=customer)}
    assert rows[advance]["balance_after_paise"] == -15000


def test_balance_after_is_null_without_a_customer_id(owner: TestClient) -> None:
    customer = _api_customer(owner)
    entry = _api_entry(owner, customer, "udhaar", 100)
    assert all(row["balance_after_paise"] is None for row in _list(owner))
    assert owner.get(f"/api/entries/{entry}").json()["balance_after_paise"] is None
    created = owner.post(
        "/api/entries", json={"customer_id": customer, "kind": "udhaar", "amount_paise": 5}
    ).json()
    assert created["entry"]["balance_after_paise"] is None


def test_balance_after_with_a_page_of_the_list(
    owner: TestClient, dated: dict[str, Any]
) -> None:
    rows = _list(owner, customer_id=dated["sharma"], limit=2, offset=1)
    # Sharma: +10000, -4000, +3000, +2000: balances 10000, 6000, 9000, 11000.
    assert [row["balance_after_paise"] for row in rows] == [9000, 6000]


def test_balance_after_is_right_with_filters_on(owner: TestClient, dated: dict[str, Any]) -> None:
    rows = _list(owner, customer_id=dated["sharma"], kind="payment")
    assert [row["balance_after_paise"] for row in rows] == [6000]


# --------------------------------------------------------------- B-4: whatsapp status


def test_whatsapp_status_is_the_latest_confirmation_or_correction(
    owner: TestClient, db_factory: sessionmaker[Session]
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        customer = new_customer(db, "Chat ji")
        quiet = udhaar(db, customer, 100, at("2026-11-10", 1))
        confirmed = udhaar(db, customer, 200, at("2026-11-10", 2))
        corrected = udhaar(db, customer, 300, at("2026-11-10", 3))
        reminded = udhaar(db, customer, 400, at("2026-11-10", 4))
        confirmation = MessageKind.CONFIRMATION
        # confirmed: queued, then a later row says delivered. Latest wins.
        queued, delivered = OutboundStatus.QUEUED, OutboundStatus.DELIVERED
        message(db, customer, confirmed, confirmation, queued, at("2026-11-10", 5, 0))
        message(db, customer, confirmed, confirmation, delivered, at("2026-11-10", 5, 1))
        # corrected: a sent confirmation, then a correction that could not be delivered.
        message(db, customer, corrected, confirmation, OutboundStatus.SENT, at("2026-11-10", 5, 0))
        message(
            db,
            customer,
            corrected,
            MessageKind.CORRECTION,
            OutboundStatus.UNDELIVERABLE,
            at("2026-11-10", 5, 5),
            reason="63016 outside_24h_window",
        )
        # reminded: only a reminder and a balance reply mention it, which are not about the entry.
        failed, sent = OutboundStatus.FAILED, OutboundStatus.SENT
        message(db, customer, reminded, MessageKind.REMINDER, failed, at("2026-11-10", 6))
        message(db, customer, None, MessageKind.BALANCE_REPLY, sent, at("2026-11-10", 7))
        db.commit()
    rows = {row["id"]: row for row in _list(owner)}
    assert rows[str(quiet)]["whatsapp_status"] is None
    assert rows[str(quiet)]["whatsapp_reason"] is None
    assert rows[str(confirmed)]["whatsapp_status"] == "delivered"
    assert rows[str(confirmed)]["whatsapp_reason"] is None
    assert rows[str(corrected)]["whatsapp_status"] == "undeliverable"
    assert rows[str(corrected)]["whatsapp_reason"] == "63016 outside_24h_window"
    assert rows[str(reminded)]["whatsapp_status"] is None
    one = owner.get(f"/api/entries/{confirmed}").json()
    assert one["whatsapp_status"] == "delivered"


@pytest.mark.parametrize("state", list(OutboundStatus))
def test_every_outbox_status_maps_to_its_name(
    owner: TestClient, db_factory: sessionmaker[Session], state: OutboundStatus
) -> None:
    with shop_db(db_factory, _shop_id(owner)) as db:
        customer = new_customer(db, "Chat ji")
        entry = udhaar(db, customer, 100, at("2026-11-10", 1))
        message(db, customer, entry, MessageKind.CONFIRMATION, state, at("2026-11-10", 2))
        db.commit()
    assert _list(owner)[0]["whatsapp_status"] == state.value


def test_an_entry_made_over_the_api_reports_its_confirmation_message(owner: TestClient) -> None:
    customer = _api_customer(owner)
    entry = _api_entry(owner, customer, "udhaar", 4500)
    body = owner.get(f"/api/entries/{entry}").json()
    # The mock channel queues and sends in the same request.
    assert body["whatsapp_status"] in {"queued", "sent"}
    assert body["confirmation"] is None  # nobody answered yet: the old field is unchanged
