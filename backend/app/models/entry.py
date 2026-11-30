"""Ledger entries: append-only, shop-scoped. The contract is ``docs/contracts/ledger.md``.

* ``amount_paise`` is always positive. The sign comes from ``kind``: udhaar raises the
  balance, payment lowers it, and a reversal applies the opposite of the entry it reverses.
* Rows are never updated or deleted. Undo and correction add ``reversal`` rows (and a
  replacement row for a correction). Enforced twice: the ORM guard below, and DB triggers
  created by migration 0003.
* There are no mutable status columns. Confirmation state (feature 08) goes in its own
  append-only table.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from operator import attrgetter
from typing import Any, Protocol, cast

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, mapped_column
from sqlalchemy.sql import util as sql_util
from sqlalchemy.sql.elements import ClauseElement

from app.models.base import Base, ShopScoped, UTCDateTime, str_enum_type, utcnow


class EntryKind(StrEnum):
    UDHAAR = "udhaar"
    PAYMENT = "payment"
    REVERSAL = "reversal"


class EntrySource(StrEnum):
    TEXT = "text"
    VOICE = "voice"
    API = "api"
    SEED = "seed"


class Entry(ShopScoped, Base):
    __tablename__ = "entries"
    __table_args__ = (
        sa.CheckConstraint("amount_paise > 0", name="amount_positive"),
        sa.CheckConstraint(
            "(kind = 'reversal' AND reverses_entry_id IS NOT NULL)"
            " OR (kind <> 'reversal' AND reverses_entry_id IS NULL)",
            name="reversal_link",
        ),
        sa.CheckConstraint("seq_in_turn >= 0", name="seq_in_turn_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # Same shop as the entry: checked by app.services.ledger (the FK alone cannot).
    customer_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[EntryKind] = mapped_column(str_enum_type(EntryKind, "kind"))
    amount_paise: Mapped[int] = mapped_column(sa.BigInteger)
    # Unique: an entry is reversed at most once.
    reverses_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("entries.id", ondelete="RESTRICT"), unique=True
    )
    # Set on the new entry a correction creates; points at the entry it replaces.
    replaces_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("entries.id", ondelete="RESTRICT")
    )
    # Audit and context. raw_text is the utterance verbatim (no normalisation).
    raw_text: Mapped[str | None] = mapped_column(sa.Text)
    # A list of app.services.ledger.LineItem dicts.
    items: Mapped[list[dict[str, Any]] | None] = mapped_column(sa.JSON)
    # An Asia/Kolkata calendar date (feature 05 computes it).
    promise_date: Mapped[date | None] = mapped_column(sa.Date)
    promise_phrase: Mapped[str | None] = mapped_column(sa.Text)
    note: Mapped[str | None] = mapped_column(sa.Text)
    source: Mapped[EntrySource] = mapped_column(str_enum_type(EntrySource, "source"))
    # Groups the entries one utterance created.
    turn_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid, index=True)
    seq_in_turn: Mapped[int] = mapped_column(sa.SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


# ------------------------------------------------------------------------ order key
#
# THE ledger order, used by settlement, "last entry" and every listing. Defined once, as
# field names; the SQL and Python forms below are both derived from it.
ORDER_FIELDS = ("created_at", "seq_in_turn", "id")

ENTRY_ORDER: tuple[sa.ColumnElement[Any], ...] = tuple(
    cast(sa.ColumnElement[Any], getattr(Entry, f)) for f in ORDER_FIELDS
)
ENTRY_ORDER_DESC: tuple[sa.ColumnElement[Any], ...] = tuple(c.desc() for c in ENTRY_ORDER)


class Orderable(Protocol):
    @property
    def created_at(self) -> datetime: ...
    @property
    def seq_in_turn(self) -> int: ...
    @property
    def id(self) -> uuid.UUID: ...


_order_getter = attrgetter(*ORDER_FIELDS)


def entry_order_key(entry: Orderable) -> tuple[datetime, int, uuid.UUID]:
    """Python sort key equal to ``ORDER BY ENTRY_ORDER``."""
    return cast(tuple[datetime, int, uuid.UUID], _order_getter(entry))


# --------------------------------------------------------------- append-only (ORM)


class AppendOnlyError(RuntimeError):
    """Something tried to UPDATE or DELETE a ledger entry. A bug, not a 4xx."""


@event.listens_for(Session, "before_flush")
def _guard_entry_flush(session: Session, _flush_context: object, _instances: object) -> None:
    # Applies to every session, the unscoped escape hatch included.
    for obj in session.deleted:
        if isinstance(obj, Entry):
            raise AppendOnlyError("entries are append-only: delete is not allowed")
    for obj in session.dirty:
        if isinstance(obj, Entry) and session.is_modified(obj):
            raise AppendOnlyError("entries are append-only: update is not allowed")


@event.listens_for(Session, "do_orm_execute")
def _guard_entry_bulk(state: ORMExecuteState) -> None:
    """Bulk ``update(Entry)`` / ``delete(Entry)``, ORM or Core table form."""
    if not (state.is_update or state.is_delete):
        return
    if any(m.class_ is Entry for m in state.all_mappers):
        raise AppendOnlyError("entries are append-only: bulk UPDATE/DELETE is not allowed")
    tables = sql_util.find_tables(cast(ClauseElement, state.statement), include_crud=True)
    if Entry.__table__ in tables:
        raise AppendOnlyError("entries are append-only: bulk UPDATE/DELETE is not allowed")
