"""``GET /api/dashboard``: every number of the Dashboard screen, in one read-only call.

The shop comes from the session (``TenantDb``); nothing here takes a shop id from the client.
All amounts are integer paise computed in Python from ``settle()`` (through
``app.services.reports``) and the reliability service (feature 10). The page only formats
them. See ``docs/contracts/ui_api.md`` (section A1) for the field meanings.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import TenantDb
from app.api.schemas import ReliabilityOut
from app.clock import now_utc
from app.models import EntryKind
from app.services import reports
from app.services.dates import today_ist

router = APIRouter(tags=["dashboard"])


class RemindRowOut(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    customer_area: str | None
    amount_paise: int  # unpaid on the overdue udhaar
    days_late: int
    reliability: ReliabilityOut | None


class SeriesDayOut(BaseModel):
    day: date  # IST calendar day
    udhaar_paise: int
    payment_paise: int


class ActivityOut(BaseModel):
    entry_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    kind: EntryKind
    amount_paise: int
    created_at: datetime
    confirmation: Literal["verified", "disputed"] | None
    whatsapp_status: Literal["queued", "sent", "delivered", "undeliverable", "failed"] | None


class DashboardOut(BaseModel):
    as_of: datetime  # the instant the numbers were computed (UTC)
    total_outstanding_paise: int
    collected_today_paise: int
    overdue_paise: int
    overdue_count: int
    risky_count: int
    today_entry_count: int
    remind_today: list[RemindRowOut]
    series_30d: list[SeriesDayOut]
    activity: list[ActivityOut]


def _activity(row: reports.ActivityRow) -> ActivityOut:
    return ActivityOut.model_validate(
        {
            "entry_id": row.entry_id,
            "customer_id": row.customer_id,
            "customer_name": row.customer_name,
            "kind": row.kind,
            "amount_paise": row.amount_paise,
            "created_at": row.created_at,
            "confirmation": row.confirmation,
            "whatsapp_status": row.whatsapp_status,
        }
    )


@router.get("/api/dashboard")
def get_dashboard(db: TenantDb) -> DashboardOut:
    now = now_utc()
    today = today_ist(now)
    summary = reports.daily_summary(db, today)
    overdue_paise, overdue_count = reports.overdue_totals(db, today)
    scores = reports.reliability_for_all(db, today)
    return DashboardOut(
        as_of=now,
        total_outstanding_paise=summary.total_outstanding_paise,
        collected_today_paise=summary.returned_today_paise,
        overdue_paise=overdue_paise,
        overdue_count=overdue_count,
        risky_count=reports.risky_count(scores),
        today_entry_count=reports.today_entry_count(db, today),
        remind_today=[
            RemindRowOut(
                customer_id=r.customer_id,
                customer_name=r.name,
                customer_area=r.area,
                amount_paise=r.amount_paise,
                days_late=r.days_late,
                reliability=ReliabilityOut.of(scores[r.customer_id])
                if r.customer_id in scores
                else None,
            )
            for r in reports.reminder_candidates(db, today)
        ],
        series_30d=[
            SeriesDayOut(day=d.day, udhaar_paise=d.udhaar_paise, payment_paise=d.payment_paise)
            for d in reports.daily_series(db, today)
        ],
        activity=[_activity(row) for row in reports.recent_activity(db)],
    )
