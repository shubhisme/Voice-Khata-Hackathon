"""``resolve_customer``: which customer each entry is for (feature 04).

Loads the shop's roster and aliases through the shop-scoped session and calls the pure
resolver (``app.services.resolve``) for every entry that has no customer yet:

* ``match``: the entry gets the customer;
* ``ambiguous``: the graph asks "which one?" (``clarify_customer``), with descriptors;
* ``unknown``: the graph asks "Naya customer banayein?" (``clarify_new_customer``);
* a name the LLM reported that does not occur in the utterance (03's grounding rule), or a
  name with nothing left after honorifics are removed, is ``not_found``: nothing is saved,
  nothing is created, and nobody is guessed.

It never attaches an entry to a guessed customer, and only ever sees the turn's own shop.
Logs carry the kind of result and the rule, never the name.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import TurnContext, TurnState, dump_entries, entries_of
from app.services import aliases
from app.services.resolve import display_name, resolve

logger = logging.getLogger("voicekhata.resolve")


def resolve_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    db = runtime.context.db
    roster = aliases.roster(db)
    known = aliases.alias_rows(db)
    entries = entries_of(state)
    not_found: list[str] = []
    for entry in entries:
        if entry.customer_id is not None or entry.resolution is not None:
            continue  # already resolved, or waiting for an answer
        spoken = entry.customer_as_spoken or ""
        if not entry.name_grounded:
            entry.resolution = "not_found"
            not_found.append(spoken)
            continue
        result = resolve(spoken, roster, known)
        entry.normalized_key = result.normalized_key
        logger.info(
            "resolved: kind=%s rule=%s candidates=%d",
            result.kind,
            result.rule,
            len(result.candidates),
        )
        if not result.normalized_key:
            entry.resolution = "not_found"
            not_found.append(spoken)
        elif result.kind == "match" and result.customer_id is not None:
            entry.customer_id = uuid.UUID(result.customer_id)
            entry.resolution = "matched"
        elif result.kind == "ambiguous":
            entry.resolution = "ambiguous"
            entry.candidate_ids = [uuid.UUID(c.customer_id) for c in result.candidates]
        else:
            entry.resolution = "unknown"
            entry.new_customer_name = display_name(spoken)
    update: dict[str, Any] = {"entries": dump_entries(entries)}
    if not_found:
        update["outcome"] = "not_found"
        update["not_found"] = not_found
    return update
