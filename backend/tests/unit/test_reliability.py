"""Tests for reliability score and credit limit (feature 10)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.models import Customer, Entry, EntryKind, Language, Shop
from app.services import ledger, reliability
from app.services.confirmations import record as record_confirmation, ConfirmationState
from app.services.settlement import settle


def _make_shop(db_factory: sessionmaker[Session]) -> tuple[Shop, sessionmaker[Session]]:
    """Helper: create a shop and return it with the factory."""
    with db_factory() as db:
        shop = Shop(
            id=uuid.uuid4(),
            name="Test Shop",
            owner_name="Test Owner",
            email="test@test.test",
            preferred_language=Language.HINGLISH,
            password_hash="test_hash",
            default_credit_limit_paise=200000,
        )
        db.add(shop)
        db.commit()
        db.refresh(shop)
        return shop, db_factory


def _make_customer(shop: Shop, db_factory: sessionmaker[Session]) -> Customer:
    """Helper: create a customer."""
    with db_factory() as db:
        customer = Customer(
            id=uuid.uuid4(),
            shop_id=shop.id,
            name="Test Customer",
            area="Test Area",
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
        return customer


def test_new_customer_no_score(db_factory: sessionmaker[Session]) -> None:
    """A customer with fewer than 3 settled entries shows as "new"."""
    shop, _ = _make_shop(db_factory)
    customer = _make_customer(shop, db_factory)
    
    # Only 2 udhaar, both unpaid
    with db_factory() as db:
        ledger.record_udhaar(
            db, shop.id, customer.id, 10000, "Test 1", "text", uuid.uuid4()
        )
        ledger.record_udhaar(
            db, shop.id, customer.id, 20000, "Test 2", "text", uuid.uuid4()
        )
        db.commit()
    
    with db_factory() as db:
        score = reliability.customer_reliability(db, customer.id, today=date.today())
    
    assert score.score is None
    assert score.badge == reliability.ReliabilityBadge.NEW


def test_reliable_customer(db_factory: sessionmaker[Session]) -> None:
    """A customer who always pays on time gets a high score."""
    shop, _ = _make_shop(db_factory)
    customer = _make_customer(shop, db_factory)
    today = date.today()
    
    # 5 udhaar, all paid on or before promise date
    with db_factory() as db:
        for i in range(5):
            promise = today - timedelta(days=20 - i * 3)
            ledger.record_udhaar(
                db, shop.id, customer.id, 10000, f"Test {i}", "text", uuid.uuid4(),
                promise_date=promise,
            )
            ledger.record_payment(
                db, shop.id, customer.id, 10000, f"Payment {i}", "text", uuid.uuid4()
            )
        db.commit()
    
    with db_factory() as db:
        score = reliability.customer_reliability(db, customer.id, today=today)
    
    assert score.score is not None
    assert score.score >= 70  # Should be "reliable"
    assert score.badge == reliability.ReliabilityBadge.RELIABLE
    assert score.settled_on_time_count == 5
    assert score.settled_late_count == 0
    assert score.average_days_late == 0.0


def test_score_reproducibility(db_factory: sessionmaker[Session]) -> None:
    """Same history gives the same score every time."""
    shop, _ = _make_shop(db_factory)
    customer = _make_customer(shop, db_factory)
    today = date.today()
    
    # Create a fixed history
    with db_factory() as db:
        for i in range(5):
            promise = today - timedelta(days=20 - i * 3)
            ledger.record_udhaar(
                db, shop.id, customer.id, 10000, f"Test {i}", "text", uuid.uuid4(),
                promise_date=promise,
            )
            ledger.record_payment(
                db, shop.id, customer.id, 10000, f"Payment {i}", "text", uuid.uuid4()
            )
        db.commit()
    
    with db_factory() as db:
        score1 = reliability.customer_reliability(db, customer.id, today=today)
    
    with db_factory() as db:
        score2 = reliability.customer_reliability(db, customer.id, today=today)
    
    assert score1.score == score2.score
    assert score1.badge == score2.badge
    assert score1.average_days_late == score2.average_days_late


def test_check_over_limit() -> None:
    """check_over_limit detects when balance exceeds limit."""
    assert reliability.check_over_limit(balance_paise=250000, limit_paise=200000) is True
    assert reliability.check_over_limit(balance_paise=200000, limit_paise=200000) is False
    assert reliability.check_over_limit(balance_paise=150000, limit_paise=200000) is False


def test_set_customer_limit(db_factory: sessionmaker[Session]) -> None:
    """set_customer_limit updates the limit and commits."""
    shop, _ = _make_shop(db_factory)
    customer = _make_customer(shop, db_factory)
    
    with db_factory() as db:
        reliability.set_customer_limit(db, customer.id, 300000)
    
    with db_factory() as db:
        updated_customer = db.get(Customer, customer.id)
        assert updated_customer is not None
        assert updated_customer.credit_limit_paise == 300000


def test_set_limit_negative_rejected(db_factory: sessionmaker[Session]) -> None:
    """set_customer_limit rejects negative limits."""
    shop, _ = _make_shop(db_factory)
    customer = _make_customer(shop, db_factory)
    
    with db_factory() as db:
        with pytest.raises(ValueError, match="non-negative"):
            reliability.set_customer_limit(db, customer.id, -100000)
