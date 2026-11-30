"""Read-only reports for queries and the daily summary (feature 07). No writes, no LLM.

Every function takes a session **scoped to one shop** (the ledger service refuses anything
else), so a report can only ever see that shop's customers and entries. Nothing here adds,
flushes or commits a row.

Every balance, outstanding amount, credit, open udhaar and "does this entry still count"
comes from ``app.services.settlement.settle`` (through ``app.services.ledger``). This module
only picks, sorts and adds up what ``settle()`` returned, in integer paise. The LLM never sees
or computes any of these numbers: replies are filled in by code (``app.nodes.compose_reply``).

Definitions (also in ``FEATURES/07-queries-and-summary.md``, Deviations):

* **Today** is the Asia/Kolkata calendar date the caller passes (``dates.today_ist`` of the
  turn's clock). An entry belongs to the IST day of its ``created_at``.
* **Counts / reversed:** an udhaar or payment counts unless ``settle()`` cancelled it (a
  reversal points at it), whenever that reversal happened. A correction's replacement is an
  ordinary udhaar or payment on the day it was written.
* **Overdue:** an open udhaar (``settle().open_udhaar``, not fully paid) whose
  ``promise_date`` is before today. Days late count from the earliest such promise date; the
  amount overdue is what is still unpaid on those udhaar only.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ENTRY_ORDER_DESC,
    ConfirmationState,
    Customer,
    Entry,
    EntryConfirmation,
    EntryKind,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
)
from app.services import confirmations, ledger
from app.services.dates import IST
from app.services.settlement import Settlement, settle

if TYPE_CHECKING:  # reliability imports this module, so it is only imported inside functions
    from app.services.reliability import ReliabilityScore

LAST_ENTRIES: Final = 5
LIST_SIZE: Final = 5
TOP_PENDING: Final = 3
RECENT_DAYS: Final = 7


# ------------------------------------------------------------------------- results


@dataclass(frozen=True)
class EntryLine:
    """One row of a customer's recent entries (newest first, reversals included)."""

    entry_id: uuid.UUID
    kind: EntryKind
    amount_paise: int
    effect_paise: int  # signed: + udhaar, - payment, a reversal the opposite of its target
    day: date  # IST calendar day it was written
    reversed: bool  # a later reversal cancelled it
    promise_date: date | None
    items: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class CustomerBalance:
    customer_id: uuid.UUID
    name: str
    area: str | None
    balance_paise: int  # positive: owes; negative: advance (settle())
    outstanding_paise: int
    credit_paise: int
    next_promise_date: date | None  # earliest promise date among open udhaar
    overdue: bool  # an open udhaar's promise date is before today
    overdue_paise: int  # unpaid on those overdue udhaar
    days_late: int  # from the earliest passed promise date; 0 when not overdue
    last_entries: tuple[EntryLine, ...]


@dataclass(frozen=True)
class OwedRow:
    customer_id: uuid.UUID
    name: str
    area: str | None
    amount_paise: int  # outstanding_paise from settle()


@dataclass(frozen=True)
class OverdueRow:
    customer_id: uuid.UUID
    name: str
    area: str | None
    amount_paise: int  # unpaid on the overdue udhaar
    days_late: int  # from the earliest passed promise date
    promise_date: date


@dataclass(frozen=True)
class PaidRow:
    entry_id: uuid.UUID
    customer_id: uuid.UUID
    name: str
    area: str | None
    amount_paise: int
    day: date  # IST calendar day of the payment


@dataclass(frozen=True)
class DailySummary:
    day: date
    given_today_paise: int
    returned_today_paise: int
    net_change_paise: int  # given - returned
    total_outstanding_paise: int  # sum over customers of outstanding_paise
    total_credit_paise: int  # sum over customers of credit_paise
    top_pending: tuple[OwedRow, ...]


@dataclass(frozen=True)
class _Ledger:
    customer: Customer
    rows: list[Entry]
    settlement: Settlement


# ------------------------------------------------------------------------- helpers


def ist_day(moment: datetime) -> date:
    """The Asia/Kolkata calendar day of a stored instant (a naive value is read as UTC)."""
    aware = moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    return aware.astimezone(IST).date()


def _ledgers(db: Session) -> list[_Ledger]:
    """Every customer of the shop that has entries, with their settlement. Two queries."""
    by_customer = ledger.entries_by_customer(db)  # refuses an unscoped session
    customers = {c.id: c for c in db.scalars(select(Customer))}
    out: list[_Ledger] = []
    for customer_id, rows in by_customer.items():
        customer = customers.get(customer_id)
        if customer is not None:
            out.append(_Ledger(customer, rows, settle(rows)))
    return out


def _promises(rows: Sequence[Entry]) -> dict[uuid.UUID, date | None]:
    return {r.id: r.promise_date for r in rows}


def _overdue_parts(
    settlement: Settlement, promises: dict[uuid.UUID, date | None], today: date
) -> list[tuple[date, int]]:
    """(promise date, unpaid paise) of each open udhaar whose promise date has passed."""
    parts: list[tuple[date, int]] = []
    for udhaar in settlement.open_udhaar:
        promised = promises.get(udhaar.entry_id)
        if promised is not None and promised < today:
            parts.append((promised, udhaar.remaining_paise))
    return parts


def _name_key(name: str) -> str:
    return name.casefold()


def _owed(ledgers: Sequence[_Ledger], n: int) -> list[OwedRow]:
    rows = [
        OwedRow(
            customer_id=item.customer.id,
            name=item.customer.name,
            area=item.customer.area,
            amount_paise=item.settlement.outstanding_paise,
        )
        for item in ledgers
        if item.settlement.balance_paise > 0
    ]
    rows.sort(key=lambda r: (-r.amount_paise, _name_key(r.name), str(r.customer_id)))
    return rows[:n]


def _lines(rows: Sequence[Entry], shown: Sequence[Entry]) -> tuple[EntryLine, ...]:
    kinds = {r.id: r.kind for r in rows}
    reversed_ids = {r.reverses_entry_id for r in rows if r.kind is EntryKind.REVERSAL}
    return tuple(
        EntryLine(
            entry_id=e.id,
            kind=e.kind,
            amount_paise=e.amount_paise,
            effect_paise=ledger.effect_paise(
                e.kind,
                e.amount_paise,
                kinds.get(e.reverses_entry_id) if e.reverses_entry_id else None,
            ),
            day=ist_day(e.created_at),
            reversed=e.id in reversed_ids,
            promise_date=e.promise_date,
            items=tuple(e.items or ()),
        )
        for e in shown
    )


# ------------------------------------------------------------------------- reports


def customer_balance(db: Session, customer_id: uuid.UUID, *, today: date) -> CustomerBalance:
    """One customer's balance, credit, last entries, next promise date and overdue flag.
    Raises ``ledger.NotFoundError`` for a customer that is not in this shop."""
    rows = ledger.customer_entries(db, customer_id)  # checks the customer is in this shop
    customer = db.scalars(select(Customer).where(Customer.id == customer_id)).one()
    settlement = settle(rows)
    promises = _promises(rows)
    open_dates = [
        promised
        for udhaar in settlement.open_udhaar
        if (promised := promises.get(udhaar.entry_id)) is not None
    ]
    parts = _overdue_parts(settlement, promises, today)
    shown = ledger.list_entries(db, customer_id=customer_id, limit=LAST_ENTRIES)
    return CustomerBalance(
        customer_id=customer.id,
        name=customer.name,
        area=customer.area,
        balance_paise=settlement.balance_paise,
        outstanding_paise=settlement.outstanding_paise,
        credit_paise=settlement.credit_paise,
        next_promise_date=min(open_dates, default=None),
        overdue=bool(parts),
        overdue_paise=sum(unpaid for _, unpaid in parts),
        days_late=(today - min(promised for promised, _ in parts)).days if parts else 0,
        last_entries=_lines(rows, shown),
    )


def top_owed(db: Session, n: int = LIST_SIZE) -> list[OwedRow]:
    """Customers by outstanding amount, largest first. Only customers who owe (balance > 0)."""
    return _owed(_ledgers(db), n)


def overdue(db: Session, today: date, n: int = LIST_SIZE) -> list[OverdueRow]:
    """Customers with an open udhaar whose promise date is before ``today``, most days late
    first (then the larger amount, then the name)."""
    rows: list[OverdueRow] = []
    for item in _ledgers(db):
        parts = _overdue_parts(item.settlement, _promises(item.rows), today)
        if not parts:
            continue
        earliest = min(promised for promised, _ in parts)
        rows.append(
            OverdueRow(
                customer_id=item.customer.id,
                name=item.customer.name,
                area=item.customer.area,
                amount_paise=sum(unpaid for _, unpaid in parts),
                days_late=(today - earliest).days,
                promise_date=earliest,
            )
        )
    rows.sort(key=lambda r: (-r.days_late, -r.amount_paise, _name_key(r.name)))
    return rows[:n]


def recently_paid(
    db: Session, today: date, days: int = RECENT_DAYS, n: int = LIST_SIZE
) -> list[PaidRow]:
    """The latest payments of the last ``days`` IST days (today included), newest first.
    A payment that was reversed does not count; a correction's replacement does."""
    first_day = today - timedelta(days=days - 1)
    found: list[tuple[Entry, Customer]] = []
    for item in _ledgers(db):
        cancelled = item.settlement.cancelled_ids
        for row in item.rows:
            if row.kind is not EntryKind.PAYMENT or row.id in cancelled:
                continue
            if first_day <= ist_day(row.created_at) <= today:
                found.append((row, item.customer))
    found.sort(
        key=lambda pair: (
            pair[0].created_at.astimezone(UTC),
            pair[0].seq_in_turn,
            str(pair[0].id),
        ),
        reverse=True,
    )
    return [
        PaidRow(
            entry_id=row.id,
            customer_id=customer.id,
            name=customer.name,
            area=customer.area,
            amount_paise=row.amount_paise,
            day=ist_day(row.created_at),
        )
        for row, customer in found[:n]
    ]


def daily_summary(db: Session, today: date) -> DailySummary:
    """Today's udhaar given and payments returned (reversed entries excluded, correction
    replacements included), the net change, the shop's totals now, and the top 3 pending."""
    ledgers = _ledgers(db)
    given = returned = outstanding = credit = 0
    for item in ledgers:
        settlement = item.settlement
        outstanding += settlement.outstanding_paise
        credit += settlement.credit_paise
        for row in item.rows:
            if row.id in settlement.cancelled_ids or ist_day(row.created_at) != today:
                continue
            if row.kind is EntryKind.UDHAAR:
                given += row.amount_paise
            elif row.kind is EntryKind.PAYMENT:
                returned += row.amount_paise
    return DailySummary(
        day=today,
        given_today_paise=given,
        returned_today_paise=returned,
        net_change_paise=given - returned,
        total_outstanding_paise=outstanding,
        total_credit_paise=credit,
        top_pending=tuple(_owed(ledgers, TOP_PENDING)),
    )


# ------------------------------------------------- UI read additions (dashboard, filters)
#
# Added for the UI redesign (DESIGN.md section 12.4, B-1 to B-4). Read-only, integer paise,
# every number from ``settle()`` or a count of rows; no SQL arithmetic, no LLM.
#
# Convention (the same as ``daily_summary``): an udhaar or payment counts on the IST day of
# its ``created_at`` unless ``settle()`` cancelled it (a reversal points at it, whenever that
# reversal happened); reversal rows themselves are never counted as udhaar or payment.

SERIES_DAYS: Final = 30
ACTIVITY_SIZE: Final = 8
REMIND_SIZE: Final = 10
WHATSAPP_ENTRY_KINDS: Final = (MessageKind.CONFIRMATION, MessageKind.CORRECTION)
_ALL_ROWS: Final = 1_000_000_000


@dataclass(frozen=True)
class SeriesDay:
    day: date  # IST calendar day
    udhaar_paise: int
    payment_paise: int


@dataclass(frozen=True)
class ActivityRow:
    entry_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    kind: EntryKind
    amount_paise: int
    created_at: datetime
    confirmation: str | None  # "verified" | "disputed" | None
    whatsapp_status: str | None  # OutboundStatus value of the latest message about the entry


def ist_bounds(first_day: date, last_day: date) -> tuple[datetime, datetime]:
    """UTC instants ``[start, end)`` covering the IST days ``first_day`` to ``last_day``
    inclusive."""
    start = datetime.combine(first_day, time.min, tzinfo=IST).astimezone(UTC)
    end = datetime.combine(last_day + timedelta(days=1), time.min, tzinfo=IST).astimezone(UTC)
    return start, end


def daily_series(db: Session, today: date, days: int = SERIES_DAYS) -> list[SeriesDay]:
    """Udhaar given and payments returned per IST day for the last ``days`` days (``today``
    included), oldest first. Always ``days`` rows; a day with nothing is zero."""
    first_day = today - timedelta(days=days - 1)
    udhaar = {first_day + timedelta(days=i): 0 for i in range(days)}
    payment = dict(udhaar)
    for item in _ledgers(db):
        cancelled = item.settlement.cancelled_ids
        for row in item.rows:
            if row.id in cancelled:
                continue
            day = ist_day(row.created_at)
            if day not in udhaar:
                continue
            if row.kind is EntryKind.UDHAAR:
                udhaar[day] += row.amount_paise
            elif row.kind is EntryKind.PAYMENT:
                payment[day] += row.amount_paise
    return [SeriesDay(day, udhaar[day], payment[day]) for day in sorted(udhaar)]


def reliability_for_all(db: Session, today: date) -> dict[uuid.UUID, ReliabilityScore]:
    """The reliability score of every customer that has entries (feature 10's
    ``compute_reliability``), with the shop's entries and confirmations read once. A customer
    with no entries is absent: the caller treats them as "new"."""
    from app.services.reliability import compute_reliability

    ledgers = _ledgers(db)
    owner = {row.id: item.customer.id for item in ledgers for row in item.rows}
    latest: dict[uuid.UUID, ConfirmationState] = {}
    for event in db.scalars(
        select(EntryConfirmation).order_by(EntryConfirmation.created_at, EntryConfirmation.id)
    ):
        latest[event.entry_id] = event.state
    disputed: dict[uuid.UUID, set[uuid.UUID]] = {}
    for entry_id, state in latest.items():
        if state is ConfirmationState.DISPUTED and entry_id in owner:
            disputed.setdefault(owner[entry_id], set()).add(entry_id)
    return {
        item.customer.id: compute_reliability(
            item.rows,
            item.settlement,
            dispute_ids=frozenset(disputed.get(item.customer.id, ())),
            today=today,
        )
        for item in ledgers
    }


def risky_count(scores: dict[uuid.UUID, ReliabilityScore]) -> int:
    """How many customers have the ``risky`` badge."""
    return sum(1 for score in scores.values() if score.badge.value == "risky")


def overdue_totals(db: Session, today: date) -> tuple[int, int]:
    """(paise still unpaid on overdue udhaar, number of customers with something overdue)."""
    rows = overdue(db, today, _ALL_ROWS)
    return sum(r.amount_paise for r in rows), len(rows)


def reminder_candidates(db: Session, today: date, limit: int = REMIND_SIZE) -> list[OverdueRow]:
    """Customers to chase today: overdue ones, most days late first."""
    return overdue(db, today, limit)


def today_entry_count(db: Session, today: date) -> int:
    """Udhaar and payment entries created on the IST day ``today`` (reversal rows are not
    counted; an entry that was reversed later still was created today)."""
    start, end = ist_bounds(today, today)
    rows = db.execute(
        select(Entry.id).where(
            Entry.kind != EntryKind.REVERSAL, Entry.created_at >= start, Entry.created_at < end
        )
    ).all()
    return len(rows)


def customer_names(
    db: Session, customer_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[str, str | None]]:
    """``{customer id: (name, area)}`` for the customers of this shop among ``customer_ids``."""
    ids = set(customer_ids)
    if not ids:
        return {}
    rows = db.execute(select(Customer.id, Customer.name, Customer.area).where(Customer.id.in_(ids)))
    return {cid: (name, area) for cid, name, area in rows}


def whatsapp_status_for(
    db: Session, entry_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[OutboundStatus, str | None]]:
    """``{entry id: (status, reason)}`` of the latest confirmation or correction WhatsApp
    message about each entry (``outbound_messages``, feature 08). Entries with none are absent."""
    ids = list(entry_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(OutboundMessage)
        .where(OutboundMessage.entry_id.in_(ids), OutboundMessage.kind.in_(WHATSAPP_ENTRY_KINDS))
        .order_by(OutboundMessage.created_at, OutboundMessage.id)
    )
    latest: dict[uuid.UUID, tuple[OutboundStatus, str | None]] = {}
    for message in rows:
        if message.entry_id is not None:
            latest[message.entry_id] = (message.status, message.status_reason)
    return latest


def recent_activity(db: Session, limit: int = ACTIVITY_SIZE) -> list[ActivityRow]:
    """The newest entries of the shop (reversals included), newest first."""
    entries = list(db.scalars(select(Entry).order_by(*ENTRY_ORDER_DESC).limit(limit)))
    ids = [e.id for e in entries]
    names = customer_names(db, {e.customer_id for e in entries})
    states = confirmations.states_for(db, ids)
    whatsapp = whatsapp_status_for(db, ids)
    return [
        ActivityRow(
            entry_id=e.id,
            customer_id=e.customer_id,
            customer_name=names.get(e.customer_id, ("", None))[0],
            kind=e.kind,
            amount_paise=e.amount_paise,
            created_at=e.created_at,
            confirmation=states[e.id].value if e.id in states else None,
            whatsapp_status=whatsapp[e.id][0].value if e.id in whatsapp else None,
        )
        for e in entries
    ]


def balance_after_for(
    db: Session, customer_id: uuid.UUID, entry_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """``{entry id: the customer's balance right after that entry}`` for ``entry_ids``,
    replaying the customer's entries in ledger order with ``settle()``. Raises
    ``ledger.NotFoundError`` for a customer that is not in this shop.

    A reversal is replayed only once its target has been (a reversal that sorts before its
    target at an equal timestamp is left out of that prefix, like the target)."""
    rows = ledger.customer_entries(db, customer_id)
    wanted = set(entry_ids)
    seen: set[uuid.UUID] = set()
    out: dict[uuid.UUID, int] = {}
    for index, row in enumerate(rows):
        seen.add(row.id)
        if row.id not in wanted:
            continue
        prefix = [
            r
            for r in rows[: index + 1]
            if r.kind is not EntryKind.REVERSAL or r.reverses_entry_id in seen
        ]
        out[row.id] = settle(prefix).balance_paise
    return out


def list_entries_filtered(
    db: Session,
    *,
    customer_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    kind: EntryKind | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Entry]:
    """The audit list, newest first, reversals included, with optional filters. The dates
    are IST calendar days, both inclusive. Raises ``ledger.NotFoundError`` for a customer
    that is not in this shop."""
    query = select(Entry)
    if customer_id is not None:
        if db.scalar(select(Customer.id).where(Customer.id == customer_id)) is None:
            raise ledger.NotFoundError("customer not found")
        query = query.where(Entry.customer_id == customer_id)
    if kind is not None:
        query = query.where(Entry.kind == kind)
    if date_from is not None:
        query = query.where(Entry.created_at >= ist_bounds(date_from, date_from)[0])
    if date_to is not None:
        query = query.where(Entry.created_at < ist_bounds(date_to, date_to)[1])
    return list(db.scalars(query.order_by(*ENTRY_ORDER_DESC).limit(limit).offset(offset)))
