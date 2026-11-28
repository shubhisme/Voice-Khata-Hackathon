"""Shop (tenant): one kirana with a single owner login."""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SHOP_TIMEZONE, Base, Language, UTCDateTime, language_type, utcnow


class Shop(Base):
    __tablename__ = "shops"
    __table_args__ = (
        sa.CheckConstraint(
            "default_credit_limit_paise >= 0", name="default_credit_limit_nonnegative"
        ),
        sa.CheckConstraint(f"timezone = '{SHOP_TIMEZONE}'", name="timezone_fixed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # Login. Stored lowercased and trimmed (app.validation.normalize_email).
    email: Mapped[str] = mapped_column(sa.String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(sa.String(255))
    # Profile
    name: Mapped[str] = mapped_column(sa.String(100))
    owner_name: Mapped[str] = mapped_column(sa.String(100))
    preferred_language: Mapped[Language] = mapped_column(language_type("preferred_language"))
    upi_id: Mapped[str | None] = mapped_column(sa.String(255))
    default_credit_limit_paise: Mapped[int] = mapped_column(sa.BigInteger, default=0)
    # Fixed; a CHECK constraint enforces it and no API route can change it.
    timezone: Mapped[str] = mapped_column(sa.String(64), default=SHOP_TIMEZONE)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
