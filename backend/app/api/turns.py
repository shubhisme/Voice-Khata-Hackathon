"""``GET /api/turns``: the shop's conversation log, read only (UI redesign B-5).

One row per message the shopkeeper sent, written by ``app.graph.turn.run_turn`` for every turn
(saves, queries, clarifications, errors). History starts when this shipped: older turns were
never recorded. Runs on ``TenantDb``, so the shop comes from the session cookie and another
shop's turns are never listed. There is no write route, and the table is append-only.

Pagination: ``before`` is the ``id`` of a row from an earlier page; the next page is the rows
strictly older than it (``created_at``, ties broken by ``id``), newest first.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Final, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, not_, or_, select
from sqlalchemy.sql.elements import ColumnElement

from app.api.deps import TenantDb
from app.models import Language, Turn
from app.services.dates import IST

router = APIRouter(tags=["turns"])

DEFAULT_LIMIT: Final = 50
MAX_LIMIT: Final = 200

TurnType = Literal["udhaar", "payment", "query", "reminder", "undo", "other"]

# The one place that maps a turn's ``intent`` (app.graph.state.Intent) to a filter type.
# ``other`` is everything not listed here, including a turn that failed before it was
# classified (intent NULL), a clarification answer and a set_limit or add_customer turn.
INTENT_TYPES: Final[dict[str, frozenset[str]]] = {
    "udhaar": frozenset({"add_udhaar"}),
    "payment": frozenset({"record_payment"}),
    "query": frozenset({"query_balance", "query_list", "daily_summary"}),
    "reminder": frozenset({"send_reminder"}),
    "undo": frozenset({"undo_last", "correct_last"}),
}


def turn_type(intent: str | None) -> TurnType:
    """The filter type of a logged turn. Pure."""
    for name, intents in INTENT_TYPES.items():
        if intent in intents:
            return name  # type: ignore[return-value]  # the keys are TurnType members
    return "other"


class TurnLogOut(BaseModel):
    id: uuid.UUID
    turn_id: uuid.UUID
    source: str
    input_text: str
    reply_text: str
    reply_language: Language
    status: str
    intent: str | None
    type: TurnType
    customer_id: uuid.UUID | None
    entry_ids: list[str]
    created_at: datetime


def _type_clause(wanted: TurnType) -> ColumnElement[bool]:
    if wanted != "other":
        return Turn.intent.in_(sorted(INTENT_TYPES[wanted]))
    mapped = sorted(set().union(*INTENT_TYPES.values()))
    return or_(Turn.intent.is_(None), not_(Turn.intent.in_(mapped)))


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def ist_day_start_utc(day: date) -> datetime:
    """Midnight at the start of this Asia/Kolkata day, as a UTC instant."""
    return datetime.combine(day, time.min, tzinfo=IST).astimezone(UTC)


@router.get("/api/turns", response_model=list[TurnLogOut])
def list_turns(
    db: TenantDb,
    customer_id: uuid.UUID | None = None,
    turn_type_filter: Annotated[TurnType | None, Query(alias="type")] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    before: uuid.UUID | None = None,
) -> list[TurnLogOut]:
    """Newest first. ``date_from`` and ``date_to`` are Asia/Kolkata calendar days, both
    inclusive. ``q`` is a case-insensitive substring search over what the shopkeeper said
    (case folding is ASCII-only on SQLite, full on Postgres)."""
    stmt = select(Turn)
    if customer_id is not None:
        stmt = stmt.where(Turn.customer_id == customer_id)
    if turn_type_filter is not None:
        stmt = stmt.where(_type_clause(turn_type_filter))
    if q:
        stmt = stmt.where(Turn.input_text.ilike(f"%{_like_escape(q)}%", escape="\\"))
    if date_from is not None:
        stmt = stmt.where(Turn.created_at >= ist_day_start_utc(date_from))
    if date_to is not None:
        stmt = stmt.where(Turn.created_at < ist_day_start_utc(date_to + timedelta(days=1)))
    if before is not None:
        cursor = db.scalars(select(Turn).where(Turn.id == before)).one_or_none()
        if cursor is None:  # also the answer for another shop's row id
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="unknown cursor")
        stmt = stmt.where(
            or_(
                Turn.created_at < cursor.created_at,
                and_(Turn.created_at == cursor.created_at, Turn.id < cursor.id),
            )
        )
    stmt = stmt.order_by(Turn.created_at.desc(), Turn.id.desc()).limit(limit)
    return [
        TurnLogOut(
            id=t.id,
            turn_id=t.turn_id,
            source=t.source,
            input_text=t.input_text,
            reply_text=t.reply_text,
            reply_language=t.reply_language,
            status=t.status,
            intent=t.intent,
            type=turn_type(t.intent),
            customer_id=t.customer_id,
            entry_ids=list(t.entry_ids or []),
            created_at=t.created_at,
        )
        for t in db.scalars(stmt)
    ]
