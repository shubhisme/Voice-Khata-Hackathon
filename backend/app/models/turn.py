"""The conversation log: one append-only, shop-scoped row per message the shopkeeper sent.

``turns`` records what the shopkeeper typed or said (``input_text``), what the app answered
(``reply_text``) and how the turn ended (``status``, ``intent``), for every turn: saves,
queries, clarifications and errors. It is not a financial table (the ledger is ``entries``);
it only makes the history searchable (``GET /api/turns``).

* Written by ``app.graph.turn.run_turn`` in its own session and commit, so a logging failure
  can never fail or change the turn.
* Append-only: an ORM guard below refuses UPDATE and DELETE, like ``entry_confirmations``.
* ``input_text`` is the shopkeeper's own words. It is stored for them to read back, and is
  never written to a log line.
* A turn that paused for a question and then resumed has two rows with the same ``turn_id``
  (one per message).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import cast

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, mapped_column
from sqlalchemy.sql import util as sql_util
from sqlalchemy.sql.elements import ClauseElement

from app.models.base import Base, Language, ShopScoped, UTCDateTime, language_type, utcnow
from app.models.entry import AppendOnlyError

TURN_SOURCES = ("text", "voice")
TURN_STATUSES = ("stub", "ok", "clarify", "error")


def _in(column: str, values: tuple[str, ...]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{v}'" for v in values))


class Turn(ShopScoped, Base):
    __tablename__ = "turns"
    __table_args__ = (
        sa.CheckConstraint(_in("source", TURN_SOURCES), name="source"),
        sa.CheckConstraint(_in("status", TURN_STATUSES), name="status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # The graph's turn id (``TurnReply.turn_id``). Not unique: a resumed question reuses it.
    turn_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, index=True)
    source: Mapped[str] = mapped_column(sa.String(8))
    input_text: Mapped[str] = mapped_column(sa.Text)
    reply_text: Mapped[str] = mapped_column(sa.Text)
    reply_language: Mapped[Language] = mapped_column(language_type("reply_language"))
    status: Mapped[str] = mapped_column(sa.String(8))
    # The intent the graph classified (``app.graph.state.Intent``); NULL when the turn failed
    # before it was classified.
    intent: Mapped[str | None] = mapped_column(sa.String(32))
    # The customer the turn was about, when a card names one.
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    # Ledger entries the turn wrote (saved entries, a reversal and its replacement), as
    # strings in a JSON list. No foreign key: this is a log, not a relation.
    entry_ids: Mapped[list[str]] = mapped_column(sa.JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


# ------------------------------------------------------------- append-only guard


@event.listens_for(Session, "before_flush")
def _guard_turn_flush(session: Session, _flush_context: object, _instances: object) -> None:
    for obj in session.deleted:
        if isinstance(obj, Turn):
            raise AppendOnlyError("turns are append-only: delete is not allowed")
    for obj in session.dirty:
        if isinstance(obj, Turn) and session.is_modified(obj):
            raise AppendOnlyError("turns are append-only: update is not allowed")


@event.listens_for(Session, "do_orm_execute")
def _guard_turn_bulk(state: ORMExecuteState) -> None:
    if not (state.is_update or state.is_delete):
        return
    if any(m.class_ is Turn for m in state.all_mappers):
        raise AppendOnlyError("turns are append-only")
    tables = sql_util.find_tables(cast(ClauseElement, state.statement), include_crud=True)
    if Turn.__table__ in tables:
        raise AppendOnlyError("turns are append-only")
