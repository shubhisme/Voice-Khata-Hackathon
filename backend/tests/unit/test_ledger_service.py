"""The ledger service on a real (SQLite) schema, through shop-scoped sessions."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    ENTRY_ORDER,
    Customer,
    Entry,
    EntryKind,
    EntrySource,
    Language,
    Shop,
    entry_order_key,
)
from app.services import ledger
from app.services.ledger import (
    MAX_ENTRY_PAISE,
    CannotReverseError,
    InvalidEntryError,
    LedgerAction,
    LineItem,
    NotFoundError,
    NothingToUndoError,
)
from app.tenancy import TenancyError, shop_scoped_session, unscoped_session

T0 = datetime(2026, 11, 20, 5, 0, tzinfo=UTC)


@dataclass
class World:
    factory: sessionmaker[Session]
    a: uuid.UUID
    b: uuid.UUID
    a_sharma: uuid.UUID
    a_verma: uuid.UUID
    b_gupta: uuid.UUID

    @contextmanager
    def shop(self, shop_id: uuid.UUID) -> Iterator[Session]:
        with shop_scoped_session(shop_id, self.factory) as db:
            yield db

    def all_entries(self) -> list[Entry]:
        with unscoped_session(self.factory) as db:
            return list(db.scalars(select(Entry).order_by(*ENTRY_ORDER)))


def _shop(email: str) -> Shop:
    return Shop(
        email=email,
        password_hash="x",
        name=email,
        owner_name="o",
        preferred_language=Language.HINDI,
    )


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    with unscoped_session(db_factory) as db:
        a, b = _shop("a@example.com"), _shop("b@example.com")
        db.add_all([a, b])
        db.flush()
        sharma = Customer(shop_id=a.id, name="Sharma ji")
        verma = Customer(shop_id=a.id, name="Verma ji")
        gupta = Customer(shop_id=b.id, name="Gupta ji")
        db.add_all([sharma, verma, gupta])
        db.commit()
        return World(db_factory, a.id, b.id, sharma.id, verma.id, gupta.id)


# ------------------------------------------------------------------- acceptance 1


@pytest.mark.parametrize(
    "raw_text",
    [
        "शर्मा जी के 450 उधार, कल देंगे",
        "શર્મા જીના 450 ઉધાર, કાલે આપશે",
        "Sharma ji ke 450 udhaar, kal denge",
    ],
)
def test_udhaar_stores_every_audit_field(world: World, raw_text: str) -> None:
    turn = uuid.uuid4()
    items = [
        LineItem(name="चावल", qty=Decimal("2"), unit="kilo", amount_paise=30000),
        LineItem(name="tel", qty=Decimal("1.5")),
    ]
    with world.shop(world.a) as db:
        result = ledger.record_udhaar(
            db,
            world.a_sharma,
            45000,
            items=items,
            promise_date=date(2026, 11, 29),
            promise_phrase="kal",
            raw_text=raw_text,
            note="first",
            source=EntrySource.VOICE,
            turn_id=turn,
            seq_in_turn=2,
        )
        db.commit()
    assert result.action is LedgerAction.RECORD
    (stored,) = world.all_entries()  # a fresh session: what is really in the DB
    assert stored.id == result.created[0].id
    assert stored.shop_id == world.a
    assert stored.customer_id == world.a_sharma
    assert stored.kind is EntryKind.UDHAAR
    assert stored.amount_paise == 45000
    assert type(stored.amount_paise) is int
    assert stored.raw_text == raw_text  # byte-for-byte, no Unicode normalisation
    assert stored.items == [
        {"name": "चावल", "qty": "2", "unit": "kilo", "amount_paise": 30000},
        {"name": "tel", "qty": "1.5"},
    ]
    assert stored.promise_date == date(2026, 11, 29)
    assert stored.promise_phrase == "kal"
    assert stored.note == "first"
    assert stored.source is EntrySource.VOICE
    assert (stored.turn_id, stored.seq_in_turn) == (turn, 2)
    assert stored.created_at.tzinfo is not None
    assert abs(datetime.now(UTC) - stored.created_at) < timedelta(minutes=1)
    assert stored.reverses_entry_id is None
    assert stored.replaces_entry_id is None


# ------------------------------------------------------------------- acceptance 2


def test_payment_settles_oldest_udhaar_first(world: World) -> None:
    with world.shop(world.a) as db:
        old = ledger.record_udhaar(db, world.a_sharma, 20000, created_at=T0).created[0]
        new = ledger.record_udhaar(
            db, world.a_sharma, 45000, created_at=T0 + timedelta(hours=1)
        ).created[0]
        result = ledger.record_payment(db, world.a_sharma, 30000, raw_text="300 wapas diye")
        db.commit()
        payment = result.created[0]
        s = result.settlement
        assert s.settled_udhaar_ids == (old.id,)
        assert [(o.entry_id, o.paid_paise, o.remaining_paise) for o in s.open_udhaar] == [
            (new.id, 10000, 35000)
        ]
        assert s.balance_paise == 35000
        assert [(a.udhaar_id, a.amount_paise) for a in s.allocations_for(payment.id)] == [
            (old.id, 20000),
            (new.id, 10000),
        ]
        assert ledger.balance_for(db, world.a_sharma) == s


# ------------------------------------------------------------------- acceptance 3


def test_correct_last_nets_to_the_new_amount_with_an_audit_trail(world: World) -> None:
    turn = uuid.uuid4()
    with world.shop(world.a) as db:
        original = ledger.record_udhaar(
            db,
            world.a_sharma,
            45000,
            items=[LineItem(name="doodh")],
            promise_date=date(2026, 12, 1),
            promise_phrase="1 tarikh ko",
            raw_text="Sharma ji ke 450",
            turn_id=turn,
        ).created[0]
        result = ledger.correct_last(db, 54000, raw_text="Nahi nahi, 540 tha")
        db.commit()

    assert result.action is LedgerAction.CORRECT_LAST
    assert result.reversed_entry is not None
    assert result.reversed_entry.id == original.id
    reversal, replacement = result.created
    assert result.settlement.balance_paise == 54000

    rows = {e.id: e for e in world.all_entries()}
    assert set(rows) == {original.id, reversal.id, replacement.id}  # nothing removed
    assert rows[original.id].amount_paise == 45000  # original untouched
    assert rows[original.id].raw_text == "Sharma ji ke 450"
    r = rows[reversal.id]
    assert (r.kind, r.amount_paise, r.reverses_entry_id) == (
        EntryKind.REVERSAL,
        45000,
        original.id,
    )
    n = rows[replacement.id]
    assert (n.kind, n.amount_paise, n.customer_id) == (EntryKind.UDHAAR, 54000, world.a_sharma)
    assert n.replaces_entry_id == original.id
    assert n.raw_text == "Nahi nahi, 540 tha"
    assert n.items == [{"name": "doodh"}]
    assert (n.promise_date, n.promise_phrase, n.turn_id) == (
        date(2026, 12, 1),
        "1 tarikh ko",
        turn,
    )
    # The reversal sorts before its replacement (same timestamp, seq 0 then 1).
    assert entry_order_key(r) < entry_order_key(n)


def test_correct_last_twice_chains_replacements(world: World) -> None:
    with world.shop(world.a) as db:
        first = ledger.record_payment(db, world.a_sharma, 10000).created[0]
        second = ledger.correct_last(db, 12000).created[1]
        third = ledger.correct_last(db, 15000)
        db.commit()
    assert third.reversed_entry is not None
    assert third.reversed_entry.id == second.id
    assert second.replaces_entry_id == first.id
    assert third.created[1].replaces_entry_id == second.id
    assert third.created[1].kind is EntryKind.PAYMENT
    assert third.settlement.balance_paise == -15000


def test_correct_last_refuses_same_amount_and_bad_amounts(world: World) -> None:
    with world.shop(world.a) as db:
        ledger.record_udhaar(db, world.a_sharma, 45000)
        with pytest.raises(InvalidEntryError, match="same"):
            ledger.correct_last(db, 45000)
        for bad in (0, -5, 540.0, MAX_ENTRY_PAISE + 1):
            with pytest.raises(InvalidEntryError):
                ledger.correct_last(db, bad)  # type: ignore[arg-type]


def test_correct_last_with_nothing_to_correct(world: World) -> None:
    with world.shop(world.a) as db, pytest.raises(NothingToUndoError):
        ledger.correct_last(db, 100)


# ------------------------------------------------------------------- acceptance 4


def test_undo_last_reverses_only_the_callers_last_entry(world: World) -> None:
    with world.shop(world.a) as db:
        ledger.record_udhaar(db, world.a_sharma, 10000)
        a_last = ledger.record_udhaar(db, world.a_verma, 20000).created[0]
        db.commit()
    with world.shop(world.b) as db:  # shop B writes more recently
        b_last = ledger.record_udhaar(db, world.b_gupta, 99900).created[0]
        db.commit()
    with world.shop(world.a) as db:
        result = ledger.undo_last(db, raw_text="Pichla entry hatao")
        db.commit()
    assert result.action is LedgerAction.UNDO_LAST
    assert result.reversed_entry is not None
    assert result.reversed_entry.id == a_last.id
    assert result.customer_id == world.a_verma
    (reversal,) = result.created
    assert reversal.reverses_entry_id == a_last.id
    assert reversal.raw_text == "Pichla entry hatao"
    assert reversal.shop_id == world.a
    assert result.settlement.balance_paise == 0
    with world.shop(world.b) as db:
        assert ledger.balance_for(db, world.b_gupta).balance_paise == 99900
        assert ledger.reversed_by(db, [b_last.id]) == {}


def test_undo_walks_back_and_stops(world: World) -> None:
    with world.shop(world.a) as db:
        first = ledger.record_udhaar(db, world.a_sharma, 100).created[0]
        second = ledger.record_payment(db, world.a_sharma, 50).created[0]
        undone = [ledger.undo_last(db).reversed_entry, ledger.undo_last(db).reversed_entry]
        assert [e.id for e in undone if e] == [second.id, first.id]
        with pytest.raises(NothingToUndoError):
            ledger.undo_last(db)
        assert ledger.balance_for(db, world.a_sharma).balance_paise == 0


def test_undo_after_correct_reverses_the_replacement(world: World) -> None:
    with world.shop(world.a) as db:
        ledger.record_udhaar(db, world.a_sharma, 45000)
        replacement = ledger.correct_last(db, 54000).created[1]
        result = ledger.undo_last(db)
        assert result.reversed_entry is not None
        assert result.reversed_entry.id == replacement.id
        assert result.settlement.balance_paise == 0


# ------------------------------------------------------------------------ reverse


def test_reverse_entry_and_refusals(world: World) -> None:
    with world.shop(world.a) as db:
        u = ledger.record_udhaar(db, world.a_sharma, 20000).created[0]
        p = ledger.record_payment(db, world.a_sharma, 20000).created[0]
        result = ledger.reverse_entry(db, p.id)
        assert result.action is LedgerAction.REVERSE
        assert result.reversed_entry is not None
        assert result.reversed_entry.id == p.id
        assert result.settlement.balance_paise == 20000  # the udhaar is open again
        assert [o.entry_id for o in result.settlement.open_udhaar] == [u.id]
        with pytest.raises(CannotReverseError, match="already"):
            ledger.reverse_entry(db, p.id)
        with pytest.raises(CannotReverseError, match="reversal"):
            ledger.reverse_entry(db, result.created[0].id)
        with pytest.raises(NotFoundError):
            ledger.reverse_entry(db, uuid.uuid4())


def test_db_refuses_a_second_reversal_of_one_entry(world: World) -> None:
    """The unique reverses_entry_id backs the service check (e.g. two concurrent undos)."""
    with world.shop(world.a) as db:
        u = ledger.record_udhaar(db, world.a_sharma, 100).created[0]
        ledger.reverse_entry(db, u.id)
        db.commit()
        db.add(
            Entry(
                customer_id=u.customer_id,
                kind=EntryKind.REVERSAL,
                amount_paise=100,
                reverses_entry_id=u.id,
                source=EntrySource.API,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


# ---------------------------------------------------------------------- isolation


def test_shop_a_cannot_touch_shop_bs_entries(world: World) -> None:
    with world.shop(world.b) as db:
        theirs = ledger.record_udhaar(db, world.b_gupta, 45000).created[0]
        db.commit()
    before = [(e.id, e.amount_paise) for e in world.all_entries()]
    with world.shop(world.a) as db:
        with pytest.raises(NotFoundError):
            ledger.reverse_entry(db, theirs.id)
        with pytest.raises(NotFoundError):
            ledger.get_entry(db, theirs.id)
        with pytest.raises(NothingToUndoError):
            ledger.undo_last(db)
        with pytest.raises(NothingToUndoError):
            ledger.correct_last(db, 100)
        with pytest.raises(NotFoundError):
            ledger.record_udhaar(db, world.b_gupta, 100)  # B's customer
        with pytest.raises(NotFoundError):
            ledger.balance_for(db, world.b_gupta)
        with pytest.raises(NotFoundError):
            ledger.list_entries(db, customer_id=world.b_gupta)
        assert ledger.list_entries(db) == []
        db.commit()
    assert [(e.id, e.amount_paise) for e in world.all_entries()] == before


def test_correct_last_never_reaches_into_another_shop(world: World) -> None:
    with world.shop(world.a) as db:
        mine = ledger.record_udhaar(db, world.a_sharma, 100, created_at=T0).created[0]
        db.commit()
    with world.shop(world.b) as db:
        ledger.record_udhaar(db, world.b_gupta, 200)
        db.commit()
    with world.shop(world.a) as db:
        result = ledger.correct_last(db, 300)
        db.commit()
    assert result.reversed_entry is not None
    assert result.reversed_entry.id == mine.id
    assert {e.shop_id for e in result.created} == {world.a}


def test_service_refuses_unscoped_and_unset_sessions(world: World) -> None:
    with unscoped_session(world.factory) as db, pytest.raises(TenancyError):
        ledger.undo_last(db)
    with world.factory() as db, pytest.raises(TenancyError):
        ledger.record_udhaar(db, world.a_sharma, 100)


# -------------------------------------------------------------------- validation


@pytest.mark.parametrize("bad", [0, -100, 12.5, 100.0, Decimal(100), "100", True])
def test_record_rejects_non_int_or_non_positive_amounts(world: World, bad: object) -> None:
    with world.shop(world.a) as db, pytest.raises(InvalidEntryError):
        ledger.record_udhaar(db, world.a_sharma, bad)  # type: ignore[arg-type]
    assert world.all_entries() == []


def test_record_rejects_amount_above_the_sanity_bound(world: World) -> None:
    with world.shop(world.a) as db:
        ledger.record_udhaar(db, world.a_sharma, MAX_ENTRY_PAISE)  # exactly ₹10,00,000 is ok
        with pytest.raises(InvalidEntryError, match="bound"):
            ledger.record_udhaar(db, world.a_sharma, MAX_ENTRY_PAISE + 1)


def test_record_rejects_naive_timestamps_and_bad_seq(world: World) -> None:
    with world.shop(world.a) as db:
        with pytest.raises(InvalidEntryError, match="timezone"):
            ledger.record_udhaar(db, world.a_sharma, 100, created_at=datetime(2026, 1, 1))
        with pytest.raises(InvalidEntryError, match="seq_in_turn"):
            ledger.record_udhaar(db, world.a_sharma, 100, seq_in_turn=-1)


def test_unknown_customer_is_not_found(world: World) -> None:
    with world.shop(world.a) as db, pytest.raises(NotFoundError, match="customer"):
        ledger.record_payment(db, uuid.uuid4(), 100)


# ---------------------------------------------------------------------- ordering


def test_ties_inside_one_turn_are_resolved_by_seq_in_turn(world: World) -> None:
    turn = uuid.uuid4()
    with world.shop(world.a) as db:
        # Written out of order, one shared timestamp: seq_in_turn decides the order.
        later = ledger.record_udhaar(
            db, world.a_sharma, 30000, turn_id=turn, seq_in_turn=1, created_at=T0
        ).created[0]
        earlier = ledger.record_udhaar(
            db, world.a_sharma, 10000, turn_id=turn, seq_in_turn=0, created_at=T0
        ).created[0]
        result = ledger.record_payment(db, world.a_sharma, 10000)
        assert result.settlement.settled_udhaar_ids == (earlier.id,)
        # The last entry for undo is the payment; after that, seq 1 beats seq 0.
        ledger.undo_last(db)
        undone = ledger.undo_last(db).reversed_entry
        assert undone is not None
        assert undone.id == later.id


def test_sql_order_equals_the_python_order_key(world: World) -> None:
    """ENTRY_ORDER (SQL) and entry_order_key (Python) come from one definition; pin it."""
    with world.shop(world.a) as db:
        for i in range(30):
            ledger.record_udhaar(
                db,
                world.a_sharma,
                100 + i,
                created_at=T0 + timedelta(seconds=i % 3),  # many full timestamp ties
                seq_in_turn=i % 2,
            )
        db.commit()
    entries = world.all_entries()  # ORDER BY ENTRY_ORDER
    assert [e.id for e in entries] == [e.id for e in sorted(entries, key=entry_order_key)]


# ------------------------------------------------- trusted created_at (seed history, feature 11)


def test_reverse_entry_and_correct_last_accept_a_trusted_timestamp(world: World) -> None:
    """Seed history dates a reversal and a correction at a point in the past."""
    with world.shop(world.a) as db:
        first = ledger.record_udhaar(db, world.a_sharma, 45000, created_at=T0)
        undone = ledger.reverse_entry(db, first.created[0].id, created_at=T0 + timedelta(minutes=1))
        second = ledger.record_udhaar(
            db, world.a_verma, 30000, created_at=T0 + timedelta(minutes=5)
        )
        corrected = ledger.correct_last(
            db, 35000, created_at=T0 + timedelta(minutes=6), source=EntrySource.SEED
        )
        db.commit()
    assert undone.created[0].created_at == T0 + timedelta(minutes=1)
    reversal, replacement = corrected.created
    assert reversal.created_at == replacement.created_at == T0 + timedelta(minutes=6)
    assert reversal.reverses_entry_id == second.created[0].id
    assert replacement.replaces_entry_id == second.created[0].id
    assert corrected.settlement.balance_paise == 35000


def test_a_reversal_cannot_be_dated_before_its_entry_or_naive(world: World) -> None:
    with world.shop(world.a) as db:
        entry = ledger.record_udhaar(db, world.a_sharma, 45000, created_at=T0).created[0]
        with pytest.raises(InvalidEntryError):
            ledger.reverse_entry(db, entry.id, created_at=T0 - timedelta(minutes=1))
        with pytest.raises(InvalidEntryError):
            ledger.correct_last(db, 50000, created_at=T0 - timedelta(minutes=1))
        with pytest.raises(InvalidEntryError):
            ledger.reverse_entry(db, entry.id, created_at=T0.replace(tzinfo=None))
        db.rollback()
    assert world.all_entries() == []  # nothing was written


def test_balances_for_all_matches_balance_for_and_stays_in_one_shop(world: World) -> None:
    with world.shop(world.a) as db:
        ledger.record_udhaar(db, world.a_sharma, 45000, created_at=T0)
        ledger.record_payment(db, world.a_sharma, 10000, created_at=T0 + timedelta(hours=1))
        ledger.record_udhaar(db, world.a_verma, 8000, created_at=T0 + timedelta(hours=2))
        db.commit()
    with world.shop(world.b) as db:
        ledger.record_udhaar(db, world.b_gupta, 99900, created_at=T0)
        db.commit()
    with world.shop(world.a) as db:
        everyone = ledger.balances_for_all(db)
        assert set(everyone) == {world.a_sharma, world.a_verma}  # not shop B's customer
        for customer_id, settlement in everyone.items():
            assert settlement == ledger.balance_for(db, customer_id)
        assert everyone[world.a_sharma].balance_paise == 35000
    with unscoped_session(world.factory) as db, pytest.raises(TenancyError):
        ledger.balances_for_all(db)
