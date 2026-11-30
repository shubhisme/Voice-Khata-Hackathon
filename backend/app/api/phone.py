"""The simulated phone and the shopkeeper's dispute alerts (feature 08). Scoped by the session.

* ``GET /api/phone/{customer_id}``: one customer's WhatsApp thread, outbound and inbound,
  oldest first, paginated backwards (``limit``, ``before``). Works in both modes: in real mode
  it is the shopkeeper's read-only view of what was sent and received.
* ``POST /api/phone/{customer_id}/reply {body}``: the customer "replies" from the simulated
  phone. It runs **the same inbound handler** as the Twilio webhook, minus the signature
  check, with ``channel=mock``. 409 when WhatsApp is real: real replies come from real phones.
* ``GET /api/alerts``: recent disputes (entries whose current state is ``disputed`` and that
  are still in effect).

Another shop's customer id is 404, as everywhere else. No route here can write a ledger entry.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import SettingsDep, TenantDb
from app.api.schemas import RequestModel
from app.models import (
    ConfirmationState,
    Customer,
    EntryKind,
    InboundLabel,
    InboundMessage,
    Language,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
)
from app.modes import detect_modes
from app.services import confirmations, whatsapp
from app.services.dates import format_promise_date
from app.services.inbound import handle_inbound
from app.services.reports import ist_day

router = APIRouter(tags=["phone"])

REAL_MODE_REPLY = "WhatsApp is real: replies come from real phones, not from this page."


class PhoneCustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    area: str | None
    has_whatsapp: bool  # the number itself is never sent
    language: Language  # the language messages go out in


class PhoneMessageOut(BaseModel):
    id: uuid.UUID
    direction: Literal["out", "in"]
    kind: MessageKind | None = None  # outbound only
    label: InboundLabel | None = None  # inbound only: what the reply was treated as
    body: str
    channel: MessageChannel
    status: OutboundStatus | None = None  # outbound only
    status_reason: str | None = None
    entry_id: uuid.UUID | None = None  # the entry it is about (or the one a reply hit)
    confirmation: ConfirmationState | None = None  # that entry's current state
    created_at: datetime


class PhoneThreadOut(BaseModel):
    customer: PhoneCustomerOut
    mode: Literal["mock", "real"]
    read_only: bool  # true in real mode: the reply box is for the simulated phone only
    messages: list[PhoneMessageOut]  # oldest first
    # Pass as ``before`` to load older messages; null when there are none.
    next_before: datetime | None = None


class PhoneReplyIn(RequestModel):
    body: Annotated[str, StringConstraints(min_length=1, max_length=1000)]


class PhoneReplyOut(BaseModel):
    id: uuid.UUID  # the stored inbound message
    label: InboundLabel
    related_entry_id: uuid.UUID | None
    confirmation: ConfirmationState | None
    replies: list[PhoneMessageOut]


class AlertOut(BaseModel):
    entry_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    customer_area: str | None
    kind: EntryKind
    amount_paise: int
    entry_day_display: str  # "28 Nov, Sat", Asia/Kolkata
    disputed_at: datetime
    reply_text: str | None


def _customer(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.id == customer_id))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer not found")
    return customer


def _out(
    row: OutboundMessage, states: dict[uuid.UUID, ConfirmationState]
) -> PhoneMessageOut:
    return PhoneMessageOut(
        id=row.id,
        direction="out",
        kind=row.kind,
        body=row.body,
        channel=row.channel,
        status=row.status,
        status_reason=row.status_reason,
        entry_id=row.entry_id,
        confirmation=states.get(row.entry_id) if row.entry_id else None,
        created_at=row.created_at,
    )


def _in(row: InboundMessage, states: dict[uuid.UUID, ConfirmationState]) -> PhoneMessageOut:
    return PhoneMessageOut(
        id=row.id,
        direction="in",
        label=row.label,
        body=row.body,
        channel=row.channel,
        entry_id=row.related_entry_id,
        confirmation=states.get(row.related_entry_id) if row.related_entry_id else None,
        created_at=row.created_at,
    )


@router.get("/api/phone/{customer_id}")
def phone_thread(
    customer_id: uuid.UUID,
    db: TenantDb,
    settings: SettingsDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: datetime | None = None,
) -> PhoneThreadOut:
    customer = _customer(db, customer_id)
    out_q = select(OutboundMessage).where(OutboundMessage.customer_id == customer.id)
    in_q = select(InboundMessage).where(InboundMessage.customer_id == customer.id)
    if before is not None:
        if before.tzinfo is None:
            before = before.replace(tzinfo=UTC)  # a bare timestamp is read as UTC
        out_q = out_q.where(OutboundMessage.created_at < before)
        in_q = in_q.where(InboundMessage.created_at < before)
    outbound = list(
        db.scalars(out_q.order_by(OutboundMessage.created_at.desc()).limit(limit + 1))
    )
    inbound = list(db.scalars(in_q.order_by(InboundMessage.created_at.desc()).limit(limit + 1)))
    entry_ids = {r.entry_id for r in outbound if r.entry_id} | {
        r.related_entry_id for r in inbound if r.related_entry_id
    }
    states = confirmations.states_for(db, entry_ids)
    merged = [_out(r, states) for r in outbound] + [_in(r, states) for r in inbound]
    merged.sort(key=lambda m: (m.created_at, m.direction == "out"), reverse=True)
    page = merged[:limit]
    real = detect_modes(settings).whatsapp.is_real
    return PhoneThreadOut(
        customer=PhoneCustomerOut(
            id=customer.id,
            name=customer.name,
            area=customer.area,
            has_whatsapp=bool(customer.whatsapp_number),
            language=whatsapp.customer_language(db, customer),
        ),
        mode="real" if real else "mock",
        read_only=real,
        messages=list(reversed(page)),
        next_before=page[-1].created_at if len(merged) > limit and page else None,
    )


@router.post("/api/phone/{customer_id}/reply", status_code=status.HTTP_201_CREATED)
def phone_reply(
    customer_id: uuid.UUID, body: PhoneReplyIn, db: TenantDb, settings: SettingsDep
) -> PhoneReplyOut:
    if detect_modes(settings).whatsapp.is_real:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=REAL_MODE_REPLY)
    customer = _customer(db, customer_id)
    if not body.body.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="empty")
    result = handle_inbound(
        db, customer, body.body, channel=MessageChannel.MOCK, settings=settings
    )
    if result.status != "handled" or result.inbound_id is None or result.label is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="try again")
    replies = list(
        db.scalars(select(OutboundMessage).where(OutboundMessage.id.in_(result.reply_ids)))
    )
    related = result.related_entry_id
    states = confirmations.states_for(db, [related] if related else [])
    return PhoneReplyOut(
        id=result.inbound_id,
        label=result.label,
        related_entry_id=related,
        confirmation=states.get(related) if related else None,
        replies=[_out(r, states) for r in replies],
    )


@router.get("/api/alerts")
def alerts(
    db: TenantDb, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[AlertOut]:
    return [
        AlertOut(
            entry_id=a.entry_id,
            customer_id=a.customer_id,
            customer_name=a.customer_name,
            customer_area=a.customer_area,
            kind=a.entry_kind,
            amount_paise=a.amount_paise,
            entry_day_display=format_promise_date(ist_day(a.entry_created_at)),
            disputed_at=a.disputed_at,
            reply_text=a.reply_text,
        )
        for a in confirmations.recent_disputes(db, limit=limit)
    ]

