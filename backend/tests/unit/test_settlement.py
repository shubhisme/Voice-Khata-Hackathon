"""Settlement as a pure function: plain rows in, no database."""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.models import EntryKind
from app.services.settlement import Allocation, SettlementError, settle

T0 = datetime(2026, 11, 1, 4, 30, tzinfo=UTC)


@dataclass(frozen=True)
class Row:
    kind: EntryKind
    amount_paise: int
    created_at: datetime
    seq_in_turn: int = 0
    reverses_entry_id: uuid.UUID | None = None
    id: uuid.UUID = field(default_factory=uuid.uuid4)


class Ledger:
    """Builds rows one minute apart, in the order they are written."""

    def __init__(self) -> None:
        self.rows: list[Row] = []

    def _add(self, kind: EntryKind, amount: int, **kw: object) -> Row:
        row = Row(kind, amount, T0 + timedelta(minutes=len(self.rows)), **kw)  # type: ignore[arg-type]
        self.rows.append(row)
        return row

    def udhaar(self, amount: int, **kw: object) -> Row:
        return self._add(EntryKind.UDHAAR, amount, **kw)

    def payment(self, amount: int, **kw: object) -> Row:
        return self._add(EntryKind.PAYMENT, amount, **kw)

    def reverse(self, target: Row) -> Row:
        return self._add(EntryKind.REVERSAL, target.amount_paise, reverses_entry_id=target.id)


def test_empty_ledger() -> None:
    s = settle([])
    assert (s.balance_paise, s.outstanding_paise, s.credit_paise) == (0, 0, 0)
    assert s.open_udhaar == ()
    assert s.allocations == ()


def test_acceptance_300_payment_settles_oldest_first() -> None:
    """Acceptance 2: 200 (older) + 450, then 300 paid: the 200 is settled, 350 of 450 left."""
    led = Ledger()
    old = led.udhaar(20000)
    new = led.udhaar(45000)
    pay = led.payment(30000)
    s = settle(led.rows)
    assert s.settled_udhaar_ids == (old.id,)
    assert [(o.entry_id, o.paid_paise, o.remaining_paise) for o in s.open_udhaar] == [
        (new.id, 10000, 35000)
    ]
    assert s.balance_paise == s.outstanding_paise == 35000
    assert s.credit_paise == 0
    assert s.allocations == (
        Allocation(pay.id, old.id, 20000),
        Allocation(pay.id, new.id, 10000),
    )


def test_input_order_does_not_matter() -> None:
    led = Ledger()
    led.udhaar(20000)
    led.udhaar(45000)
    led.payment(30000)
    shuffled = list(reversed(led.rows))
    assert settle(shuffled) == settle(led.rows)


def test_overpayment_becomes_credit() -> None:
    led = Ledger()
    u = led.udhaar(10000)
    led.payment(15000)
    s = settle(led.rows)
    assert s.settled_udhaar_ids == (u.id,)
    assert s.credit_paise == 5000
    assert s.outstanding_paise == 0
    assert s.balance_paise == -5000


def test_credit_is_applied_fifo_to_later_udhaar() -> None:
    led = Ledger()
    p1 = led.payment(3000)  # advance, no udhaar yet
    p2 = led.payment(2000)
    u1 = led.udhaar(4000)
    u2 = led.udhaar(5000)
    s = settle(led.rows)
    assert s.allocations == (
        Allocation(p1.id, u1.id, 3000),
        Allocation(p2.id, u1.id, 1000),
        Allocation(p2.id, u2.id, 1000),
    )
    assert s.settled_udhaar_ids == (u1.id,)
    assert [(o.entry_id, o.paid_paise, o.remaining_paise) for o in s.open_udhaar] == [
        (u2.id, 1000, 4000)
    ]
    assert (s.balance_paise, s.credit_paise) == (4000, 0)


def test_payment_with_no_open_udhaar_is_all_credit() -> None:
    led = Ledger()
    p = led.payment(7000)
    s = settle(led.rows)
    assert s.allocations == ()
    assert (s.balance_paise, s.credit_paise, s.outstanding_paise) == (-7000, 7000, 0)
    assert s.allocations_for(p.id) == ()


def test_reversing_a_payment_reopens_the_udhaar() -> None:
    led = Ledger()
    u = led.udhaar(20000)
    p = led.payment(20000)
    assert settle(led.rows).balance_paise == 0
    rev = led.reverse(p)
    s = settle(led.rows)
    assert s.balance_paise == 20000
    assert [o.entry_id for o in s.open_udhaar] == [u.id]
    assert s.cancelled_ids == {p.id, rev.id}


def test_reversing_an_udhaar_removes_it() -> None:
    led = Ledger()
    u1 = led.udhaar(10000)
    u2 = led.udhaar(45000)
    led.reverse(u2)
    s = settle(led.rows)
    assert [o.entry_id for o in s.open_udhaar] == [u1.id]
    assert s.balance_paise == 10000


def test_correction_shape_nets_to_the_new_amount() -> None:
    led = Ledger()
    original = led.udhaar(45000)
    led.reverse(original)
    replacement = led.udhaar(54000)
    s = settle(led.rows)
    assert s.balance_paise == 54000
    assert [o.entry_id for o in s.open_udhaar] == [replacement.id]


def test_double_reverse_is_refused() -> None:
    led = Ledger()
    u = led.udhaar(10000)
    led.reverse(u)
    led.reverse(u)
    with pytest.raises(SettlementError, match="more than once"):
        settle(led.rows)


def test_reversing_a_reversal_is_refused() -> None:
    led = Ledger()
    u = led.udhaar(10000)
    rev = led.reverse(u)
    led.reverse(rev)
    with pytest.raises(SettlementError, match="cannot be reversed"):
        settle(led.rows)


def test_reversal_must_match_its_target() -> None:
    u = Row(EntryKind.UDHAAR, 10000, T0)
    dangling = Row(EntryKind.REVERSAL, 10000, T0, reverses_entry_id=uuid.uuid4())
    wrong_amount = Row(EntryKind.REVERSAL, 9999, T0, reverses_entry_id=u.id)
    with pytest.raises(SettlementError, match="not in this ledger"):
        settle([u, dangling])
    with pytest.raises(SettlementError, match="differs"):
        settle([u, wrong_amount])


def test_ties_in_one_turn_are_ordered_by_seq_in_turn() -> None:
    """Same timestamp: seq_in_turn decides which udhaar is oldest, whatever the ids."""
    second = Row(EntryKind.UDHAAR, 30000, T0, seq_in_turn=1, id=uuid.UUID(int=1))
    first = Row(EntryKind.UDHAAR, 10000, T0, seq_in_turn=0, id=uuid.UUID(int=2))
    pay = Row(EntryKind.PAYMENT, 10000, T0 + timedelta(seconds=1))
    s = settle([second, pay, first])
    assert s.settled_udhaar_ids == (first.id,)
    assert [o.entry_id for o in s.open_udhaar] == [second.id]


def test_full_ties_fall_back_to_id() -> None:
    low = Row(EntryKind.UDHAAR, 10000, T0, id=uuid.UUID(int=1))
    high = Row(EntryKind.UDHAAR, 30000, T0, id=uuid.UUID(int=2))
    pay = Row(EntryKind.PAYMENT, 10000, T0 + timedelta(seconds=1))
    assert settle([high, pay, low]).settled_udhaar_ids == (low.id,)


# -------------------------------------------------------------- integers only (acc. 6)


@pytest.mark.parametrize("bad", [100.0, 12.5, Decimal("100"), "100", True, None])
def test_non_int_amounts_are_rejected(bad: object) -> None:
    row = Row(EntryKind.UDHAAR, bad, T0)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="int paise"):
        settle([row])


@pytest.mark.parametrize("bad", [0, -1])
def test_non_positive_amounts_are_rejected(bad: int) -> None:
    with pytest.raises(SettlementError):
        settle([Row(EntryKind.PAYMENT, bad, T0)])


def _random_ledger(rng: random.Random) -> list[Row]:
    led = Ledger()
    for _ in range(rng.randint(0, 25)):
        choice = rng.random()
        live = [
            r
            for r in led.rows
            if r.kind is not EntryKind.REVERSAL
            and all(x.reverses_entry_id != r.id for x in led.rows)
        ]
        if choice < 0.5:
            led.udhaar(rng.randint(1, 5_000_000))
        elif choice < 0.85:
            led.payment(rng.randint(1, 5_000_000))
        elif live:
            led.reverse(rng.choice(live))
    return led.rows


@pytest.mark.parametrize("seed", range(300))
def test_property_invariants_with_integer_inputs(seed: int) -> None:
    """Property-style: random integer ledgers keep every invariant, and nothing is float."""
    rows = _random_ledger(random.Random(seed))  # noqa: S311 - test data, not crypto
    s = settle(rows)
    live = [r for r in rows if r.id not in s.cancelled_ids]
    signed = sum(r.amount_paise if r.kind is EntryKind.UDHAAR else -r.amount_paise for r in live)

    assert s.balance_paise == signed  # settlement agrees with a plain signed sum
    assert s.balance_paise == s.outstanding_paise - s.credit_paise
    assert s.outstanding_paise == 0 or s.credit_paise == 0
    for value in (s.balance_paise, s.outstanding_paise, s.credit_paise):
        assert type(value) is int
    for o in s.open_udhaar:
        assert type(o.remaining_paise) is int
        assert 0 < o.remaining_paise <= o.amount_paise
        assert o.paid_paise + o.remaining_paise == o.amount_paise
    for a in s.allocations:
        assert type(a.amount_paise) is int
        assert a.amount_paise > 0
    # Each payment allocates at most its amount; each udhaar receives at most its amount.
    by_id = {r.id: r for r in live}
    for row_id, row in by_id.items():
        if row.kind is EntryKind.PAYMENT:
            assert sum(a.amount_paise for a in s.allocations if a.payment_id == row_id) <= (
                row.amount_paise
            )
        else:
            got = sum(a.amount_paise for a in s.allocations if a.udhaar_id == row_id)
            assert got <= row.amount_paise
            assert (got == row.amount_paise) == (row_id in s.settled_udhaar_ids)
    # Oldest first: only the oldest open udhaar can be partly paid.
    for later in s.open_udhaar[1:]:
        assert later.paid_paise == 0
