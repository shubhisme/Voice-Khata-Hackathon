"""WhatsApp messages and entry confirmations (feature 08). All three tables are shop-scoped.

* ``outbound_messages``: the **transactional outbox**. A row is added ``queued`` inside the
  caller's transaction (``app.services.whatsapp.queue_message``) and sent after the commit.
  These are not financial rows, so ``status``, ``status_reason``, ``provider_sid``,
  ``attempts`` and ``updated_at`` may be updated as the message moves along.
* ``inbound_messages``: what customers replied (Twilio or the simulated phone), with the label
  the classifier gave it. ``provider_sid`` (Twilio's ``MessageSid``) is unique, which makes the
  webhook idempotent.
* ``entry_confirmations``: **append-only events** (``verified`` / ``disputed``) on a ledger
  entry. An entry's state is its latest event. ``entries`` itself never gets a column for
  this (ledger contract). An ORM guard below refuses UPDATE and DELETE.

``to_number`` is E.164 and is never logged (``app.log.mask_phone`` only).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import cast

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, mapped_column
from sqlalchemy.sql import util as sql_util
from sqlalchemy.sql.elements import ClauseElement

from app.models.base import (
    Base,
    Language,
    ShopScoped,
    UTCDateTime,
    language_type,
    str_enum_type,
    utcnow,
)
from app.models.entry import AppendOnlyError


class MessageKind(StrEnum):
    CONFIRMATION = "confirmation"  # an udhaar or payment was saved
    CORRECTION = "correction"  # an entry the customer was told about was undone or corrected
    BALANCE_REPLY = "balance_reply"  # answer to "mera kitna baaki hai"
    DISPUTE_ACK = "dispute_ack"  # "Dukaandaar ko bata diya gaya hai."
    DEFAULT_REPLY = "default_reply"  # polite answer to anything else
    REMINDER = "reminder"  # feature 09


class MessageChannel(StrEnum):
    MOCK = "mock"  # the in-app simulated phone
    TWILIO = "twilio"  # the Twilio WhatsApp sandbox


class OutboundStatus(StrEnum):
    QUEUED = "queued"  # in the outbox, not handed to a channel yet
    SENT = "sent"  # accepted by the channel (mock: shown in the simulated phone)
    DELIVERED = "delivered"  # Twilio reported delivered or read
    UNDELIVERABLE = "undeliverable"  # will never arrive; ``status_reason`` says why
    FAILED = "failed"  # a transient failure (timeout, 5xx); the worker retries it


class InboundLabel(StrEnum):
    CONFIRM = "confirm"
    DISPUTE = "dispute"
    BALANCE_QUERY = "balance_query"
    OTHER = "other"


class ConfirmationState(StrEnum):
    VERIFIED = "verified"
    DISPUTED = "disputed"


class OutboundMessage(ShopScoped, Base):
    __tablename__ = "outbound_messages"
    __table_args__ = (sa.CheckConstraint("attempts >= 0", name="attempts_nonnegative"),)

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    # The entry this message is about (a confirmation's entry, a correction's replacement or
    # undone entry). NULL for balance replies, acks and default replies.
    entry_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("entries.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[MessageKind] = mapped_column(str_enum_type(MessageKind, "kind"))
    language: Mapped[Language] = mapped_column(language_type("language"))
    body: Mapped[str] = mapped_column(sa.Text)
    channel: Mapped[MessageChannel] = mapped_column(str_enum_type(MessageChannel, "channel"))
    # E.164 at the time of queueing. NULL when the customer has no number (mock still shows it).
    to_number: Mapped[str | None] = mapped_column(sa.String(16), index=True)
    status: Mapped[OutboundStatus] = mapped_column(str_enum_type(OutboundStatus, "status"))
    # A short reason code, e.g. "no_number", "63016 outside_24h_window", "timeout".
    status_reason: Mapped[str | None] = mapped_column(sa.String(200))
    # Twilio's Message SID (SM...). NULL for mock messages. Unique: status callbacks find it.
    provider_sid: Mapped[str | None] = mapped_column(sa.String(64), unique=True)
    attempts: Mapped[int] = mapped_column(sa.SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class InboundMessage(ShopScoped, Base):
    __tablename__ = "inbound_messages"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    # Verbatim (truncated to 2000 characters). Never logged.
    body: Mapped[str] = mapped_column(sa.Text)
    # What the reply was treated as. A confirm or dispute with no pending confirmation is
    # stored as ``other``, because that is what it did.
    label: Mapped[InboundLabel] = mapped_column(str_enum_type(InboundLabel, "label"))
    channel: Mapped[MessageChannel] = mapped_column(str_enum_type(MessageChannel, "channel"))
    # Twilio's MessageSid; NULL for the simulated phone. Unique: a redelivery is a no-op.
    provider_sid: Mapped[str | None] = mapped_column(sa.String(64), unique=True)
    # The entry a confirm or dispute was applied to.
    related_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("entries.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class EntryConfirmation(ShopScoped, Base):
    __tablename__ = "entry_confirmations"

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("entries.id", ondelete="RESTRICT"), index=True
    )
    state: Mapped[ConfirmationState] = mapped_column(str_enum_type(ConfirmationState, "state"))
    inbound_message_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("inbound_messages.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


# -------------------------------------------------------- append-only (confirmations)


@event.listens_for(Session, "before_flush")
def _guard_confirmation_flush(session: Session, _flush_context: object, _instances: object) -> None:
    for obj in session.deleted:
        if isinstance(obj, EntryConfirmation):
            raise AppendOnlyError("entry_confirmations are append-only: delete is not allowed")
    for obj in session.dirty:
        if isinstance(obj, EntryConfirmation) and session.is_modified(obj):
            raise AppendOnlyError("entry_confirmations are append-only: update is not allowed")


@event.listens_for(Session, "do_orm_execute")
def _guard_confirmation_bulk(state: ORMExecuteState) -> None:
    if not (state.is_update or state.is_delete):
        return
    if any(m.class_ is EntryConfirmation for m in state.all_mappers):
        raise AppendOnlyError("entry_confirmations are append-only")
    tables = sql_util.find_tables(cast(ClauseElement, state.statement), include_crud=True)
    if EntryConfirmation.__table__ in tables:
        raise AppendOnlyError("entry_confirmations are append-only")
