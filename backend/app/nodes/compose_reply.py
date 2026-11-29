"""``compose_reply``: the reply text and cards, from structured facts only.

Deterministic templates from ``app.messages`` (unreviewed drafts in four languages), filled
with the customer's name (and area, when another customer shares a word of the name), the
entry kind, the amount and the balance from ``settle()``. No LLM here; LLM-phrased replies
are feature 13.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Final

from langgraph.runtime import Runtime

from app import messages
from app.graph.state import (
    NOT_YET_INTENTS,
    CreatedFact,
    ReversalFact,
    SavedFact,
    TurnContext,
    TurnState,
)
from app.graph.turn import CustomerCreatedCard, EntryReversedCard, EntrySavedCard, UndoAction
from app.models import Language
from app.services.dates import format_promise_date
from app.services.numbers import format_inr

INTENT_LABELS: Final = {
    "query_balance": messages.INTENT_QUERY_BALANCE,
    "query_list": messages.INTENT_QUERY_LIST,
    "daily_summary": messages.INTENT_DAILY_SUMMARY,
    "send_reminder": messages.INTENT_SEND_REMINDER,
    "set_limit": messages.INTENT_SET_LIMIT,
    "add_customer": messages.INTENT_ADD_CUSTOMER,
}
SIMPLE: Final = {
    "unknown": messages.UNKNOWN_REPLY,
    "ai_unavailable": messages.AI_UNAVAILABLE,
    "no_customer": messages.NO_CUSTOMER,
    "nothing_to_undo": messages.NOTHING_TO_UNDO,
    "invalid_amount": messages.INVALID_AMOUNT,
    "cancelled": messages.CANCELLED,
    "no_pending": messages.NO_PENDING,
    "save_failed": messages.SAVE_FAILED,
    "add_customer_no_name": messages.ADD_CUSTOMER_NO_NAME,
}


def display(name: str, area: str | None) -> str:
    """ "Rakesh Sharma (Station Road)" when the area is set, else just the name."""
    return f"{name} ({area})" if area else name


def balance_sentence(language: Language, balance_paise: int) -> str:
    if balance_paise > 0:
        return messages.message(messages.BALANCE_DUE, language, balance=format_inr(balance_paise))
    if balance_paise < 0:
        return messages.message(
            messages.BALANCE_ADVANCE, language, balance=format_inr(-balance_paise)
        )
    return messages.message(messages.BALANCE_CLEAR, language)


def _promise_text(language: Language, fact: SavedFact) -> str:
    phrase = fact["promise_phrase"] or ""
    iso = fact.get("promise_date")
    if iso:
        day = format_promise_date(date.fromisoformat(iso))
        return messages.message(messages.PROMISE_NOTED, language, phrase=phrase, date=day)
    return messages.message(messages.PROMISE_NO_DATE, language, phrase=phrase)


def _saved_text(language: Language, saved: list[SavedFact]) -> str:
    lines: list[str] = []
    last_index = {fact["customer_id"]: n for n, fact in enumerate(saved)}
    for n, fact in enumerate(saved):
        code = messages.SAVED_PAYMENT if fact["kind"] == "payment" else messages.SAVED_UDHAAR
        name = display(fact["customer_name"], fact.get("customer_area"))
        line = messages.message(code, language, name=name, amount=format_inr(fact["amount_paise"]))
        if fact["promise_phrase"]:
            line += " " + _promise_text(language, fact)
        if last_index[fact["customer_id"]] == n:  # the balance once, after their last entry
            line += " " + balance_sentence(language, fact["balance_paise"])
        lines.append(line)
    return "\n".join(lines)


def _promise_date(fact: SavedFact) -> date | None:
    iso = fact.get("promise_date")
    return date.fromisoformat(iso) if iso else None


def _saved_cards(saved: list[SavedFact]) -> list[dict[str, Any]]:
    return [
        EntrySavedCard.model_validate(
            {
                "entry_id": fact["entry_id"],
                "customer_id": fact["customer_id"],
                "customer_name": fact["customer_name"],
                "kind": fact["kind"],
                "amount_paise": fact["amount_paise"],
                "balance_paise": fact["balance_paise"],
                "items": fact["items"],
                "promise_phrase": fact["promise_phrase"],
                "promise_date": fact.get("promise_date"),
                "promise_date_display": (
                    format_promise_date(day) if (day := _promise_date(fact)) else None
                ),
                "undo": UndoAction(path=f"/api/entries/{fact['entry_id']}/reverse"),
                "customer_area": fact.get("customer_area"),
            }
        ).model_dump(mode="json")
        for fact in saved
    ]


def _created_text(language: Language, created: list[CreatedFact]) -> str:
    lines = []
    for fact in created:
        line = messages.message(
            messages.CUSTOMER_CREATED,
            language,
            name=display(fact["customer_name"], fact["customer_area"]),
        )
        if fact["number_masked"]:
            note = messages.message(
                messages.CUSTOMER_NUMBER_SAVED, language, number=fact["number_masked"]
            )
        else:
            note = messages.message(messages.CUSTOMER_NUMBER_LATER, language)
        lines.append(f"{line} {note}")
    return "\n".join(lines)


def _created_cards(created: list[CreatedFact]) -> list[dict[str, Any]]:
    return [
        CustomerCreatedCard.model_validate(
            {
                "customer_id": fact["customer_id"],
                "customer_name": fact["customer_name"],
                "customer_area": fact["customer_area"],
                "has_whatsapp": fact["has_whatsapp"],
            }
        ).model_dump(mode="json")
        for fact in created
    ]


def _reversal_text(language: Language, fact: ReversalFact) -> str:
    if fact["replacement_amount_paise"] is not None:
        text = messages.message(
            messages.CORRECTED,
            language,
            name=fact["customer_name"],
            old=format_inr(fact["amount_paise"]),
            new=format_inr(fact["replacement_amount_paise"]),
        )
    else:
        kind_code = messages.KIND_PAYMENT if fact["kind"] == "payment" else messages.KIND_UDHAAR
        text = messages.message(
            messages.UNDONE,
            language,
            name=fact["customer_name"],
            amount=format_inr(fact["amount_paise"]),
            kind=messages.message(kind_code, language),
        )
    return text + " " + balance_sentence(language, fact["balance_paise"])


def _reversal_card(fact: ReversalFact) -> dict[str, Any]:
    return EntryReversedCard.model_validate(
        {
            "reversal_entry_id": fact["reversal_id"],
            "reversed_entry_id": fact["reversed_entry_id"],
            "customer_id": fact["customer_id"],
            "customer_name": fact["customer_name"],
            "kind": fact["kind"],
            "amount_paise": fact["amount_paise"],
            "replacement_entry_id": fact["replacement_entry_id"],
            "replacement_amount_paise": fact["replacement_amount_paise"],
            "balance_paise": fact["balance_paise"],
        }
    ).model_dump(mode="json")


def compose(state: TurnState) -> tuple[str, list[dict[str, Any]]]:
    """``(reply_text, cards)`` for a finished turn. Pure: reads only the state."""
    language = Language(state["shop_language"])
    outcome = state.get("outcome")
    intent = state.get("intent", "unknown")
    if outcome is None:
        if intent in NOT_YET_INTENTS:
            outcome = "not_yet"
        elif intent == "clarification_answer":
            outcome = "no_pending"
        else:
            outcome = "unknown"

    created = state.get("created", [])
    if outcome == "saved":
        saved = state.get("saved", [])
        text = _saved_text(language, saved)
        if created:
            text = _created_text(language, created) + "\n" + text
        return text, _created_cards(created) + _saved_cards(saved)
    if outcome == "customer_created":
        return _created_text(language, created), _created_cards(created)
    if outcome == "number_taken":
        name = state.get("taken_by") or ""
        return messages.message(messages.NUMBER_TAKEN, language, name=name), []
    reversal = state.get("reversal")
    if outcome in ("undone", "corrected") and reversal is not None:
        return _reversal_text(language, reversal), [_reversal_card(reversal)]
    if outcome == "not_yet":
        label = messages.message(INTENT_LABELS[intent], language)
        text = messages.message(
            messages.NOT_YET, language, action=label, step=NOT_YET_INTENTS[intent]
        )
        return text, []
    if outcome == "not_found":
        names = ", ".join(state.get("not_found", []))
        return messages.message(messages.CUSTOMER_NOT_FOUND, language, names=names), []
    if outcome == "correct_same":
        amount = format_inr(state.get("same_amount_paise") or 0)
        return messages.message(messages.CORRECT_SAME, language, amount=amount), []
    return messages.message(SIMPLE.get(outcome, messages.UNKNOWN_REPLY), language), []


def compose_reply(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del runtime
    text, cards = compose(state)
    return {"reply_text": text, "cards": cards}
