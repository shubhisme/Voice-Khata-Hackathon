"""Remembered spoken names (feature 04). Shop-scoped, and not financial.

When the shopkeeper answers "which Sharma?" with "Station Road wale", the spoken form's
normalised key ("sarma") is stored here for that customer, and from then on "Sharma ji"
goes straight to them. One key points at one customer per shop (``UNIQUE(shop_id,
alias_key)``); a later confirmation for another customer replaces the row. Aliases are not
ledger rows, so they may be replaced or deleted (the ``/customers`` page has a remove button).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, ShopScoped, UTCDateTime, str_enum_type, utcnow


class AliasSource(StrEnum):
    CLARIFICATION = "clarification"  # confirmed by answering a question in a turn
    MANUAL = "manual"  # added through the API


class CustomerAlias(ShopScoped, Base):
    __tablename__ = "customer_aliases"
    __table_args__ = (sa.UniqueConstraint("shop_id", "alias_key"),)

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # Same shop as the alias: checked by app.services.aliases (the FK alone cannot).
    customer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    # app.services.resolve.name_key of the spoken form: what lookups compare.
    alias_key: Mapped[str] = mapped_column(sa.String(100))
    # The spoken form as it was written ("Sharma ji", "शर्मा काका"), for display only.
    alias_display: Mapped[str] = mapped_column(sa.String(100))
    source: Mapped[AliasSource] = mapped_column(str_enum_type(AliasSource, "source"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
