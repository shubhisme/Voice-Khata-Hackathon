"""``extract_entries``: the list of entries in the utterance.

Mock mode (and the real-mode fallback): ``app.mock.rules.extract``, where the number parser
is the amount source.

Real mode: Groq with structured output (``extract_v3``; v1 and v2 are kept for
traceability), one retry, then the rules. Every
LLM entry is checked in code before it is used (``reconcile``):

* the amount the LLM quotes (``amount_spoken``) must occur in the utterance, the number
  parser must read it, and the parser's value must equal the LLM's ``amount_rupees``.
  Otherwise the entry carries ``amount_conflict`` and the graph asks (never picks one);
* the customer's name must occur in the utterance, or it is never matched to a customer.

The amount kept is always the parser's. Both values of a mismatch are logged, as numbers only.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from langgraph.runtime import Runtime

from app import prompts
from app.graph.state import ExtractedEntry, Item, TurnContext, TurnState, dump_entries
from app.mock import rules
from app.nodes.common import prompt_values, roster_names
from app.services.llm import LlmEntry, LlmExtraction, call_structured
from app.services.numbers import find_amount_runs, rupees_to_paise, tokenize

logger = logging.getLogger("voicekhata.extract")

# Feature 04 added new_customer (v2), feature 07 the query fields (v3). v1 and v2 stay
# unchanged, so old replies can still be traced to the prompt that produced them.
EXTRACT_PROMPT = "extract_v3"


def _keys(text: str) -> list[str]:
    return [t.key for t in tokenize(text) if t.kind in ("word", "num")]


def _occurs_in(needle: list[str], haystack: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(haystack[i : i + n] == needle for i in range(len(haystack) - n + 1))


def name_grounded(spoken: str, text: str) -> bool:
    """Every non-honorific word of ``spoken`` occurs in ``text`` (case and nukta ignored)."""
    words = [k for k in _keys(spoken) if not rules.is_honorific(k)]
    present = set(_keys(text))
    return bool(words) and all(w in present for w in words)


def parser_amount(amount_spoken: str | None, text: str) -> int | None:
    """The number parser's reading of the amount the LLM quoted, if it occurs in ``text``."""
    if not amount_spoken:
        return None
    if not _occurs_in(_keys(amount_spoken), _keys(text)):
        return None
    runs = find_amount_runs(tokenize(amount_spoken))
    return runs[0].paise if len(runs) == 1 else None


def reconcile(entry: LlmEntry, text: str) -> ExtractedEntry:
    """One LLM entry, checked against the utterance by code."""
    parsed = parser_amount(entry.amount_spoken, text)
    claimed = rupees_to_paise(entry.amount_rupees) if entry.amount_rupees else None
    conflict: list[int | None] | None = None
    amount: int | None = None
    if entry.amount_spoken is None and entry.amount_rupees is None:
        amount = None  # no amount: the graph asks
    elif parsed is not None and parsed == claimed:
        amount = parsed
    else:
        conflict = [parsed, claimed]
        logger.info("amount mismatch: parser=%s llm=%s (paise)", parsed, claimed)
    return ExtractedEntry(
        customer_as_spoken=entry.customer_as_spoken,
        amount_paise=amount,
        direction=entry.direction,
        items=[
            Item(name=i.name, qty=Decimal(i.qty) if i.qty else None, unit=i.unit or None)
            for i in entry.items
        ],
        promise_phrase=entry.promise_phrase if entry.direction == "udhaar" else None,
        note=entry.note,
        amount_conflict=conflict,
        name_grounded=name_grounded(entry.customer_as_spoken, text),
    )


def extract_entries(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    text = state["input_text"]
    source = state.get("extraction_source", "rules")
    llm = runtime.context.llm
    entries: list[ExtractedEntry] | None = None
    if source == "llm" and llm is not None:
        result = call_structured(
            llm,
            LlmExtraction,
            prompts.render(EXTRACT_PROMPT, **prompt_values(state, runtime)),
            prompts.user_message(text),
            purpose="extract",
        )
        # v2 allows an empty list (for add_customer). For an udhaar or payment it means the
        # LLM read nothing, which counts as a failure, as v1's "at least one entry" did.
        if result is not None and result.entries:
            entries = [reconcile(e, text) for e in result.entries]
        else:
            source = "rules_fallback"  # add/payment are in the fallback's scope
    if entries is None:
        entries = rules.extract(text, roster_names(state))
    update: dict[str, Any] = {"entries": dump_entries(entries), "extraction_source": source}
    if not entries or any(e.customer_as_spoken is None for e in entries):
        update["outcome"] = "no_customer"
    return update
