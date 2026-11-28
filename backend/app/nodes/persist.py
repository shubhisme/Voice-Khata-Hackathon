"""``persist``: save every entry of the turn through the ledger service (feature 06).

All of a turn's entries go in **one transaction**: this node only flushes, and ``run_turn``
commits after the graph finishes, or rolls everything back. Each entry gets the turn's
``turn_id`` and ``seq_in_turn`` = its index, one shared timestamp, ``raw_text`` = the
original utterance exactly as received, and the turn's ``source``. A resumed turn still
uses its original ``turn_id``. Balances in the reply come from ``settle()`` (via
``ledger.balance_for``) after all entries are written, never from the LLM.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.runtime import Runtime
from pydantic import ValidationError

from app.graph.state import SavedFact, TurnContext, TurnState, entries_of
from app.models import Entry, EntrySource
from app.services import ledger
from app.services.ledger import LedgerError, LineItem

logger = logging.getLogger("voicekhata.persist")


def persist(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    db = runtime.context.db
    names = {c["id"]: c["name"] for c in state.get("roster", [])}
    turn_id = uuid.UUID(state["turn_id"])
    source = EntrySource(state["source"])
    at = runtime.context.now()
    written: list[tuple[Entry, str]] = []
    try:
        for seq, entry in enumerate(entries_of(state)):
            assert entry.customer_id is not None  # noqa: S101 - the router guarantees it
            assert entry.amount_paise is not None  # noqa: S101
            items = [LineItem.model_validate(i.model_dump()) for i in entry.items] or None
            if entry.direction == "payment":
                result = ledger.record_payment(
                    db,
                    entry.customer_id,
                    entry.amount_paise,
                    items=items,
                    raw_text=state["input_text"],
                    note=entry.note,
                    source=source,
                    turn_id=turn_id,
                    seq_in_turn=seq,
                    created_at=at,
                )
            else:
                result = ledger.record_udhaar(
                    db,
                    entry.customer_id,
                    entry.amount_paise,
                    items=items,
                    promise_date=entry.promise_date,
                    promise_phrase=entry.promise_phrase,
                    raw_text=state["input_text"],
                    note=entry.note,
                    source=source,
                    turn_id=turn_id,
                    seq_in_turn=seq,
                    created_at=at,
                )
            written.append((result.created[0], str(entry.customer_id)))
    except (LedgerError, ValidationError) as exc:
        logger.warning("persist failed, turn rolled back: %s", type(exc).__name__)
        return {"outcome": "save_failed", "saved": []}

    balances: dict[str, int] = {}
    saved: list[SavedFact] = []
    for row, customer_id in written:
        if customer_id not in balances:
            balances[customer_id] = ledger.balance_for(db, row.customer_id).balance_paise
        saved.append(
            SavedFact(
                entry_id=str(row.id),
                customer_id=customer_id,
                customer_name=names.get(customer_id, ""),
                kind=row.kind.value,
                amount_paise=row.amount_paise,
                balance_paise=balances[customer_id],
                items=list(row.items or []),
                promise_phrase=row.promise_phrase,
            )
        )
    return {"outcome": "saved", "saved": saved}
