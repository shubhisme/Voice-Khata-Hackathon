"""``/api/entries`` and ``/api/customers/{id}/balance``: the ledger over HTTP.

Append-only: there is no PATCH, PUT or DELETE route. Undo and correction are POSTs that
add reversal (and replacement) entries. Every call runs on ``TenantDb``, so another shop's
customer or entry id answers 404 and writes nothing. Money is integer paise.

Feature 08: every write queues the customer's WhatsApp message through the same hook as the
turn graph (``app.services.notify.after_ledger_change``: a confirmation for a new entry, a
correction for a reversal of an entry the customer was told about) **in the same
transaction**, and sends it with ``whatsapp.dispatch_queued`` **after** the commit. A send
failure never fails the request. Entries carry ``confirmation`` (null, verified, disputed).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from datetime import date
from typing import Annotated, NoReturn, TypeVar

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantDb
from app.api.schemas import (
    AllocationOut,
    BalanceOut,
    CorrectLastIn,
    EntryCreatedOut,
    EntryCreateIn,
    EntryOut,
    LedgerActionOut,
    OpenUdhaarOut,
)
from app.models import Entry, EntryKind, EntrySource, entry_order_key
from app.services import confirmations, ledger, notify, reports, whatsapp
from app.services.ledger import (
    CannotReverseError,
    InvalidEntryError,
    LedgerError,
    LedgerResult,
    NotFoundError,
    NothingToUndoError,
)
from app.services.settlement import settle

router = APIRouter(tags=["entries"])
T = TypeVar("T")

LAST_ENTRIES = 5
CONCURRENT_CHANGE = "the ledger changed at the same time; reload and try again"


def _raise_http(exc: LedgerError) -> NoReturn:
    if isinstance(exc, NotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, InvalidEntryError):
        code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif isinstance(exc, CannotReverseError | NothingToUndoError):
        code = status.HTTP_409_CONFLICT
    else:  # pragma: no cover - every LedgerError subclass is mapped above
        code = status.HTTP_400_BAD_REQUEST
    raise HTTPException(status_code=code, detail=str(exc)) from exc


def _write(db: Session, call: Callable[[], LedgerResult]) -> LedgerResult:
    """Run one service call, queue the customer's message, commit, then send it. Domain
    errors map to HTTP; the send runs after the commit and never raises."""
    try:
        result = call()
        notify.after_ledger_change(db, result)  # queues only; never raises
        db.commit()
    except LedgerError as exc:
        db.rollback()
        _raise_http(exc)
    except IntegrityError as exc:  # e.g. two concurrent reversals of one entry
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CONCURRENT_CHANGE) from exc
    whatsapp.dispatch_queued(db)
    return result


def _read(call: Callable[[], T]) -> T:
    try:
        return call()
    except LedgerError as exc:
        _raise_http(exc)


# --------------------------------------------------------------------- serialisers


def _effect(kind: EntryKind, amount: int, target_kind: EntryKind | None) -> int:
    # A reversal undoes its target: minus an udhaar, plus a payment.
    return ledger.effect_paise(kind, amount, target_kind)


def _entries_out(
    db: Session, entries: Sequence[Entry], *, balances: dict[uuid.UUID, int] | None = None
) -> list[EntryOut]:
    """``balances`` is ``{entry id: balance right after it}``; only the per-customer listing
    passes it, so ``balance_after_paise`` is null everywhere else."""
    kinds = {e.id: e.kind for e in entries}
    missing = {
        e.reverses_entry_id
        for e in entries
        if e.reverses_entry_id is not None and e.reverses_entry_id not in kinds
    }
    if missing:
        rows = db.execute(select(Entry.id, Entry.kind).where(Entry.id.in_(missing)))
        kinds.update({entry_id: kind for entry_id, kind in rows})
    reversals = ledger.reversed_by(db, [e.id for e in entries])
    found = confirmations.states_for(db, [e.id for e in entries])
    states = {entry_id: state.value for entry_id, state in found.items()}
    names = reports.customer_names(db, {e.customer_id for e in entries})
    whatsapp_states = reports.whatsapp_status_for(db, [e.id for e in entries])
    return [
        EntryOut(
            id=e.id,
            customer_id=e.customer_id,
            kind=e.kind,
            amount_paise=e.amount_paise,
            effect_paise=_effect(
                e.kind,
                e.amount_paise,
                kinds.get(e.reverses_entry_id) if e.reverses_entry_id else None,
            ),
            reverses_entry_id=e.reverses_entry_id,
            replaces_entry_id=e.replaces_entry_id,
            reversed_by_entry_id=reversals.get(e.id),
            raw_text=e.raw_text,
            items=e.items,
            promise_date=e.promise_date,
            promise_phrase=e.promise_phrase,
            note=e.note,
            source=e.source,
            turn_id=e.turn_id,
            seq_in_turn=e.seq_in_turn,
            created_at=e.created_at,
            confirmation=states.get(e.id),
            customer_name=names[e.customer_id][0] if e.customer_id in names else None,
            customer_area=names[e.customer_id][1] if e.customer_id in names else None,
            balance_after_paise=balances.get(e.id) if balances is not None else None,
            whatsapp_status=whatsapp_states[e.id][0] if e.id in whatsapp_states else None,
            whatsapp_reason=whatsapp_states[e.id][1] if e.id in whatsapp_states else None,
        )
        for e in entries
    ]


def _balance_out(db: Session, customer_id: uuid.UUID) -> BalanceOut:
    entries = ledger.customer_entries(db, customer_id)
    result = settle(entries)
    by_id = {e.id: e for e in entries}
    newest = sorted(entries, key=entry_order_key, reverse=True)[:LAST_ENTRIES]
    return BalanceOut(
        customer_id=customer_id,
        balance_paise=result.balance_paise,
        outstanding_paise=result.outstanding_paise,
        credit_paise=result.credit_paise,
        open_udhaar=[
            OpenUdhaarOut(
                entry_id=o.entry_id,
                amount_paise=o.amount_paise,
                paid_paise=o.paid_paise,
                remaining_paise=o.remaining_paise,
                created_at=by_id[o.entry_id].created_at,
                promise_date=by_id[o.entry_id].promise_date,
            )
            for o in result.open_udhaar
        ],
        settled_udhaar_ids=list(result.settled_udhaar_ids),
        last_entries=_entries_out(db, newest),
    )


def _action_out(db: Session, result: LedgerResult) -> LedgerActionOut:
    reversed_entry = _entries_out(db, [result.reversed_entry])[0] if result.reversed_entry else None
    return LedgerActionOut(
        action=result.action,
        created=_entries_out(db, result.created),
        reversed_entry=reversed_entry,
        balance=_balance_out(db, result.customer_id),
    )


# -------------------------------------------------------------------------- routes


def _create(db: Session, body: EntryCreateIn) -> LedgerResult:
    if body.kind == "udhaar":
        return ledger.record_udhaar(
            db,
            body.customer_id,
            body.amount_paise,
            items=body.items,
            promise_date=body.promise_date,
            promise_phrase=body.promise_phrase,
            raw_text=body.raw_text,
            note=body.note,
            source=EntrySource.API,
        )
    if body.promise_date is not None or body.promise_phrase is not None:
        raise InvalidEntryError("a payment has no promise date")
    return ledger.record_payment(
        db,
        body.customer_id,
        body.amount_paise,
        items=body.items,
        raw_text=body.raw_text,
        note=body.note,
        source=EntrySource.API,
    )


@router.post("/api/entries", status_code=status.HTTP_201_CREATED)
def create_entry(body: EntryCreateIn, db: TenantDb) -> EntryCreatedOut:
    result = _write(db, lambda: _create(db, body))
    entry = result.created[0]
    return EntryCreatedOut(
        entry=_entries_out(db, [entry])[0],
        allocations=[
            AllocationOut(
                payment_entry_id=a.payment_id,
                udhaar_entry_id=a.udhaar_id,
                amount_paise=a.amount_paise,
            )
            for a in result.settlement.allocations_for(entry.id)
        ],
        balance=_balance_out(db, result.customer_id),
    )


@router.get("/api/entries")
def list_entries(
    db: TenantDb,
    customer_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    date_from: date | None = None,
    date_to: date | None = None,
    kind: EntryKind | None = None,
) -> list[EntryOut]:
    """Newest first. ``date_from``/``date_to`` are IST calendar days, both inclusive. With a
    ``customer_id`` every row also carries ``balance_after_paise``."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from is after date_to",
        )
    entries = _read(
        lambda: reports.list_entries_filtered(
            db,
            customer_id=customer_id,
            date_from=date_from,
            date_to=date_to,
            kind=kind,
            limit=limit,
            offset=offset,
        )
    )
    balances: dict[uuid.UUID, int] | None = None
    if customer_id is not None:
        wanted = customer_id
        balances = _read(lambda: reports.balance_after_for(db, wanted, [e.id for e in entries]))
    return _entries_out(db, entries, balances=balances)


@router.post("/api/entries/undo-last")
def undo_last(db: TenantDb) -> LedgerActionOut:
    return _action_out(db, _write(db, lambda: ledger.undo_last(db, source=EntrySource.API)))


@router.post("/api/entries/correct-last")
def correct_last(body: CorrectLastIn, db: TenantDb) -> LedgerActionOut:
    result = _write(db, lambda: ledger.correct_last(db, body.amount_paise, source=EntrySource.API))
    return _action_out(db, result)


@router.get("/api/entries/{entry_id}")
def get_entry(entry_id: uuid.UUID, db: TenantDb) -> EntryOut:
    return _entries_out(db, [_read(lambda: ledger.get_entry(db, entry_id))])[0]


@router.post("/api/entries/{entry_id}/reverse")
def reverse_entry(entry_id: uuid.UUID, db: TenantDb) -> LedgerActionOut:
    result = _write(db, lambda: ledger.reverse_entry(db, entry_id, source=EntrySource.API))
    return _action_out(db, result)


@router.get("/api/customers/{customer_id}/balance")
def customer_balance(customer_id: uuid.UUID, db: TenantDb) -> BalanceOut:
    return _read(lambda: _balance_out(db, customer_id))
