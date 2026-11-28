"""Customer of one shop. The first tenant-scoped table.

Feature 04 adds aliases; feature 11 adds seed customers.
"""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Language, ShopScoped, UTCDateTime, language_type, utcnow


class Customer(ShopScoped, Base):
    __tablename__ = "customers"
    __table_args__ = (
        # The same person may be a customer of two shops, so unique per shop only.
        sa.UniqueConstraint("shop_id", "whatsapp_number"),
        sa.CheckConstraint(
            "credit_limit_paise IS NULL OR credit_limit_paise >= 0",
            name="credit_limit_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(sa.String(100))
    # E.164 (``+919876543210``). Indexed alone for the inbound-WhatsApp lookup (feature 08).
    whatsapp_number: Mapped[str | None] = mapped_column(sa.String(16), index=True)
    # NULL means "use the shop's language".
    preferred_language: Mapped[Language | None] = mapped_column(language_type("preferred_language"))
    # NULL means "use the shop's default limit".
    credit_limit_paise: Mapped[int | None] = mapped_column(sa.BigInteger)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
