"""Clock utilities for testable time-dependent logic.

Production code uses `now_utc()` and `now_kolkata()` instead of calling `datetime.now()`
directly. Tests can override via FAKE_NOW env var or by injecting a clock callable.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.config import get_settings

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def now_utc() -> datetime:
    """Current UTC time, or FAKE_NOW if set for testing."""
    settings = get_settings()
    if settings.fake_now:
        return datetime.fromisoformat(settings.fake_now).astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def now_kolkata() -> datetime:
    """Current time in Asia/Kolkata, or FAKE_NOW if set for testing."""
    return now_utc().astimezone(KOLKATA_TZ)


def to_kolkata(dt: datetime) -> datetime:
    """Convert any timezone-aware datetime to Asia/Kolkata."""
    return dt.astimezone(KOLKATA_TZ)
