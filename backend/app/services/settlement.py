"""Deterministic settlement for one customer's entries. Pure Python, integer paise only.

1. Cancel reversed pairs: every reversal and the entry it reverses drop out.
2. Walk what is left in ledger order (``entry_order_key``):
   * a payment pays off the oldest open udhaar first (FIFO); anything left over becomes
     customer credit (an advance), kept as FIFO chunks per payment;
   * an udhaar first consumes existing credit (oldest chunk first), then stays open for
     whatever is still unpaid.
3. ``balance_paise = outstanding_paise - credit_paise``. At most one of the two is non-zero,
   because credit only exists while nothing is open.

Every allocation is recorded as ``(payment, udhaar, amount)``, whether it happened when the
payment arrived or later when an udhaar consumed the payment's leftover credit.
"""

from __future__ import annotations

import uuid
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from app.models.entry import EntryKind, entry_order_key


class SettlementError(ValueError):
    """The entries are inconsistent (bad reversal link, non-positive amount)."""


class LedgerRow(Protocol):
    """What settlement reads from an entry. ``app.models.Entry`` satisfies it."""

    @property
    def id(self) -> uuid.UUID: ...
    @property
    def kind(self) -> EntryKind: ...
    @property
    def amount_paise(self) -> int: ...
    @property
    def reverses_entry_id(self) -> uuid.UUID | None: ...
    @property
    def created_at(self) -> datetime: ...
    @property
    def seq_in_turn(self) -> int: ...


@dataclass(frozen=True)
class Allocation:
    payment_id: uuid.UUID
    udhaar_id: uuid.UUID
    amount_paise: int


@dataclass(frozen=True)
class OpenUdhaar:
    entry_id: uuid.UUID
    amount_paise: int
    paid_paise: int
    remaining_paise: int


@dataclass(frozen=True)
class Settlement:
    # Positive: the customer owes the shop. Negative: the customer has an advance.
    balance_paise: int
    outstanding_paise: int
    credit_paise: int
    open_udhaar: tuple[OpenUdhaar, ...]  # oldest first
    settled_udhaar_ids: tuple[uuid.UUID, ...]  # fully paid, oldest first
    allocations: tuple[Allocation, ...]  # in the order they happened
    # Entries that no longer count: each reversal and the entry it reversed.
    cancelled_ids: frozenset[uuid.UUID] = field(default_factory=frozenset)

    def allocations_for(self, entry_id: uuid.UUID) -> tuple[Allocation, ...]:
        """Allocations in which ``entry_id`` is the payment or the udhaar."""
        return tuple(a for a in self.allocations if entry_id in (a.payment_id, a.udhaar_id))


def check_amount(amount: object) -> int:
    """An ``int`` amount in paise, > 0. Rejects floats, Decimals, bools and strings."""
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError(f"amount must be int paise, got {type(amount).__name__}")
    if amount <= 0:
        raise SettlementError("amount must be > 0 paise")
    return amount


def _cancel_reversed(rows: list[LedgerRow]) -> tuple[list[LedgerRow], frozenset[uuid.UUID]]:
    by_id = {row.id: row for row in rows}
    cancelled: set[uuid.UUID] = set()
    for row in rows:
        if row.kind is not EntryKind.REVERSAL:
            continue
        target_id = row.reverses_entry_id
        target = by_id.get(target_id) if target_id is not None else None
        if target is None:
            raise SettlementError("reversal of an entry that is not in this ledger")
        if target.kind is EntryKind.REVERSAL:
            raise SettlementError("a reversal cannot be reversed")
        if target.id in cancelled:
            raise SettlementError("entry reversed more than once")
        if target.amount_paise != row.amount_paise:
            raise SettlementError("reversal amount differs from the reversed entry")
        cancelled.update((row.id, target.id))
    live = [row for row in rows if row.id not in cancelled]
    return live, frozenset(cancelled)


@dataclass(slots=True)
class _Open:
    udhaar_id: uuid.UUID
    amount: int
    remaining: int


@dataclass(slots=True)
class _Credit:
    payment_id: uuid.UUID
    remaining: int


def settle(entries: Iterable[LedgerRow]) -> Settlement:
    """Settle one customer's entries (all of them, reversals included)."""
    rows = list(entries)
    for row in rows:
        check_amount(row.amount_paise)
    live, cancelled = _cancel_reversed(rows)
    live.sort(key=entry_order_key)

    open_queue: deque[_Open] = deque()
    credit: deque[_Credit] = deque()
    settled: list[uuid.UUID] = []
    allocations: list[Allocation] = []

    for row in live:
        if row.kind is EntryKind.UDHAAR:
            udhaar = _Open(row.id, row.amount_paise, row.amount_paise)
            while udhaar.remaining > 0 and credit:
                chunk = credit[0]
                used = min(chunk.remaining, udhaar.remaining)
                allocations.append(Allocation(chunk.payment_id, row.id, used))
                udhaar.remaining -= used
                chunk.remaining -= used
                if chunk.remaining == 0:
                    credit.popleft()
            if udhaar.remaining == 0:
                settled.append(row.id)
            else:
                open_queue.append(udhaar)
        elif row.kind is EntryKind.PAYMENT:
            left = row.amount_paise
            while left > 0 and open_queue:
                oldest = open_queue[0]
                paid = min(oldest.remaining, left)
                allocations.append(Allocation(row.id, oldest.udhaar_id, paid))
                left -= paid
                oldest.remaining -= paid
                if oldest.remaining == 0:
                    open_queue.popleft()
                    settled.append(oldest.udhaar_id)
            if left > 0:
                credit.append(_Credit(row.id, left))
        else:  # pragma: no cover - every reversal was cancelled above
            raise SettlementError(f"unexpected entry kind {row.kind!r}")

    open_udhaar = tuple(
        OpenUdhaar(
            entry_id=o.udhaar_id,
            amount_paise=o.amount,
            paid_paise=o.amount - o.remaining,
            remaining_paise=o.remaining,
        )
        for o in open_queue
    )
    outstanding = sum(o.remaining_paise for o in open_udhaar)
    credit_total = sum(c.remaining for c in credit)
    return Settlement(
        balance_paise=outstanding - credit_total,
        outstanding_paise=outstanding,
        credit_paise=credit_total,
        open_udhaar=open_udhaar,
        settled_udhaar_ids=tuple(settled),
        allocations=tuple(allocations),
        cancelled_ids=cancelled,
    )
