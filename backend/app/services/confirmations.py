"""Entry confirmation state (feature 08), read from the append-only ``entry_confirmations``
events. Read-only except ``record``. Every function needs a session scoped to one shop.

* An entry's state is its **latest** event (``verified`` or ``disputed``), or None.
* The confirmation a customer's "OK" / "Galat hai" applies to is their **latest unconfirmed**
  confirmation (or correction) message from the **last 7 days** whose entry is still in
  effect (not reversed) and has no event yet. With none, the reply is treated as ``other``.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ConfirmationState,
    Customer,
    Entry,
    EntryConfirmation,
    EntryKind,
    InboundMessage,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
)
from app.services import ledger

PENDING_WINDOW: Final = timedelta(days=7)
CONFIRMABLE_KINDS: Final = (MessageKind.CONFIRMATION, MessageKind.CORRECTION)


def states_for(db: Session, entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, ConfirmationState]:
    """``{entry id: latest state}`` for those of ``entry_ids`` that have an event."""
    ids = list(entry_ids)
    if not ids:
        return {}
    rows = db.scalars(
        select(EntryConfirmation)
        .where(EntryConfirmation.entry_id.in_(ids))
        .order_by(EntryConfirmation.created_at, EntryConfirmation.id)
    )
    states: dict[uuid.UUID, ConfirmationState] = {}
    for event in rows:
        states[event.entry_id] = event.state  # later events overwrite earlier ones
    return states


def record(
    db: Session,
    entry_id: uuid.UUID,
    state: ConfirmationState,
    *,
    inbound_message_id: uuid.UUID | None,
    created_at: datetime | None = None,
) -> EntryConfirmation:
    """Append one event (no flush). The caller owns the transaction."""
    event = EntryConfirmation(
        id=uuid.uuid4(), entry_id=entry_id, state=state, inbound_message_id=inbound_message_id
    )
    if created_at is not None:
        event.created_at = created_at
    db.add(event)
    return event


def pending_confirmation(
    db: Session, customer_id: uuid.UUID, *, now: datetime
) -> OutboundMessage | None:
    """The customer's latest unconfirmed confirmation within 7 days, or None."""
    candidates = list(
        db.scalars(
            select(OutboundMessage)
            .where(
                OutboundMessage.customer_id == customer_id,
                OutboundMessage.kind.in_(CONFIRMABLE_KINDS),
                OutboundMessage.entry_id.is_not(None),
                OutboundMessage.status != OutboundStatus.UNDELIVERABLE,
                OutboundMessage.created_at >= now - PENDING_WINDOW,
            )
            .order_by(OutboundMessage.created_at.desc(), OutboundMessage.id.desc())
        )
    )
    entry_ids = [c.entry_id for c in candidates if c.entry_id is not None]
    if not entry_ids:
        return None
    reversed_ids = ledger.reversed_by(db, entry_ids)
    states = states_for(db, entry_ids)
    kinds = dict(
        db.execute(select(Entry.id, Entry.kind).where(Entry.id.in_(entry_ids))).tuples().all()
    )
    for message in candidates:
        entry_id = message.entry_id
        if entry_id is None or entry_id in reversed_ids or entry_id in states:
            continue
        if kinds.get(entry_id) not in (EntryKind.UDHAAR, EntryKind.PAYMENT):
            continue
        return message
    return None


def latest_undeliverable_reason(db: Session, customer_id: uuid.UUID) -> str | None:
    """The reason of the customer's latest outbound message if it was undeliverable."""
    latest = db.scalars(
        select(OutboundMessage)
        .where(OutboundMessage.customer_id == customer_id)
        .order_by(OutboundMessage.created_at.desc(), OutboundMessage.id.desc())
        .limit(1)
    ).first()
    if latest is None or latest.status is not OutboundStatus.UNDELIVERABLE:
        return None
    return latest.status_reason or "unknown"


@dataclass(frozen=True, slots=True)
class DisputeAlert:
    entry_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    customer_area: str | None
    entry_kind: EntryKind
    amount_paise: int
    entry_created_at: datetime
    disputed_at: datetime
    reply_text: str | None


def recent_disputes(db: Session, *, limit: int = 20) -> list[DisputeAlert]:
    """Entries whose current state is ``disputed`` and that are still in effect (an undo or a
    correction resolves the alert), newest dispute first."""
    events = list(
        db.scalars(
            select(EntryConfirmation).order_by(
                EntryConfirmation.created_at, EntryConfirmation.id
            )
        )
    )
    latest: dict[uuid.UUID, EntryConfirmation] = {}
    for event in events:
        latest[event.entry_id] = event
    disputed = [e for e in latest.values() if e.state is ConfirmationState.DISPUTED]
    if not disputed:
        return []
    entry_ids = [e.entry_id for e in disputed]
    reversed_ids = ledger.reversed_by(db, entry_ids)
    entries = {e.id: e for e in db.scalars(select(Entry).where(Entry.id.in_(entry_ids)))}
    customers = {
        c.id: c
        for c in db.scalars(
            select(Customer).where(Customer.id.in_({e.customer_id for e in entries.values()}))
        )
    }
    inbound_ids = [e.inbound_message_id for e in disputed if e.inbound_message_id is not None]
    replies = {
        m.id: m.body
        for m in db.scalars(select(InboundMessage).where(InboundMessage.id.in_(inbound_ids)))
    }
    alerts: list[DisputeAlert] = []
    for event in sorted(disputed, key=lambda e: (e.created_at, e.id), reverse=True):
        entry = entries.get(event.entry_id)
        if entry is None or entry.id in reversed_ids:
            continue
        customer = customers.get(entry.customer_id)
        alerts.append(
            DisputeAlert(
                entry_id=entry.id,
                customer_id=entry.customer_id,
                customer_name=customer.name if customer else "",
                customer_area=customer.area if customer else None,
                entry_kind=entry.kind,
                amount_paise=entry.amount_paise,
                entry_created_at=entry.created_at,
                disputed_at=event.created_at,
                reply_text=replies.get(event.inbound_message_id)
                if event.inbound_message_id
                else None,
            )
        )
        if len(alerts) >= limit:
            break
    return alerts
