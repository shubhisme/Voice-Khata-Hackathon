"""``persist``: save every entry of the turn through the ledger service (feature 06).

All of a turn's entries go in **one transaction**: this node only flushes, and ``run_turn``
commits after the graph finishes, or rolls everything back. Each entry gets the turn's
``turn_id`` and ``seq_in_turn`` = its index, one shared timestamp, ``raw_text`` = the
original utterance exactly as received, and the turn's ``source``. A resumed turn still
uses its original ``turn_id``. Balances in the reply come from ``settle()`` (via
``ledger.balance_for``) after all entries are written, never from the LLM.

Feature 04 writes in the same transaction, before the entries:

* a customer for every name the shopkeeper agreed to create ("Naya customer banayein?"
  "haan"): the spoken name without honorifics, ``whatsapp_number`` NULL, and the spoken
  form as its alias. Several entries with the same new name share one customer;
* an alias for every name the shopkeeper confirmed ("which Sharma?" "Station Road wale"),
  replacing the key's previous customer if it had one (the latest confirmation wins).

The reply and cards carry the customer's area whenever another customer of the shop shares
a word of the name, so a remembered "Sharma ji" always shows which Sharma it went to.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.runtime import Runtime
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.graph.state import (
    CreatedFact,
    ExtractedEntry,
    SavedFact,
    TurnContext,
    TurnState,
    entries_of,
)
from app.models import AliasSource, Customer, Entry, EntrySource
from app.services import aliases, ledger
from app.services.ledger import LedgerError, LineItem
from app.services.resolve import shares_name_word

logger = logging.getLogger("voicekhata.persist")


def _customers_and_aliases(db: Session, entries: list[ExtractedEntry]) -> list[CreatedFact]:
    """Create the confirmed new customers and remember the confirmed aliases."""
    created: dict[str, uuid.UUID] = {}
    facts: list[CreatedFact] = []
    for entry in entries:
        spoken = entry.customer_as_spoken or ""
        if entry.resolution == "new" and entry.customer_id is None:
            key = entry.normalized_key or spoken
            if key not in created:
                # No shop_id: the tenancy guard fills it from the session's scope.
                customer = Customer(name=(entry.new_customer_name or spoken)[:100])
                db.add(customer)
                db.flush()
                created[key] = customer.id
                aliases.remember(db, customer.id, spoken, AliasSource.CLARIFICATION)
                logger.info("customer created from a turn: id=%s number=none", customer.id)
                facts.append(
                    CreatedFact(
                        customer_id=str(customer.id),
                        customer_name=customer.name,
                        customer_area=None,
                        has_whatsapp=False,
                        number_masked=None,
                    )
                )
            entry.customer_id = created[key]
        elif entry.remember_alias and entry.customer_id is not None:
            aliases.remember(db, entry.customer_id, spoken, AliasSource.CLARIFICATION)
    return facts


def persist(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    db = runtime.context.db
    turn_id = uuid.UUID(state["turn_id"])
    source = EntrySource(state["source"])
    at = runtime.context.now()
    written: list[tuple[Entry, str]] = []
    entries = entries_of(state)
    try:
        created = _customers_and_aliases(db, entries)
        for seq, entry in enumerate(entries):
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

    roster = aliases.roster(db)  # includes the customers created above
    by_id = {c.id: c for c in roster}
    balances: dict[str, int] = {}
    saved: list[SavedFact] = []
    for row, customer_id in written:
        if customer_id not in balances:
            balances[customer_id] = ledger.balance_for(db, row.customer_id).balance_paise
        saved.append(
            SavedFact(
                entry_id=str(row.id),
                customer_id=customer_id,
                customer_name=by_id[customer_id].name if customer_id in by_id else "",
                customer_area=(
                    by_id[customer_id].area
                    if customer_id in by_id and shares_name_word(customer_id, roster)
                    else None
                ),
                kind=row.kind.value,
                amount_paise=row.amount_paise,
                balance_paise=balances[customer_id],
                items=list(row.items or []),
                promise_phrase=row.promise_phrase,
                promise_date=row.promise_date.isoformat() if row.promise_date else None,
            )
        )
    return {"outcome": "saved", "saved": saved, "created": created}
