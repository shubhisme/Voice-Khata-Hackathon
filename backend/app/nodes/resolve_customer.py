"""``resolve_customer``: STUB. Feature 04 (fuzzy customer resolution) replaces this node.

Deliberately minimal and safe. A spoken name matches a customer **only** when, compared
case-insensitively in Roman script with the words ji, jee, sahab and bhai ignored:

* it equals the customer's full name ("Rakesh Sharma ji" -> Rakesh Sharma), or
* it is one word that is a word of exactly one customer's name ("Verma ji" -> Anil Verma).

Several matches -> the graph asks "which one?" with name and area. No match (including any
name in Devanagari or Gujarati script, and any name the LLM reported that is not in the
utterance) -> the reply says the customer was not found and nothing is saved. It never
creates a customer (04 does) and never attaches an entry to a guessed customer.

It only sees the roster of the turn's shop (loaded through the shop-scoped session).
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Final

from langgraph.runtime import Runtime

from app.graph.state import RosterEntry, TurnContext, TurnState, dump_entries, entries_of

IGNORED_WORDS: Final = frozenset({"ji", "jee", "sahab", "bhai"})
_ROMAN_WORD = re.compile(r"^[a-z]+$")


def _words(name: str) -> list[str] | None:
    """Lowercased words without the ignored honorifics; None if not plain Roman script."""
    words = [w for w in re.split(r"[\s.,]+", name.strip().lower()) if w]
    if not words or not all(_ROMAN_WORD.match(w) for w in words):
        return None
    return [w for w in words if w not in IGNORED_WORDS]


def stub_match(spoken: str, roster: list[RosterEntry]) -> list[str]:
    """Ids of the roster customers that ``spoken`` names, under the stub rules above."""
    words = _words(spoken)
    if not words:
        return []
    full = [c["id"] for c in roster if _words(c["name"]) == words]
    if full:
        return full
    if len(words) == 1:
        return [c["id"] for c in roster if words[0] in (_words(c["name"]) or [])]
    return []


def resolve_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del runtime  # STUB (04): the roster snapshot in the state is all it uses
    roster = state.get("roster", [])
    entries = entries_of(state)
    not_found: list[str] = []
    for entry in entries:
        if entry.customer_id is not None:
            continue
        spoken = entry.customer_as_spoken or ""
        ids = stub_match(spoken, roster) if entry.name_grounded else []
        if len(ids) == 1:
            entry.customer_id = uuid.UUID(ids[0])
            entry.resolution = "matched"
        elif ids:
            entry.resolution = "ambiguous"
            entry.candidate_ids = [uuid.UUID(i) for i in ids]
        else:
            entry.resolution = "not_found"
            not_found.append(spoken)
    update: dict[str, Any] = {"entries": dump_entries(entries)}
    if not_found:
        update["outcome"] = "not_found"
        update["not_found"] = not_found
    return update
