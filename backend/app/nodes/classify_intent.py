"""``classify_intent``: which of the SPEC.md section 5.1 intents, and which language.

Mock mode: ``app.mock.rules``. Real mode: Groq with structured output (``classify_v1``),
one retry, then the rules as the safety fallback for add/payment/balance only (SPEC.md
section 6.9). Anything else then gets the "AI unavailable" reply.
"""

from __future__ import annotations

from typing import Any, Final

from langgraph.runtime import Runtime

from app import prompts
from app.graph.state import TurnContext, TurnState
from app.mock import rules
from app.nodes.common import prompt_values, roster_names
from app.services.llm import LlmClassification, call_structured

FALLBACK_INTENTS: Final = frozenset({"add_udhaar", "record_payment", "query_balance"})


def classify_intent(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    text = state["input_text"]
    names = roster_names(state)
    llm = runtime.context.llm
    if llm is None:
        return {
            "intent": rules.classify(text, names),
            "detected_language": rules.detect_language(text),
            "extraction_source": "rules",
        }
    result = call_structured(
        llm,
        LlmClassification,
        prompts.render("classify_v1", **prompt_values(state, runtime)),
        prompts.user_message(text),
        purpose="classify",
    )
    if result is not None:
        return {
            "intent": result.intent,
            "detected_language": result.language,
            "extraction_source": "llm",
        }
    fallback = rules.classify(text, names)
    if fallback in FALLBACK_INTENTS:
        return {
            "intent": fallback,
            "detected_language": rules.detect_language(text),
            "extraction_source": "rules_fallback",
        }
    return {
        "intent": "unknown",
        "detected_language": rules.detect_language(text),
        "extraction_source": "rules_fallback",
        "outcome": "ai_unavailable",
    }
