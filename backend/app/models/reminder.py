"""Reminders: append-only record of scheduled and sent reminder nudges.

A reminder is queued when:
1. An udhaar entry is created with a promise_date (auto-scheduled for the next day).
2. A shopkeeper manually requests a reminder ("Verma ji ko yaad dilao").

Reminders track the tone escalation (gentle → firm → final) across multiple sends
and are keyed by (entry_id, tone) to ensure idempotency.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, ShopScoped, UTCDateTime, str_enum_type, utcnow


class ReminderTone(StrEnum):
    """Escalation tones."""
    GENTLE = "gentle"
    FIRM = "firm"
    FINAL = "final"


class ReminderStatus(StrEnum):
    """Lifecycle of a reminder."""
    QUEUED = "queued"      # scheduled but not sent
    SENT = "sent"          # sent successfully
    FAILED = "failed"      # Twilio error or other transient failure
    CANCELLED = "cancelled"  # entry fully paid or undo'd


class Reminder(ShopScoped, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        sa.UniqueConstraint("entry_id", "tone", name="uq_reminders_entry_id_tone"),
        sa.CheckConstraint("seq >= 0", name="seq_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("entries.id", ondelete="CASCADE"), index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    # Escalation sequence: gentle=0, firm=1, final=2. Reminders older than current seq are skipped.
    tone: Mapped[ReminderTone] = mapped_column(str_enum_type(ReminderTone, "tone"))
    status: Mapped[ReminderStatus] = mapped_column(str_enum_type(ReminderStatus, "status"))
    # Sequence number (0, 1, 2 for gentle, firm, final).
    seq: Mapped[int] = mapped_column(sa.SmallInteger)
    # Date this reminder is due to send (Asia/Kolkata date).
    due_date: Mapped[sa.Date | None] = mapped_column(sa.Date, index=True)
    # Actual send timestamp or None.
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Draft message shown to shopkeeper before manual send.
    draft_text: Mapped[str | None] = mapped_column(sa.Text)
    # Optional reason for failure (Twilio error, LLM failure, etc.).
    failure_reason: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
