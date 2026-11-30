"""Worker jobs. ``register_jobs`` is called by ``python -m app.worker`` (not on import, so
``REGISTRY`` stays empty for tests until a process asks for the jobs).

* ``whatsapp_retry`` (feature 08): every 15 s, retry outbox rows that are ``queued`` or
  ``failed`` and untouched for 30 s; after 3 attempts they become ``undeliverable``
  (``app.services.whatsapp.retry_due``). Idempotent across restarts: all state is in the table.
* ``send_queued_reminders`` (features 09 + 15): every 5 minutes, outside quiet hours (IST).
  Drafts each due reminder in the customer's language, checks the banned-phrase filter, queues
  it in the 08 outbox (``kind=reminder``), marks it ``sent``, schedules the next tone, commits,
  then dispatches. A second run sends nothing twice: ``sent`` is the guard.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.config import Settings
from app.models import (
    Customer,
    Entry,
    MessageKind,
    Reminder,
    ReminderStatus,
    ReminderTone,
    Shop,
    utcnow,
)
from app.services import ledger, whatsapp
from app.services.dates import IST, today_ist
from app.services.reminders import (
    DAYS_AFTER_FIRM,
    DAYS_AFTER_GENTLE,
    contains_banned,
    draft_reminder_message,
    is_quiet_hour,
    next_tone_for_entry,
    queue_reminder,
)
from app.services.settlement import Settlement
from app.services.upi_pay import UPIPayLink
from app.tenancy import shop_scoped_session, unscoped_session
from app.worker.registry import REGISTRY, Job, JobRegistry

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger("voicekhata.worker.jobs")

WHATSAPP_RETRY_INTERVAL_SECONDS = 15.0


def _whatsapp_retry() -> None:
    whatsapp.retry_due()


def _list_due(
    factory: sessionmaker[Session] | None, today: date
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Due, still-queued reminder ids per shop (the one cross-shop read: worker escape hatch)."""
    with unscoped_session(factory) as db:
        rows = db.execute(
            select(Reminder.shop_id, Reminder.id)
            .where(Reminder.status == ReminderStatus.QUEUED, Reminder.due_date <= today)
            .order_by(Reminder.due_date, Reminder.seq, Reminder.id)
        ).all()
    by_shop: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for shop_id, reminder_id in rows:
        by_shop[shop_id].append(reminder_id)
    return by_shop


def _amount_and_link(shop: Shop, customer: Customer, outstanding_paise: int) -> str | None:
    if not shop.upi_id:
        return None
    link = UPIPayLink(str(shop.id), str(customer.id), outstanding_paise, signature="")
    return link.upi_string(shop.upi_id)


def _send_one(
    db: Session,
    reminder_id: uuid.UUID,
    today: date,
    settlements: dict[uuid.UUID, Settlement],
    settings: Settings | None,
) -> str:
    """Handle one due reminder in the shop's scoped session; returns the outcome. Queues the
    outbox row and flips the reminder in the same transaction; the caller commits."""
    reminder = db.scalars(
        select(Reminder)
        .where(Reminder.id == reminder_id)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if reminder is None or reminder.status is not ReminderStatus.QUEUED:
        return "skipped"
    entry = db.scalars(select(Entry).where(Entry.id == reminder.entry_id)).one()
    customer = db.scalars(select(Customer).where(Customer.id == reminder.customer_id)).one()
    result = settlements.get(customer.id)
    if result is None:
        result = settlements[customer.id] = ledger.balance_for(db, customer.id)
    if entry.id not in {row.entry_id for row in result.open_udhaar}:
        reminder.status, reminder.failure_reason = ReminderStatus.CANCELLED, "entry_closed"
        return "cancelled"
    shop = whatsapp.scoped_shop(db)
    language = whatsapp.customer_language(db, customer)
    body = draft_reminder_message(
        reminder,
        customer,
        entry,
        result.outstanding_paise,
        shop.preferred_language,
        _amount_and_link(shop, customer, result.outstanding_paise),
    )
    if contains_banned(body, language):
        reminder.status, reminder.failure_reason = ReminderStatus.FAILED, "banned_phrase"
        return "banned_phrase"
    whatsapp.queue_message(
        db, customer, MessageKind.REMINDER, body, entry.id, language=language, settings=settings
    )
    reminder.status = ReminderStatus.SENT
    reminder.sent_at = utcnow()
    reminder.draft_text = body
    db.flush()
    _queue_next_tone(db, entry, reminder, today)
    return "sent"


def _queue_next_tone(db: Session, entry: Entry, sent: Reminder, today: date) -> None:
    """Escalate: gentle -> firm after 3 days, firm -> final after 7, then stop."""
    tone = next_tone_for_entry(db, entry.id)
    if tone is None:
        return
    days = DAYS_AFTER_GENTLE if sent.tone is ReminderTone.GENTLE else DAYS_AFTER_FIRM
    queue_reminder(db, entry, tone, due_date=today + timedelta(days=days))


def _send_for_shop(
    factory: sessionmaker[Session] | None,
    shop_id: uuid.UUID,
    ids: list[uuid.UUID],
    today: date,
    settings: Settings | None,
) -> int:
    sent = 0
    settlements: dict[uuid.UUID, Settlement] = {}
    with shop_scoped_session(shop_id, factory) as db:
        for reminder_id in ids:
            try:
                outcome = _send_one(db, reminder_id, today, settlements, settings)
                db.commit()
            except Exception as exc:  # one bad reminder never stops the others
                db.rollback()
                outcome = f"error {type(exc).__name__}"
            sent += outcome == "sent"
            logger.info("reminder %s shop=%s outcome=%s", reminder_id, shop_id, outcome)
        # After the commit: the send never runs inside the ledger transaction, and a failure
        # stays in the outbox (retries, then undeliverable); the reminder row is not touched.
        whatsapp.dispatch_queued(db, settings=settings)
    return sent


def send_queued_reminders(
    factory: sessionmaker[Session] | None = None,
    *,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> int:
    """Send the reminders that are due (``due_date`` <= today IST), in every shop, through the
    WhatsApp outbox. Silent from 21:00 to 08:00 IST. Idempotent: ``sent`` is the guard.
    Returns how many were queued for sending."""
    now_utc = now or utcnow()
    if is_quiet_hour(now_utc.astimezone(IST)):
        logger.debug("quiet hours, no reminders sent")
        return 0
    today = today_ist(now_utc)
    sent = 0
    for shop_id, ids in _list_due(factory, today).items():
        sent += _send_for_shop(factory, shop_id, ids, today, settings)
    return sent


def register_jobs(registry: JobRegistry = REGISTRY) -> None:
    """Register all worker jobs. Called at worker startup."""
    registry.register(Job("whatsapp_retry", WHATSAPP_RETRY_INTERVAL_SECONDS, _whatsapp_retry))
    # Reminder job runs every 5 minutes (300 seconds).
    registry.register(
        Job(
            name="send_queued_reminders",
            interval_seconds=300,
            func=send_queued_reminders,
        )
    )
    logger.info("registered %d job(s)", len(registry.jobs()))
