"""Ledger domain service: record, reverse, undo, correct, and balances. No LLM, no HTTP.

Every function takes a DB session **scoped to one shop** (``app.api.deps.tenant_db`` or
``app.tenancy.shop_scoped_session``) and refuses anything else, so no call can see or touch
another shop. Functions ``flush`` but never commit: the caller owns the transaction. Two
concurrent reversals of the same entry make the second flush (or commit) raise
``IntegrityError`` on the unique ``reverses_entry_id``; the caller rolls back.

Balances come only from ``app.services.settlement.settle``. See ``docs/contracts/ledger.md``.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.models import (
    ENTRY_ORDER,
    ENTRY_ORDER_DESC,
    Customer,
    Entry,
    EntryKind,
    EntrySource,
    utcnow,
)
from app.services.settlement import Settlement, check_amount, settle
from app.tenancy import TenancyError, get_shop_scope, is_unscoped

# ₹10,00,000 per entry: a sanity bound against typos and misheard numbers, not a limit.
MAX_ENTRY_PAISE = 100_000_000
MAX_ITEMS = 50


# ------------------------------------------------------------------------- errors


class LedgerError(Exception):
    """Base class. Each subclass maps to one HTTP status in ``app.api.entries``."""


class NotFoundError(LedgerError):
    """No such customer or entry in this shop (another shop's id looks the same)."""


class InvalidEntryError(LedgerError, ValueError):
    """Bad amount, a promise on a payment, an unchanged correction, ..."""


class CannotReverseError(LedgerError):
    """The entry is a reversal, or has already been reversed."""


class NothingToUndoError(LedgerError):
    """The shop has no entry that is neither a reversal nor already reversed."""


# -------------------------------------------------------------------------- types


class LineItem(BaseModel):
    """One item of an udhaar (``2 kilo chawal``). Stored in ``entries.items`` as JSON;
    ``qty`` is stored as a decimal string. Item amounts are informational only: the
    entry's ``amount_paise`` is what counts, and nothing checks that items add up to it."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    qty: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)] | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    amount_paise: Annotated[int, Field(strict=True, ge=0, le=MAX_ENTRY_PAISE)] | None = None


class LedgerAction(StrEnum):
    RECORD = "record"
    REVERSE = "reverse"
    UNDO_LAST = "undo_last"
    CORRECT_LAST = "correct_last"


@dataclass(frozen=True)
class LedgerResult:
    """What a mutating call did. Feature 08 sends a correction message from this:
    ``reversed_entry`` is the entry the customer may already have been told about."""

    action: LedgerAction
    customer_id: uuid.UUID
    created: tuple[Entry, ...]  # every entry this call created, in ledger order
    reversed_entry: Entry | None  # the entry a reversal in ``created`` cancels
    settlement: Settlement  # the customer's ledger after the call


# ------------------------------------------------------------------------ helpers


def _require_scope(db: Session) -> uuid.UUID:
    scope = get_shop_scope(db)
    if scope is None or is_unscoped(db):
        raise TenancyError("ledger calls need a session scoped to one shop")
    return scope


def _validate_amount(amount_paise: int) -> int:
    try:
        amount = check_amount(amount_paise)
    except (TypeError, ValueError) as exc:
        raise InvalidEntryError(str(exc)) from exc
    if amount > MAX_ENTRY_PAISE:
        raise InvalidEntryError(f"amount above the per-entry bound of {MAX_ENTRY_PAISE} paise")
    return amount


def _validate_at(created_at: datetime | None) -> datetime:
    if created_at is None:
        return utcnow()
    if created_at.tzinfo is None:
        raise InvalidEntryError("created_at must be timezone-aware")
    return created_at


def _get_customer(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.id == customer_id))
    if customer is None:
        raise NotFoundError("customer not found")
    return customer


def get_entry(db: Session, entry_id: uuid.UUID) -> Entry:
    _require_scope(db)
    entry = db.scalar(select(Entry).where(Entry.id == entry_id))
    if entry is None:
        raise NotFoundError("entry not found")
    return entry


def customer_entries(db: Session, customer_id: uuid.UUID) -> list[Entry]:
    """All of one customer's entries, reversals included, oldest first."""
    _require_scope(db)
    _get_customer(db, customer_id)
    return list(
        db.scalars(select(Entry).where(Entry.customer_id == customer_id).order_by(*ENTRY_ORDER))
    )


def list_entries(
    db: Session, *, customer_id: uuid.UUID | None = None, limit: int = 100
) -> list[Entry]:
    """The audit list, newest first, reversals included."""
    _require_scope(db)
    query = select(Entry)
    if customer_id is not None:
        _get_customer(db, customer_id)
        query = query.where(Entry.customer_id == customer_id)
    return list(db.scalars(query.order_by(*ENTRY_ORDER_DESC).limit(limit)))


def reversed_by(db: Session, entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    """``{reversed entry id: reversal id}`` for those of ``entry_ids`` that are reversed."""
    _require_scope(db)
    ids = list(entry_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(Entry.reverses_entry_id, Entry.id).where(Entry.reverses_entry_id.in_(ids))
    )
    return {target: reversal for target, reversal in rows if target is not None}


def balance_for(db: Session, customer_id: uuid.UUID) -> Settlement:
    """The customer's settlement. The only way to get a balance."""
    return settle(customer_entries(db, customer_id))


def entries_by_customer(db: Session) -> dict[uuid.UUID, list[Entry]]:
    """Every entry of the scoped shop in one query, grouped by customer, each list in ledger
    order (reversals included). Customers with no entries are absent."""
    _require_scope(db)
    by_customer: dict[uuid.UUID, list[Entry]] = {}
    for entry in db.scalars(select(Entry).order_by(*ENTRY_ORDER)):
        by_customer.setdefault(entry.customer_id, []).append(entry)
    return by_customer


def balances_for_all(db: Session) -> dict[uuid.UUID, Settlement]:
    """Every customer's settlement in one query: ``{customer id: Settlement}``. Customers with
    no entries are absent (their ledger is ``settle([])``). Same ``settle()`` as ``balance_for``."""
    return {customer_id: settle(rows) for customer_id, rows in entries_by_customer(db).items()}


def effect_paise(kind: EntryKind, amount_paise: int, target_kind: EntryKind | None) -> int:
    """The signed effect of one entry on the balance: + udhaar, - payment, and a reversal the
    opposite of the entry it reverses (``target_kind``). The sign is never stored."""
    if kind is EntryKind.UDHAAR:
        return amount_paise
    if kind is EntryKind.PAYMENT:
        return -amount_paise
    return -amount_paise if target_kind is EntryKind.UDHAAR else amount_paise


def _result(
    db: Session,
    action: LedgerAction,
    customer_id: uuid.UUID,
    created: Sequence[Entry],
    reversed_entry: Entry | None = None,
) -> LedgerResult:
    db.flush()
    return LedgerResult(
        action=action,
        customer_id=customer_id,
        created=tuple(created),
        reversed_entry=reversed_entry,
        settlement=balance_for(db, customer_id),
    )


# ------------------------------------------------------------------------ record


def _record(
    db: Session,
    kind: EntryKind,
    customer_id: uuid.UUID,
    amount_paise: int,
    *,
    items: Sequence[LineItem] | None,
    promise_date: date | None,
    promise_phrase: str | None,
    raw_text: str | None,
    note: str | None,
    source: EntrySource,
    turn_id: uuid.UUID | None,
    seq_in_turn: int,
    created_at: datetime | None,
) -> LedgerResult:
    _require_scope(db)
    amount = _validate_amount(amount_paise)
    if kind is EntryKind.PAYMENT and (promise_date is not None or promise_phrase is not None):
        raise InvalidEntryError("a payment has no promise date")
    if items is not None and len(items) > MAX_ITEMS:
        raise InvalidEntryError(f"at most {MAX_ITEMS} items per entry")
    if isinstance(seq_in_turn, bool) or not isinstance(seq_in_turn, int) or seq_in_turn < 0:
        raise InvalidEntryError("seq_in_turn must be a non-negative int")
    at = _validate_at(created_at)
    customer = _get_customer(db, customer_id)
    entry = Entry(
        customer_id=customer.id,
        kind=kind,
        amount_paise=amount,
        items=[i.model_dump(mode="json", exclude_none=True) for i in items] if items else None,
        promise_date=promise_date,
        promise_phrase=promise_phrase,
        raw_text=raw_text,
        note=note,
        source=source,
        turn_id=turn_id,
        seq_in_turn=seq_in_turn,
        created_at=at,
    )
    db.add(entry)
    return _result(db, LedgerAction.RECORD, customer.id, [entry])


def record_udhaar(
    db: Session,
    customer_id: uuid.UUID,
    amount_paise: int,
    *,
    items: Sequence[LineItem] | None = None,
    promise_date: date | None = None,
    promise_phrase: str | None = None,
    raw_text: str | None = None,
    note: str | None = None,
    source: EntrySource = EntrySource.TEXT,
    turn_id: uuid.UUID | None = None,
    seq_in_turn: int = 0,
    created_at: datetime | None = None,
) -> LedgerResult:
    """Credit given to the customer: raises the balance. ``created_at`` defaults to now;
    pass it only from trusted code (seed history, or one timestamp for a whole turn)."""
    return _record(
        db,
        EntryKind.UDHAAR,
        customer_id,
        amount_paise,
        items=items,
        promise_date=promise_date,
        promise_phrase=promise_phrase,
        raw_text=raw_text,
        note=note,
        source=source,
        turn_id=turn_id,
        seq_in_turn=seq_in_turn,
        created_at=created_at,
    )


def record_payment(
    db: Session,
    customer_id: uuid.UUID,
    amount_paise: int,
    *,
    items: Sequence[LineItem] | None = None,
    raw_text: str | None = None,
    note: str | None = None,
    source: EntrySource = EntrySource.TEXT,
    turn_id: uuid.UUID | None = None,
    seq_in_turn: int = 0,
    created_at: datetime | None = None,
) -> LedgerResult:
    """Money received from the customer: lowers the balance, oldest udhaar first."""
    return _record(
        db,
        EntryKind.PAYMENT,
        customer_id,
        amount_paise,
        items=items,
        promise_date=None,
        promise_phrase=None,
        raw_text=raw_text,
        note=note,
        source=source,
        turn_id=turn_id,
        seq_in_turn=seq_in_turn,
        created_at=created_at,
    )


# ------------------------------------------------------------ reverse / undo / correct


def _reversal_of(
    target: Entry,
    *,
    raw_text: str | None,
    note: str | None,
    source: EntrySource,
    turn_id: uuid.UUID | None,
    created_at: datetime,
) -> Entry:
    return Entry(
        customer_id=target.customer_id,
        kind=EntryKind.REVERSAL,
        amount_paise=target.amount_paise,
        reverses_entry_id=target.id,
        raw_text=raw_text,
        note=note,
        source=source,
        turn_id=turn_id,
        seq_in_turn=0,
        created_at=created_at,
    )


def _check_reversible(db: Session, target: Entry) -> None:
    if target.kind is EntryKind.REVERSAL:
        raise CannotReverseError("a reversal cannot be reversed")
    already = db.scalar(select(Entry.id).where(Entry.reverses_entry_id == target.id))
    if already is not None:
        raise CannotReverseError("entry is already reversed")


def _reversal_time(created_at: datetime | None, target: Entry) -> datetime:
    """When a reversal happens: now, or a trusted timestamp that is not before its target."""
    at = _validate_at(created_at)
    if created_at is not None and at < target.created_at:
        raise InvalidEntryError("a reversal cannot be dated before the entry it reverses")
    return at


def _last_original(db: Session) -> Entry | None:
    """The shop's latest entry that is not a reversal and not already reversed."""
    reversal = aliased(Entry)
    is_reversed = select(reversal.id).where(reversal.reverses_entry_id == Entry.id).exists()
    return db.scalar(
        select(Entry)
        .where(Entry.kind != EntryKind.REVERSAL, ~is_reversed)
        .order_by(*ENTRY_ORDER_DESC)
        .limit(1)
    )


def last_entry_in_effect(db: Session) -> Entry | None:
    """The entry ``undo_last`` / ``correct_last`` would act on now, if any (read-only)."""
    _require_scope(db)
    return _last_original(db)


def reverse_entry(
    db: Session,
    entry_id: uuid.UUID,
    *,
    raw_text: str | None = None,
    note: str | None = None,
    source: EntrySource = EntrySource.API,
    turn_id: uuid.UUID | None = None,
    created_at: datetime | None = None,
) -> LedgerResult:
    """Cancel one entry with a reversal (the Undo button on a reply card). ``created_at``
    defaults to now; pass it only from trusted code (seed history), never before the entry."""
    target = get_entry(db, entry_id)
    _check_reversible(db, target)
    reversal = _reversal_of(
        target,
        raw_text=raw_text,
        note=note,
        source=source,
        turn_id=turn_id,
        created_at=_reversal_time(created_at, target),
    )
    db.add(reversal)
    return _result(db, LedgerAction.REVERSE, target.customer_id, [reversal], target)


def undo_last(
    db: Session,
    *,
    raw_text: str | None = None,
    source: EntrySource = EntrySource.TEXT,
    turn_id: uuid.UUID | None = None,
) -> LedgerResult:
    """Undo ("Pichla entry hatao"): reverse the shop's latest entry still in effect."""
    _require_scope(db)
    target = _last_original(db)
    if target is None:
        raise NothingToUndoError("nothing to undo")
    reversal = _reversal_of(
        target, raw_text=raw_text, note=None, source=source, turn_id=turn_id, created_at=utcnow()
    )
    db.add(reversal)
    return _result(db, LedgerAction.UNDO_LAST, target.customer_id, [reversal], target)


def correct_last(
    db: Session,
    new_amount_paise: int,
    *,
    raw_text: str | None = None,
    source: EntrySource = EntrySource.TEXT,
    turn_id: uuid.UUID | None = None,
    created_at: datetime | None = None,
) -> LedgerResult:
    """Correct ("Nahi nahi, 540 tha"): reverse the latest entry in effect and add a replacement of
    the same kind and customer with the new amount. The replacement copies items, promise
    and turn from the original, points at it with ``replaces_entry_id``, and keeps the
    correction's ``raw_text``. Both new rows share one timestamp; the reversal sorts first.
    ``created_at`` defaults to now; pass it only from trusted code (seed history)."""
    _require_scope(db)
    amount = _validate_amount(new_amount_paise)
    target = _last_original(db)
    if target is None:
        raise NothingToUndoError("nothing to correct")
    if amount == target.amount_paise:
        raise InvalidEntryError("the corrected amount is the same as the entry's amount")
    now = _reversal_time(created_at, target)
    reversal = _reversal_of(
        target, raw_text=raw_text, note=None, source=source, turn_id=turn_id, created_at=now
    )
    replacement = Entry(
        customer_id=target.customer_id,
        kind=target.kind,
        amount_paise=amount,
        replaces_entry_id=target.id,
        items=list(target.items) if target.items is not None else None,
        promise_date=target.promise_date,
        promise_phrase=target.promise_phrase,
        raw_text=raw_text,
        source=source,
        turn_id=target.turn_id,
        seq_in_turn=1,
        created_at=now,
    )
    db.add_all([reversal, replacement])
    return _result(
        db, LedgerAction.CORRECT_LAST, target.customer_id, [reversal, replacement], target
    )
