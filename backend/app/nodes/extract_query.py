"""``extract_query``: what a question asks about (feature 07). Writes nothing.

* ``query_balance``: the customer's name as spoken. The graph then runs the **same**
  resolver and "which one?" question as for entries (``resolve_customer``,
  ``clarify_customer``); an unknown name is "not found" and is never offered as a new
  customer.
* ``query_list``: which list (``top_owed``, ``overdue`` or ``recent_paid``; default
  ``top_owed``).

Mock mode (and the real-mode fallback): ``app.mock.rules.query_name`` / ``list_kind``.
Real mode: the ``extract_v3`` prompt's ``query_customer_as_spoken`` and ``list_kind``, one
retry, then the rules. A name the LLM reports must occur in the utterance (03's grounding
rule), or it is never matched. The LLM never sees or returns a number for a query: the
answer is computed by ``app.services.reports``.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from app import prompts
from app.graph.state import ExtractedEntry, ListKind, TurnContext, TurnState, dump_entries
from app.mock import rules
from app.nodes.common import prompt_values, roster_names
from app.nodes.extract_entries import EXTRACT_PROMPT, name_grounded
from app.services.llm import LlmExtraction, call_structured

DEFAULT_LIST: ListKind = "top_owed"


def _llm_reading(state: TurnState, runtime: Runtime[TurnContext]) -> LlmExtraction | None:
    llm = runtime.context.llm
    if state.get("extraction_source") != "llm" or llm is None:
        return None
    return call_structured(
        llm,
        LlmExtraction,
        prompts.render(EXTRACT_PROMPT, **prompt_values(state, runtime)),
        prompts.user_message(state["input_text"]),
        purpose="extract_query",
    )


def _balance_target(state: TurnState, result: LlmExtraction | None) -> ExtractedEntry | None:
    text = state["input_text"]
    if result is not None:
        spoken = result.query_customer_as_spoken or (
            result.entries[0].customer_as_spoken if result.entries else None
        )
        if spoken:
            grounded = name_grounded(spoken, text)
            return ExtractedEntry(customer_as_spoken=spoken, name_grounded=grounded)
    spoken = rules.query_name(text, roster_names(state))
    return ExtractedEntry(customer_as_spoken=spoken) if spoken else None


def extract_query(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    intent = state.get("intent")
    result = _llm_reading(state, runtime)
    if intent == "query_list":
        kind = (result.list_kind if result is not None else None) or rules.list_kind(
            state["input_text"]
        )
        return {"list_kind": kind or DEFAULT_LIST}
    target = _balance_target(state, result)
    if target is None:
        return {"entries": [], "outcome": "no_customer"}
    return {"entries": dump_entries([target])}
