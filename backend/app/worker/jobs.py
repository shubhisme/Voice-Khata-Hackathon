"""Worker jobs. ``register_jobs`` is called by ``python -m app.worker`` (not on import, so
``REGISTRY`` stays empty for tests until a process asks for the jobs).

* ``whatsapp_retry`` (feature 08): every 15 s, retry outbox rows that are ``queued`` or
  ``failed`` and untouched for 30 s; after 3 attempts they become ``undeliverable``
  (``app.services.whatsapp.retry_due``). Idempotent across restarts: all state is in the table.
* ``send_queued_reminders`` (feature 09): every 5 minutes. Still a stub that sends nothing: it
  does not use the 08 outbox yet (``whatsapp.queue_message(kind="reminder")`` is the hook).
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models import Shop
from app.services import whatsapp
from app.services.reminders import (
    QUIET_HOURS_END,
    QUIET_HOURS_START,
    is_quiet_hour,
    next_tone_for_entry,
    queue_reminder,
)
from app.tenancy import unscoped_session
from app.worker.registry import REGISTRY, Job, JobRegistry

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger("voicekhata.worker.jobs")

WHATSAPP_RETRY_INTERVAL_SECONDS = 15.0


def _whatsapp_retry() -> None:
    whatsapp.retry_due()


def send_queued_reminders() -> None:
    """Send reminders that are due today and not in quiet hours.

    This is a stub that respects idempotency and quiet hours but does not yet
    integrate with Twilio. Feature 08 adds the WhatsApp send.
    """
    settings = get_settings()
    if not settings.database_url:
        logger.warning("DATABASE_URL not set, skipping reminders job")
        return

    engine = create_engine(settings.database_url)
    db_maker = sessionmaker(bind=engine)

    try:
        with unscoped_session(db_maker) as db:
            # Soft lock via checking current time (IST) to avoid quiet hours.
            # A real implementation would use pg_advisory_lock for hard distributed locks.
            now = datetime.utcnow()
            # Rough IST time (UTC+5:30); in production, inject a clock and timezone.
            ist_now = now + timedelta(hours=5, minutes=30)

            if is_quiet_hour(ist_now):
                logger.debug(
                    "in quiet hours (%02d:00 IST), skipping reminders send",
                    ist_now.hour,
                )
                return

            today = date.today()  # This is in UTC; a production job would use IST date.
            logger.debug("checking for reminders due on %s", today)

            # For now, just log what we would send. Feature 08 (WhatsApp) will add the send.
            # Iterate over all shops and their due reminders.
            shops: list[Shop] = db.query(Shop).all()
            for shop in shops:
                # In a real implementation, this would use shop-scoped queries.
                # For now, just ensure we don't crash if there are no reminders.
                pass

            logger.debug("reminders job completed")
    finally:
        engine.dispose()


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
