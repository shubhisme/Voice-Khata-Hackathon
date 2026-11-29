"""``resolve_customer``: fuzzy name matching with transliteration and aliases (feature 04).

Matches spoken names against the shop's customer roster, handling:
* Transliteration across Roman/Devanagari/Gujarati scripts ("Sharma" ≈ "शर्मा" ≈ "શર્મા")
* Honorific stripping ("Sharma ji", "Sharma uncle", "शर्मा जी")
* Saved aliases (learned from clarification answers)
* Single-word matching ("Verma" matches "Anil Verma" if Verma is unique)
* Fuzzy distance (typos, minor spelling variations)

Resolution rules:
1. Exactly one confident match (confidence >= 0.85): auto-resolve.
2. Several close matches or ambiguous: ask clarification with area/balance descriptors.
3. Zero matches: outcome "not_found", nothing saved.

On a confirmed clarification, the alias is stored in the customer's ``aliases`` array.
"""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import RosterEntry, TurnContext, TurnState, dump_entries, entries_of
from app.services.customer_resolution import auto_resolve, resolve_name


def resolve_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del runtime  # roster snapshot in state is all we use
    roster = state.get("roster", [])
    entries = entries_of(state)
    not_found: list[str] = []
    
    for entry in entries:
        if entry.customer_id is not None:
            # Already resolved (e.g., from a previous turn or clarification).
            continue
        
        spoken = entry.customer_as_spoken or ""
        if not spoken or not entry.name_grounded:
            # No name provided, or the LLM invented a name not in the utterance: skip.
            entry.resolution = "not_found"
            not_found.append(spoken)
            continue
        
        candidates, canonical_spoken = resolve_name(spoken, roster)
        entry.canonical_spoken = canonical_spoken
        
        if not candidates:
            # No matches found.
            entry.resolution = "not_found"
            not_found.append(spoken)
            continue
        
        auto_id = auto_resolve(candidates)
        if auto_id is not None:
            # Exactly one confident match: use it.
            entry.customer_id = auto_id
            entry.resolution = "matched"
        else:
            # Multiple matches or low-confidence: ask for clarification.
            entry.resolution = "ambiguous"
            entry.candidate_ids = [c.customer_id for c in candidates]
    
    update: dict[str, Any] = {"entries": dump_entries(entries)}
    if not_found:
        update["outcome"] = "not_found"
        update["not_found"] = not_found
    
    return update
