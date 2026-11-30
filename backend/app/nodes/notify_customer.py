"""``notify_customer``: queue the customer's WhatsApp message for what this turn wrote.

Feature 08. Two cases, both through the shared ``app.services.notify`` path that the entries
API uses too:

* after ``persist`` saved udhaar or payments: one ``confirmation`` per entry, in the
  customer's language, with the amount, shop, date and the balance from ``settle()``;
* after a voice undo or correction: a ``correction``, only if the customer was told about the
  cancelled entry.

The messages are only **queued** here, in the turn's transaction (the outbox). If the turn
rolls back, nothing is sent. ``TurnEngine.run`` sends them after the commit. This node never
fails the turn: a composing error is logged and the entries still save.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.runtime import Runtime
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.graph.state import TurnContext, TurnState
from app.models import ENTRY_ORDER, Entry
from app.services import notify

logger = logging.getLogger("voicekhata.notify_customer")


def _entry(db: Session, entry_id: str | None) -> Entry | None:
    if not entry_id:
        return None
    return db.scalars(select(Entry).where(Entry.id == uuid.UUID(entry_id))).one_or_none()


def notify_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    db = runtime.context.db
    try:
        if state.get("outcome") == "saved":
            ids = [uuid.UUID(fact["entry_id"]) for fact in state.get("saved", [])]
            if ids:
                query = select(Entry).where(Entry.id.in_(ids)).order_by(*ENTRY_ORDER)
                notify.confirm_saved(db, list(db.scalars(query)))
        elif state.get("outcome") in ("undone", "corrected"):
            fact = state.get("reversal")
            cancelled = _entry(db, fact["reversed_entry_id"]) if fact else None
            if fact is not None and cancelled is not None:
                replacement = _entry(db, fact["replacement_entry_id"])
                notify.notify_reversal(db, cancelled, replacement, fact["balance_paise"])
    except Exception as exc:  # never fail the turn over a message
        logger.warning("notify_customer could not queue a message: %s", type(exc).__name__)
    return {}
