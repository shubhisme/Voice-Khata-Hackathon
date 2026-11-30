"""One customer reply in, at most one confirmation event and one reply out (feature 08).

The **same handler** serves the Twilio webhook (``channel=twilio``) and the simulated phone
(``channel=mock``). The session is scoped to the one shop the reply belongs to; the caller
matched the shop first (webhook) or took it from the login (simulated phone).

What each label does (``app.services.reply_classifier`` picks the label):

* ``confirm``: a ``verified`` event on the customer's latest unconfirmed confirmation from
  the last 7 days (``confirmations.pending_confirmation``);
* ``dispute``: a ``disputed`` event on it, which raises the shopkeeper's alert
  (``GET /api/alerts``), and a ``dispute_ack`` reply ("Dukaandaar ko bata diya gaya hai.");
* ``balance_query``: a ``balance_reply`` with **this customer's** balance from ``settle()``;
* ``other``: a polite ``default_reply``.

A confirm or dispute with no pending confirmation is handled (and stored) as ``other``.

**No path here can create, change or reverse a ledger entry.** This module never calls a
writing function of ``app.services.ledger``; the only ledger call is ``balance_for``, which
reads. The worst a reply can do is set a verified/disputed flag.

Idempotent on ``provider_sid`` (Twilio's ``MessageSid``): a redelivered message is
acknowledged and nothing is done again. The body is stored verbatim (truncated) and never
logged.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final, Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import messages
from app.config import Settings, get_settings
from app.models import (
    ConfirmationState,
    Customer,
    InboundLabel,
    InboundMessage,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    utcnow,
)
from app.services import confirmations, ledger, reply_classifier, whatsapp
from app.services.llm import StructuredLlm, llm_from_settings
from app.services.notify import balance_text

logger = logging.getLogger("voicekhata.inbound")

MAX_BODY_CHARS: Final = 2000


@dataclass(frozen=True)
class InboundResult:
    status: Literal["handled", "duplicate"]
    inbound_id: uuid.UUID | None = None
    label: InboundLabel | None = None
    related_entry_id: uuid.UUID | None = None
    reply_ids: list[uuid.UUID] = field(default_factory=list)


def _reply(
    db: Session,
    customer: Customer,
    kind: MessageKind,
    code: str,
    settings: Settings,
    **fields: str,
) -> OutboundMessage:
    language = whatsapp.customer_language(db, customer)
    body = messages.message(code, language, **fields)
    return whatsapp.queue_message(db, customer, kind, body, language=language, settings=settings)


def _raced(db: Session, channel: MessageChannel) -> InboundResult:
    """Two deliveries of one MessageSid raced: the other one won; this one is a no-op."""
    db.rollback()
    logger.info("inbound duplicate ignored (race): channel=%s", channel.value)
    return InboundResult("duplicate")


def handle_inbound(
    db: Session,
    customer: Customer,
    body: str,
    *,
    channel: MessageChannel,
    provider_sid: str | None = None,
    settings: Settings | None = None,
    llm: StructuredLlm | None = None,
    use_settings_llm: bool = True,
    now: datetime | None = None,
) -> InboundResult:
    """Classify and act on one reply, commit, then dispatch the reply. ``db`` is scoped to
    the customer's shop. ``llm`` defaults to the configured one (None in mock mode)."""
    settings = settings or get_settings()
    now = now or utcnow()
    if provider_sid is not None:
        seen = db.scalar(
            select(InboundMessage.id).where(InboundMessage.provider_sid == provider_sid)
        )
        if seen is not None:
            logger.info("inbound duplicate ignored: channel=%s", channel.value)
            return InboundResult("duplicate", inbound_id=seen)
    if llm is None and use_settings_llm:
        llm = llm_from_settings(settings)

    label = InboundLabel(reply_classifier.classify(body, llm))
    pending = None
    if label in (InboundLabel.CONFIRM, InboundLabel.DISPUTE):
        pending = confirmations.pending_confirmation(db, customer.id, now=now)
        if pending is None:
            label = InboundLabel.OTHER
    related = pending.entry_id if pending is not None else None

    inbound = InboundMessage(
        id=uuid.uuid4(),
        customer_id=customer.id,
        body=body[:MAX_BODY_CHARS],
        label=label,
        channel=channel,
        provider_sid=provider_sid,
        related_entry_id=related,
        created_at=now,
    )
    try:
        db.add(inbound)
        db.flush()  # the event below references it
    except IntegrityError:
        return _raced(db, channel)
    replies: list[OutboundMessage] = []
    shop = whatsapp.scoped_shop(db)
    if label is InboundLabel.CONFIRM and related is not None:
        confirmations.record(
            db, related, ConfirmationState.VERIFIED, inbound_message_id=inbound.id
        )
    elif label is InboundLabel.DISPUTE and related is not None:
        confirmations.record(
            db, related, ConfirmationState.DISPUTED, inbound_message_id=inbound.id
        )
        replies.append(
            _reply(db, customer, MessageKind.DISPUTE_ACK, messages.WA_DISPUTE_ACK, settings)
        )
    elif label is InboundLabel.BALANCE_QUERY:
        language = whatsapp.customer_language(db, customer)
        balance = ledger.balance_for(db, customer.id).balance_paise  # read-only, this customer
        replies.append(
            _reply(
                db,
                customer,
                MessageKind.BALANCE_REPLY,
                messages.WA_BALANCE_REPLY,
                settings,
                name=customer.name,
                shop=shop.name,
                balance=balance_text(balance, language),
            )
        )
    else:
        replies.append(
            _reply(
                db,
                customer,
                MessageKind.DEFAULT_REPLY,
                messages.WA_DEFAULT_REPLY,
                settings,
                name=customer.name,
                shop=shop.name,
            )
        )
    try:
        db.commit()
    except IntegrityError:
        return _raced(db, channel)
    logger.info(
        "inbound handled: channel=%s label=%s pending=%s replies=%d",
        channel.value,
        label.value,
        related is not None,
        len(replies),
    )
    if label is InboundLabel.DISPUTE:
        logger.warning("shopkeeper alert: a customer disputed an entry (entry=%s)", related)
    whatsapp.dispatch_queued(db, settings=settings)
    return InboundResult(
        "handled",
        inbound_id=inbound.id,
        label=label,
        related_entry_id=related,
        reply_ids=[r.id for r in replies],
    )
