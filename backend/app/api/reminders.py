"""``GET /api/reminders``: the shop's reminder history, read only (UI redesign B-6).

Runs on ``TenantDb``, so the shop comes from the session cookie and another shop's reminders
are never listed. Statuses are reported exactly as stored (``queued``, ``sent``, ``failed``,
``cancelled``); nothing here invents a ``sent``. There is no write route.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import TenantDb
from app.models import Reminder

router = APIRouter(tags=["reminders"])

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class ReminderOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    entry_id: uuid.UUID
    tone: str
    status: str
    due_date: date | None
    sent_at: datetime | None
    failure_reason: str | None


@router.get("/api/reminders", response_model=list[ReminderOut])
def list_reminders(
    db: TenantDb,
    customer_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> list[ReminderOut]:
    """Newest first. ``customer_id`` narrows to one customer (of this shop only)."""
    stmt = select(Reminder)
    if customer_id is not None:
        stmt = stmt.where(Reminder.customer_id == customer_id)
    stmt = stmt.order_by(Reminder.created_at.desc(), Reminder.id.desc()).limit(limit)
    return [
        ReminderOut(
            id=r.id,
            customer_id=r.customer_id,
            entry_id=r.entry_id,
            tone=r.tone.value,
            status=r.status.value,
            due_date=r.due_date,  # type: ignore[arg-type]  # mapped as sa.Date, holds a date
            sent_at=r.sent_at,
            failure_reason=r.failure_reason,
        )
        for r in db.scalars(stmt)
    ]
