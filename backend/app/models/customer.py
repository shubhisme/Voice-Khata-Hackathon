"""Customer of one shop. The first tenant-scoped table.

Feature 04 adds aliases; feature 11 added ``area`` and ``seed_key`` and seeds customers.
"""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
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
        # The seed's idempotency key. A unique index rather than a constraint, so migration
        # 0004 can add it on SQLite without rebuilding the table. NULLs never collide.
        sa.Index("uq_customers_shop_id_seed_key", "shop_id", "seed_key", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(sa.String(100))
    # A short locality ("Station Road", "Gali No. 3"). Feature 04 asks "which Sharma?" with it.
    area: Mapped[str | None] = mapped_column(sa.String(60))
    # E.164 (``+919876543210``). Indexed alone for the inbound-WhatsApp lookup (feature 08).
    whatsapp_number: Mapped[str | None] = mapped_column(sa.String(16), index=True)
    # NULL means "use the shop's language".
    preferred_language: Mapped[Language | None] = mapped_column(language_type("preferred_language"))
    # NULL means "use the shop's default limit".
    credit_limit_paise: Mapped[int | None] = mapped_column(sa.BigInteger)
    # JSON array of confirmed alternative names (feature 04 learns them from clarifications).
    # NULL treated as empty list. JSONB on Postgres (GIN indexed), JSON text on SQLite.
    aliases: Mapped[list[str] | None] = mapped_column(
        postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")
    )
    # Set only by the demo seed (feature 11) so re-runs never duplicate a customer, even one
    # the shop renamed. Real customers leave it NULL. Never exposed to clients.
    seed_key: Mapped[str | None] = mapped_column(sa.String(40))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
