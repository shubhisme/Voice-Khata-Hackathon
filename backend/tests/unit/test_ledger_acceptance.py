"""Feature 06 acceptance criteria: explicit tests for each requirement from the spec image.

These tests duplicate some coverage from test_ledger_service.py and test_entries_api.py,
but they explicitly verify the exact acceptance criteria numbered in the feature spec.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy.orm import Session, sessionmaker

from app.models import Customer, Entry, EntryKind, Language, Shop
from app.models.entry import AppendOnlyError
from app.services import ledger
from app.services.ledger import LineItem
from app.tenancy import shop_scoped_session, unscoped_session


@pytest.fixture
def shop_session(db_factory: sessionmaker[Session]) -> tuple[uuid.UUID, sessionmaker[Session]]:
    """A seeded shop with one customer, returns (shop_id, session_factory)."""
    with unscoped_session(db_factory) as db:
        shop = Shop(
            email="test@example.com",
            password_hash="x",
            name="Test Shop",
            owner_name="Owner",
            preferred_language=Language.HINDI,
        )
        db.add(shop)
        db.flush()
        customer = Customer(shop_id=shop.id, name="Sharma ji")
        db.add(customer)
        db.commit()
        return shop.id, db_factory


# ---------------------------------------------------------------- Acceptance 1


def test_acceptance_1_saving_udhaar_creates_entry_with_all_fields(
    shop_session: tuple[uuid.UUID, sessionmaker[Session]],
) -> None:
    """[] Saving an udhaar creates an entry with raw text, shop, customer, amount,
    items, promise date, and timestamp."""
    shop_id, factory = shop_session
    turn_id = uuid.uuid4()

    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        items = [
            LineItem(name="चावल", qty=Decimal("2"), unit="kilo", amount_paise=30000),
            LineItem(name="tel", qty=Decimal("1.5")),
        ]

        result = ledger.record_udhaar(
            db,
            customer.id,
            45000,
            items=items,
            promise_date=datetime.now(UTC).date(),
            promise_phrase="kal",
            raw_text="शर्मा जी के 450 उधार, कल देंगे",
            note="Test entry",
            turn_id=turn_id,
            seq_in_turn=0,
        )
        db.commit()

    # Verify: read back from a fresh session
    with shop_scoped_session(shop_id, factory) as db:
        entry = db.query(Entry).filter(Entry.id == result.created[0].id).one()

        # All audit fields present
        assert entry.shop_id == shop_id
        assert entry.customer_id == customer.id
        assert entry.kind == EntryKind.UDHAAR
        assert entry.amount_paise == 45000
        assert type(entry.amount_paise) is int  # never float
        assert entry.raw_text == "शर्मा जी के 450 उधार, कल देंगे"
        assert entry.items is not None
        assert len(entry.items) == 2
        assert entry.promise_date is not None
        assert entry.promise_phrase == "kal"
        assert entry.note == "Test entry"
        assert entry.turn_id == turn_id
        assert entry.seq_in_turn == 0
        assert entry.created_at is not None
        assert entry.created_at.tzinfo is not None
        assert entry.reverses_entry_id is None
        assert entry.replaces_entry_id is None


# ---------------------------------------------------------------- Acceptance 2


def test_acceptance_2_payment_300_against_200_oldest_plus_450_settles_correctly(
    shop_session: tuple[uuid.UUID, sessionmaker[Session]],
) -> None:
    """[] A 300 payment against 200 (oldest) + 450 settles the 200 fully and 100 of
    the 450; shown correctly."""
    shop_id, factory = shop_session

    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        # Record oldest udhaar: 200
        old_result = ledger.record_udhaar(
            db,
            customer.id,
            20000,
            raw_text="Sharma ji ke 200 udhaar",
        )
        old_id = old_result.created[0].id

        # Record newer udhaar: 450
        new_result = ledger.record_udhaar(
            db,
            customer.id,
            45000,
            raw_text="Sharma ji ke 450 udhaar",
        )
        new_id = new_result.created[0].id

        # Pay 300
        payment_result = ledger.record_payment(
            db,
            customer.id,
            30000,
            raw_text="Sharma ji ne 300 wapas diye",
        )
        db.commit()

        settlement = payment_result.settlement

        # Verify settlement logic
        assert settlement.settled_udhaar_ids == (old_id,), "200 should be fully settled"
        assert len(settlement.open_udhaar) == 1, "450 should still be open"

        open_udhaar = settlement.open_udhaar[0]
        assert open_udhaar.entry_id == new_id
        assert open_udhaar.paid_paise == 10000, "100 of 450 should be paid"
        assert open_udhaar.remaining_paise == 35000, "350 should remain"

        # Balance should be 350
        assert settlement.balance_paise == 35000
        assert settlement.outstanding_paise == 35000
        assert settlement.credit_paise == 0

        # Check allocations
        allocations = settlement.allocations_for(payment_result.created[0].id)
        assert len(allocations) == 2
        # First allocation: payment → old udhaar (200)
        assert allocations[0].udhaar_id == old_id
        assert allocations[0].amount_paise == 20000
        # Second allocation: payment → new udhaar (100)
        assert allocations[1].udhaar_id == new_id
        assert allocations[1].amount_paise == 10000


# ---------------------------------------------------------------- Acceptance 3


def test_acceptance_3_nahi_nahi_540_tha_after_saving_450_results_in_net_540_with_audit_trail(
    shop_session: tuple[uuid.UUID, sessionmaker[Session]],
) -> None:
    """[] "Nahi nahi, 540 tha" after saving 450 results in a net 540 owed, with an
    audit trail of the correction."""
    shop_id, factory = shop_session

    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        # Save 450 udhaar
        original_result = ledger.record_udhaar(
            db,
            customer.id,
            45000,
            items=[LineItem(name="doodh")],
            promise_phrase="kal",
            raw_text="Sharma ji ke 450 udhaar",
        )
        original_id = original_result.created[0].id
        original_turn_id = original_result.created[0].turn_id

        # Correct to 540
        corrected_result = ledger.correct_last(
            db,
            54000,
            raw_text="Nahi nahi, 540 tha",
        )
        db.commit()

        # Verify the action
        assert corrected_result.action == ledger.LedgerAction.CORRECT_LAST
        assert corrected_result.reversed_entry is not None
        assert corrected_result.reversed_entry.id == original_id

        # Two new entries: reversal and replacement
        assert len(corrected_result.created) == 2

        # Net balance should be 540
        assert corrected_result.settlement.balance_paise == 54000

    # Verify audit trail in a fresh session
    with shop_scoped_session(shop_id, factory) as db:
        all_entries = db.query(Entry).order_by(Entry.created_at, Entry.seq_in_turn, Entry.id).all()
        assert len(all_entries) == 3, "Original + reversal + replacement"

        # Original entry is untouched
        original = next(e for e in all_entries if e.id == original_id)
        assert original.amount_paise == 45000
        assert original.kind == EntryKind.UDHAAR
        assert original.raw_text == "Sharma ji ke 450 udhaar"

        # Reversal entry
        reversal_entry = next(e for e in all_entries if e.kind == EntryKind.REVERSAL)
        assert reversal_entry.reverses_entry_id == original_id
        assert reversal_entry.amount_paise == 45000
        assert reversal_entry.raw_text == "Nahi nahi, 540 tha"

        # Replacement entry
        replacement_entry = next(
            e
            for e in all_entries
            if e.id != original_id and e.kind == EntryKind.UDHAAR and e.id != reversal_entry.id
        )
        assert replacement_entry.replaces_entry_id == original_id
        assert replacement_entry.amount_paise == 54000
        assert replacement_entry.kind == EntryKind.UDHAAR
        assert replacement_entry.raw_text == "Nahi nahi, 540 tha"
        # Copies items and promise from original
        assert replacement_entry.items == [{"name": "doodh"}]
        assert replacement_entry.promise_phrase == "kal"
        # Same turn as original
        assert replacement_entry.turn_id == original_turn_id


# ---------------------------------------------------------------- Acceptance 4


def test_acceptance_4_pichla_entry_hatao_reverses_only_last_entry(
    shop_session: tuple[uuid.UUID, sessionmaker[Session]],
) -> None:
    """[] "Pichla entry hatao" reverses only the last entry of that shop. Overpayment
    is recorded as customer credit, shown clearly."""
    shop_id, factory = shop_session

    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        # Create first entry
        first = ledger.record_udhaar(db, customer.id, 10000, raw_text="First entry")
        first_id = first.created[0].id

        # Create second entry (this will be the "last")
        second = ledger.record_udhaar(db, customer.id, 20000, raw_text="Second entry")
        second_id = second.created[0].id

        # Undo last
        undo_result = ledger.undo_last(db, raw_text="Pichla entry hatao")
        db.commit()

        # Verify only the second (last) entry was reversed
        assert undo_result.action == ledger.LedgerAction.UNDO_LAST
        assert undo_result.reversed_entry is not None
        assert undo_result.reversed_entry.id == second_id
        assert undo_result.created[0].reverses_entry_id == second_id

        # Balance should be only the first entry
        assert undo_result.settlement.balance_paise == 10000

    # Test overpayment scenario
    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        # First entry still exists (10000)
        # Pay more than owed
        overpay = ledger.record_payment(db, customer.id, 15000, raw_text="15000 paid")
        db.commit()

        # Should show as negative balance (credit)
        assert overpay.settlement.balance_paise == -5000
        assert overpay.settlement.credit_paise == 5000
        assert overpay.settlement.outstanding_paise == 0
        assert len(overpay.settlement.settled_udhaar_ids) == 1
        assert overpay.settlement.settled_udhaar_ids[0] == first_id


# ---------------------------------------------------------------- Acceptance 5


def test_acceptance_5_no_financial_row_ever_updated_or_deleted(
    shop_session: tuple[uuid.UUID, sessionmaker[Session]],
) -> None:
    """[] No financial row is ever updated or deleted in place (test)."""
    shop_id, factory = shop_session

    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        # Create an entry
        result = ledger.record_udhaar(db, customer.id, 45000)
        entry_id = result.created[0].id
        db.commit()

        # Try to update the entry directly (should raise)
        entry = db.get(Entry, entry_id)
        assert entry is not None
        entry.amount_paise = 54000
        with pytest.raises(AppendOnlyError, match="append-only"):
            db.flush()
        db.rollback()

        # Try to delete the entry directly (should raise)
        entry = db.get(Entry, entry_id)
        assert entry is not None
        db.delete(entry)
        with pytest.raises(AppendOnlyError, match="append-only"):
            db.flush()
        db.rollback()

    # Verify entry still exists unchanged
    with shop_scoped_session(shop_id, factory) as db:
        entry = db.query(Entry).filter(Entry.id == entry_id).one()
        assert entry.amount_paise == 45000


# ---------------------------------------------------------------- Acceptance 6


def test_acceptance_6_money_arithmetic_uses_integers_decimal_only(
    shop_session: tuple[uuid.UUID, sessionmaker[Session]],
) -> None:
    """[] Money arithmetic uses integers/Decimal only."""
    shop_id, factory = shop_session

    with shop_scoped_session(shop_id, factory) as db:
        customer = db.query(Customer).first()
        assert customer is not None

        # Reject float amounts
        with pytest.raises(ledger.InvalidEntryError):
            ledger.record_udhaar(db, customer.id, 450.0)  # type: ignore[arg-type]

        with pytest.raises(ledger.InvalidEntryError):
            ledger.record_payment(db, customer.id, 100.5)  # type: ignore[arg-type]

        # Accept only int
        result = ledger.record_udhaar(db, customer.id, 45000)
        assert type(result.created[0].amount_paise) is int

        # Settlement returns only integers
        settlement = ledger.balance_for(db, customer.id)
        assert type(settlement.balance_paise) is int
        assert type(settlement.outstanding_paise) is int
        assert type(settlement.credit_paise) is int

        for open_udhaar in settlement.open_udhaar:
            assert type(open_udhaar.amount_paise) is int
            assert type(open_udhaar.paid_paise) is int
            assert type(open_udhaar.remaining_paise) is int


# ---------------------------------------------------------------- API tests


def test_acceptance_via_http_all_scenarios(client: TestClient) -> None:
    """All acceptance criteria exercised through the HTTP API."""
    signup(client)

    # Create a customer
    customer_response = client.post("/api/customers", json={"name": "Sharma ji"})
    assert customer_response.status_code == 201
    customer_id = customer_response.json()["id"]

    # Acceptance 1: Create udhaar with all fields
    udhaar_response = client.post(
        "/api/entries",
        json={
            "customer_id": customer_id,
            "kind": "udhaar",
            "amount_paise": 45000,
            "items": [{"name": "चावल", "qty": 2, "unit": "kilo"}],
            "promise_date": "2026-12-01",
            "promise_phrase": "kal",
            "raw_text": "Sharma ji ke 450 udhaar",
            "note": "test",
        },
    )
    assert udhaar_response.status_code == 201
    entry_data = udhaar_response.json()
    assert entry_data["entry"]["amount_paise"] == 45000
    assert entry_data["entry"]["raw_text"] == "Sharma ji ke 450 udhaar"
    assert entry_data["balance"]["balance_paise"] == 45000

    # Acceptance 3: Correct last
    correct_response = client.post("/api/entries/correct-last", json={"amount_paise": 54000})
    assert correct_response.status_code == 200
    correct_data = correct_response.json()
    assert correct_data["action"] == "correct_last"
    assert correct_data["balance"]["balance_paise"] == 54000
    assert len(correct_data["created"]) == 2  # reversal + replacement

    # Acceptance 2: Payment settlement, on a fresh customer (the first one already owes 540,
    # which oldest-first settlement would rightly pay off first).
    fresh = client.post("/api/customers", json={"name": "Verma ji"})
    assert fresh.status_code == 201
    fresh_id = fresh.json()["id"]
    client.post(
        "/api/entries",
        json={"customer_id": fresh_id, "kind": "udhaar", "amount_paise": 20000},
    )
    client.post(
        "/api/entries",
        json={"customer_id": fresh_id, "kind": "udhaar", "amount_paise": 45000},
    )
    payment_response = client.post(
        "/api/entries",
        json={"customer_id": fresh_id, "kind": "payment", "amount_paise": 30000},
    )
    assert payment_response.status_code == 201
    # Should have allocated 200 to first, 100 to second
    allocations = payment_response.json()["allocations"]
    assert len(allocations) == 2
    assert allocations[0]["amount_paise"] == 20000
    assert allocations[1]["amount_paise"] == 10000

    # Acceptance 4: Undo last
    undo_response = client.post("/api/entries/undo-last", json={})
    assert undo_response.status_code == 200
    assert undo_response.json()["action"] == "undo_last"

    # Acceptance 6: Reject float amounts via API
    float_response = client.post(
        "/api/entries",
        json={"customer_id": customer_id, "kind": "udhaar", "amount_paise": 450.5},
    )
    assert float_response.status_code == 422

    # Acceptance 5: No PATCH/PUT/DELETE routes
    entry_id = udhaar_response.json()["entry"]["id"]
    assert client.patch(f"/api/entries/{entry_id}", json={"amount_paise": 1000}).status_code == 405
    assert client.put(f"/api/entries/{entry_id}", json={"amount_paise": 1000}).status_code == 405
    # JSON content type, so the CSRF guard (415) lets the request reach routing.
    assert client.request("DELETE", f"/api/entries/{entry_id}", json={}).status_code == 405
