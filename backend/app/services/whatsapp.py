"""The WhatsApp outbox: the sending contract for features 08, 09 and 13.

Contract (``docs/contracts/whatsapp.md``):

1. ``queue_message(db, customer, kind, body, entry_id)`` adds a ``queued`` row **inside the
   caller's transaction** and does no I/O. If the caller rolls back, nothing is sent.
2. After the caller commits, it calls ``dispatch_queued(db)``, which sends this shop's fresh
   queued rows. Sending therefore never runs inside a ledger transaction, and
   ``dispatch_queued`` never raises: a send failure can never fail a turn or an API call.
3. The worker (``retry_due``) retries ``queued`` and ``failed`` rows older than 30 s. After 3
   attempts a row becomes ``undeliverable``. All state is in the table, so this is safe
   across restarts.

Channels: ``mock`` marks the row ``sent`` and the simulated phone shows it; ``twilio`` posts it
to Twilio (``app.services.twilio``). The channel is fixed when the row is queued, from
``app.modes`` (WhatsApp is real only with all three Twilio variables and no ``MOCK_MODE``).

Each send first **claims** its row with a conditional UPDATE on ``attempts`` and commits it, so
two processes never send the same row in the same round. A crash after Twilio accepted a
message but before the row was marked ``sent`` can make the worker send it again (at least
once, not exactly once); that is documented, not hidden.

Logging: kind, channel, status, reason code and the masked number. Never the body.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Final, cast

import httpx
from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.log import mask_phone
from app.models import (
    Customer,
    Language,
    MessageChannel,
    MessageKind,
    OutboundMessage,
    OutboundStatus,
    Shop,
    utcnow,
)
from app.modes import detect_modes
from app.services import twilio
from app.services.ngrok import fetch_ngrok_public_url_sync
from app.services.public_url import TWILIO_STATUS_WEBHOOK_PATH, resolve_public_base_url
from app.tenancy import TenancyError, get_shop_scope, is_unscoped, shop_scoped_session
from app.tenancy import unscoped_session as _unscoped_session

logger = logging.getLogger("voicekhata.whatsapp")

MAX_ATTEMPTS: Final = 3
RETRY_AFTER: Final = timedelta(seconds=30)
RETRYABLE: Final = (OutboundStatus.QUEUED, OutboundStatus.FAILED)

# Tests put an ``httpx.MockTransport`` here; production uses the real network (None).
TWILIO_TRANSPORT: httpx.BaseTransport | None = None
NGROK_TRANSPORT: httpx.BaseTransport | None = None


def _require_scope(db: Session) -> uuid.UUID:
    scope = get_shop_scope(db)
    if scope is None or is_unscoped(db):
        raise TenancyError("the WhatsApp outbox needs a session scoped to one shop")
    return scope


def channel_for(settings: Settings) -> MessageChannel:
    return MessageChannel.TWILIO if detect_modes(settings).whatsapp.is_real else MessageChannel.MOCK


def scoped_shop(db: Session) -> Shop:
    return db.scalars(select(Shop).where(Shop.id == _require_scope(db))).one()


def customer_language(db: Session, customer: Customer) -> Language:
    """The customer's own language, else the shop's (the script follows from it)."""
    return customer.preferred_language or scoped_shop(db).preferred_language


def _log(row: OutboundMessage, event: str) -> None:
    logger.info(
        "whatsapp %s: kind=%s channel=%s status=%s reason=%s to=%s",
        event,
        row.kind.value,
        row.channel.value,
        row.status.value,
        twilio.reason_code(row.status_reason) or "-",
        mask_phone(row.to_number) or "none",
    )


# ---------------------------------------------------------------------------- queue


def queue_message(
    db: Session,
    customer: Customer,
    kind: MessageKind,
    body: str,
    entry_id: uuid.UUID | None = None,
    *,
    language: Language | None = None,
    settings: Settings | None = None,
) -> OutboundMessage:
    """Add one message to the outbox in the caller's transaction (no flush, no I/O).

    With Twilio real and no number on the customer, the row is ``undeliverable`` with reason
    ``no_number`` straight away. The mock phone works with or without a number.
    """
    _require_scope(db)
    channel = channel_for(settings or get_settings())
    status, reason = OutboundStatus.QUEUED, None
    if channel is MessageChannel.TWILIO and not customer.whatsapp_number:
        status, reason = OutboundStatus.UNDELIVERABLE, "no_number"
    now = utcnow()
    row = OutboundMessage(
        id=uuid.uuid4(),
        customer_id=customer.id,
        entry_id=entry_id,
        kind=kind,
        language=language or customer_language(db, customer),
        body=body,
        channel=channel,
        to_number=customer.whatsapp_number,
        status=status,
        status_reason=reason,
        attempts=0,
        created_at=now,
        updated_at=now,
    )
    db.add(row)  # shop_id comes from the session's scope
    _log(row, "queued")
    return row


# ------------------------------------------------------------------------- dispatch


def status_callback_url(settings: Settings) -> str | None:
    """Where Twilio reports delivery, or None when there is no public URL (localhost)."""
    ngrok_url = None
    if settings.public_base_url is None and settings.ngrok_authtoken is not None:
        ngrok_url = fetch_ngrok_public_url_sync(settings.ngrok_api_url, transport=NGROK_TRANSPORT)
    base, source = resolve_public_base_url(settings.public_base_url, ngrok_url)
    return None if source == "localhost" else base + TWILIO_STATUS_WEBHOOK_PATH


def _send(
    row: OutboundMessage, settings: Settings, transport: httpx.BaseTransport | None
) -> twilio.SendResult:
    if row.channel is MessageChannel.MOCK:
        return twilio.SendResult("sent")
    if not row.to_number:
        return twilio.SendResult("undeliverable", reason="no_number")
    if not detect_modes(settings).whatsapp.is_real:
        return twilio.SendResult("failed", reason="twilio_not_configured")
    return twilio.send_whatsapp(
        settings,
        row.to_number,
        row.body,
        status_callback=status_callback_url(settings),
        transport=transport if transport is not None else TWILIO_TRANSPORT,
    )


def _claim(db: Session, row: OutboundMessage, now: datetime) -> bool:
    """Take the row for one send: ``attempts`` +1, only if nobody else did. Commits."""
    result = cast(
        CursorResult[Any],
        db.execute(
            update(OutboundMessage)
            .where(
                OutboundMessage.id == row.id,
                OutboundMessage.attempts == row.attempts,
                OutboundMessage.status.in_(RETRYABLE),
            )
            .values(attempts=row.attempts + 1, updated_at=now)
            .execution_options(synchronize_session=False)
        ),
    )
    if result.rowcount != 1:
        db.rollback()
        return False
    db.commit()
    db.refresh(row)
    return True


def _apply(row: OutboundMessage, result: twilio.SendResult, now: datetime) -> None:
    if result.outcome == "sent":
        row.status, row.status_reason = OutboundStatus.SENT, result.reason
    elif result.outcome == "undeliverable":
        row.status, row.status_reason = OutboundStatus.UNDELIVERABLE, result.reason
    elif row.attempts >= MAX_ATTEMPTS:
        row.status = OutboundStatus.UNDELIVERABLE
        row.status_reason = f"retry_limit {twilio.reason_code(result.reason)}".strip()
    else:
        row.status, row.status_reason = OutboundStatus.FAILED, result.reason
    if result.sid:
        row.provider_sid = result.sid
    row.updated_at = now


def _load(db: Session, message_id: uuid.UUID) -> OutboundMessage | None:
    return db.scalars(
        select(OutboundMessage)
        .where(OutboundMessage.id == message_id)
        .execution_options(populate_existing=True)
    ).one_or_none()


def _dispatch_one(
    db: Session,
    message_id: uuid.UUID,
    settings: Settings,
    transport: httpx.BaseTransport | None,
    now: datetime,
) -> bool:
    """Claim, send and record one row. Never raises."""
    try:
        row = _load(db, message_id)
        if row is None or row.status not in RETRYABLE:
            return False
        if not _claim(db, row, now):
            return False
        result = _send(row, settings, transport)
        _apply(row, result, now)
        db.commit()
        _log(row, "dispatched")
        return row.status is OutboundStatus.SENT
    except Exception as exc:
        db.rollback()
        logger.warning("whatsapp dispatch failed: %s", type(exc).__name__)
        return False


def dispatch_queued(
    db: Session,
    *,
    settings: Settings | None = None,
    transport: httpx.BaseTransport | None = None,
    now: datetime | None = None,
) -> int:
    """Send this shop's fresh queued rows (never attempted). Call **after** the commit.

    Returns how many were sent. Never raises; failures stay in the table for the worker.
    """
    settings = settings or get_settings()
    try:
        _require_scope(db)
        ids = list(
            db.scalars(
                select(OutboundMessage.id)
                .where(
                    OutboundMessage.status == OutboundStatus.QUEUED,
                    OutboundMessage.attempts == 0,
                )
                .order_by(OutboundMessage.created_at, OutboundMessage.id)
            )
        )
    except Exception as exc:
        db.rollback()
        logger.warning("whatsapp dispatch could not list the outbox: %s", type(exc).__name__)
        return 0
    return sum(_dispatch_one(db, mid, settings, transport, now or utcnow()) for mid in ids)


# ---------------------------------------------------------------------------- worker


def retry_due(
    factory: sessionmaker[Session] | None = None,
    *,
    settings: Settings | None = None,
    transport: httpx.BaseTransport | None = None,
    now: datetime | None = None,
) -> int:
    """Worker job: retry ``queued`` and ``failed`` rows not touched for 30 s, in every shop.

    The cross-shop listing uses the ``unscoped_session`` escape hatch (worker), then each
    shop's rows are handled in a session scoped to that shop. Returns how many were sent.
    """
    settings = settings or get_settings()
    now = now or utcnow()
    cutoff = now - RETRY_AFTER
    with _unscoped_session(factory) as db:
        due = db.execute(
            select(OutboundMessage.shop_id, OutboundMessage.id)
            .where(OutboundMessage.status.in_(RETRYABLE), OutboundMessage.updated_at < cutoff)
            .order_by(OutboundMessage.created_at, OutboundMessage.id)
        ).all()
    by_shop: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for shop_id, message_id in due:
        by_shop[shop_id].append(message_id)
    sent = 0
    for shop_id, ids in by_shop.items():
        with shop_scoped_session(shop_id, factory) as db:
            for message_id in ids:
                sent += _retry_one(db, message_id, settings, transport, now)
    return sent


def _retry_one(
    db: Session,
    message_id: uuid.UUID,
    settings: Settings,
    transport: httpx.BaseTransport | None,
    now: datetime,
) -> int:
    try:
        row = _load(db, message_id)
        if row is None or row.status not in RETRYABLE:
            return 0
        if row.attempts >= MAX_ATTEMPTS:
            # A row whose last send never finished (e.g. a crash): give up honestly.
            row.status = OutboundStatus.UNDELIVERABLE
            row.status_reason = f"retry_limit {twilio.reason_code(row.status_reason)}".strip()
            row.updated_at = now
            db.commit()
            _log(row, "gave up")
            return 0
    except Exception as exc:
        db.rollback()
        logger.warning("whatsapp retry failed: %s", type(exc).__name__)
        return 0
    return int(_dispatch_one(db, message_id, settings, transport, now))


# ------------------------------------------------------------------- status callback


def apply_status_callback(
    factory: sessionmaker[Session] | None,
    message_sid: str,
    message_status: str,
    error_code: str | None,
) -> bool:
    """Update the row Twilio reports on. False when no row has this SID (ignored).

    The SID lookup crosses shops (``unscoped_session``, allowed for the Twilio webhook); the
    update runs in a session scoped to that row's shop. ``undeliverable`` is final, and a
    late ``sent`` never downgrades ``delivered``.
    """
    with _unscoped_session(factory) as db:
        hit = db.execute(
            select(OutboundMessage.shop_id, OutboundMessage.id).where(
                OutboundMessage.provider_sid == message_sid
            )
        ).first()
    if hit is None:
        return False
    shop_id, message_id = hit
    new = twilio.map_callback_status(message_status)
    if new is None:
        return True
    with shop_scoped_session(shop_id, factory) as db:
        row = _load(db, message_id)
        if row is None or row.status is OutboundStatus.UNDELIVERABLE:
            return True
        if new == "undeliverable":
            row.status = OutboundStatus.UNDELIVERABLE
            row.status_reason = (
                twilio.error_reason(error_code) if error_code else f"twilio_{message_status}"
            )
        elif new == "delivered":
            row.status, row.status_reason = OutboundStatus.DELIVERED, None
        elif row.status is not OutboundStatus.DELIVERED:
            row.status = OutboundStatus.SENT
        row.updated_at = utcnow()
        db.commit()
        _log(row, "status callback")
    return True
