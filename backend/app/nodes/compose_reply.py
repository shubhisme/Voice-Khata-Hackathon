"""``compose_reply``: the reply text and cards, from structured facts only.

Deterministic templates from ``app.messages`` (unreviewed drafts in four languages), filled
with the customer's name (and area, when another customer shares a word of the name), the
entry kind, the amount and the balance from ``settle()``. No LLM here; LLM-phrased replies
are feature 13.

Feature 07: the query outcomes (``balance``, ``customer_list``, ``summary``) are built from
``state["report"]``, which ``app.nodes.answer_query`` read from ``app.services.reports``. This
module only formats those numbers (``format_inr``); it computes none of them.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Final

from langgraph.runtime import Runtime

from app import messages
from app.graph.state import (
    NOT_YET_INTENTS,
    QUERY_INTENTS,
    CreatedFact,
    ReversalFact,
    SavedFact,
    TurnContext,
    TurnState,
)
from app.graph.turn import (
    BalanceCard,
    CustomerCreatedCard,
    CustomerListCard,
    DailySummaryCard,
    EntryReversedCard,
    EntrySavedCard,
    UndoAction,
)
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


def _saved_text(language: Language, saved: list[SavedFact], over_limit: list[dict[str, Any]] | None) -> str:
    lines: list[str] = []
    last_index = {fact["customer_id"]: n for n, fact in enumerate(saved)}
    over_limit_map = {w["entry_index"]: w for w in (over_limit or [])}
    
    for n, fact in enumerate(saved):
        code = messages.SAVED_PAYMENT if fact["kind"] == "payment" else messages.SAVED_UDHAAR
        name = display(fact["customer_name"], fact.get("customer_area"))
        line = messages.message(code, language, name=name, amount=format_inr(fact["amount_paise"]))
        if fact["promise_phrase"]:
            line += " " + _promise_text(language, fact)
        if last_index[fact["customer_id"]] == n:  # the balance once, after their last entry
            line += " " + balance_sentence(language, fact["balance_paise"])
        
        # Add over-limit warning if this entry exceeded the limit
        if n in over_limit_map:
            warning = over_limit_map[n]
            line += " " + messages.message(
                messages.OVER_LIMIT_WARNING,
                language,
                limit=format_inr(warning["limit_paise"]),
                balance=format_inr(warning["new_balance_paise"]),
            )
        
        lines.append(line)
    return "\n".join(lines)


def _promise_date(fact: SavedFact) -> date | None:
    iso = fact.get("promise_date")
    return date.fromisoformat(iso) if iso else None


def _limit_warning(
    over_limit_map: dict[int, dict[str, Any]], index: int
) -> dict[str, int] | None:
    """The card's ``limit_warning`` for the ``index``-th saved entry, from what
    ``credit_check`` computed (no arithmetic here), or None."""
    warning = over_limit_map.get(index)
    if warning is None:
        return None
    return {
        "limit_paise": warning["limit_paise"],
        "balance_paise": warning["new_balance_paise"],
    }


def _saved_cards(
    saved: list[SavedFact], over_limit: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    over_limit_map = {w["entry_index"]: w for w in (over_limit or [])}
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
                "limit_warning": _limit_warning(over_limit_map, n),
            }
        ).model_dump(mode="json")
        for n, fact in enumerate(saved)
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


# ------------------------------------------------------------------ feature 07 queries


def _day_display(iso: str | None) -> str | None:
    return format_promise_date(date.fromisoformat(iso)) if iso else None


def _row_name(row: dict[str, Any]) -> str:
    return display(row["customer_name"], row["customer_area"] if row["show_area"] else None)


def _balance_text(language: Language, report: dict[str, Any]) -> str:
    name = _row_name(report)
    balance = report["balance_paise"]
    if balance > 0:
        text = messages.message(
            messages.QUERY_BALANCE_DUE, language, name=name, balance=format_inr(balance)
        )
    elif balance < 0:
        text = messages.message(
            messages.QUERY_BALANCE_ADVANCE, language, name=name, balance=format_inr(-balance)
        )
    else:
        text = messages.message(messages.QUERY_BALANCE_CLEAR, language, name=name)
    if report["overdue"]:
        text += " " + messages.message(
            messages.QUERY_OVERDUE,
            language,
            amount=format_inr(report["overdue_paise"]),
            days=str(report["days_late"]),
        )
    elif report["next_promise_date"]:
        day = _day_display(report["next_promise_date"]) or ""
        text += " " + messages.message(messages.QUERY_NEXT_PROMISE, language, date=day)
    return text


def _balance_card(report: dict[str, Any]) -> dict[str, Any]:
    return BalanceCard.model_validate(
        {
            "customer_id": report["customer_id"],
            "customer_name": report["customer_name"],
            "customer_area": report["customer_area"],
            "balance_paise": report["balance_paise"],
            "outstanding_paise": report["outstanding_paise"],
            "credit_paise": report["credit_paise"],
            "next_promise_date": report["next_promise_date"],
            "next_promise_date_display": _day_display(report["next_promise_date"]),
            "overdue": report["overdue"],
            "overdue_paise": report["overdue_paise"],
            "days_late": report["days_late"],
            "last_entries": [
                {
                    "entry_id": line["entry_id"],
                    "kind": line["kind"],
                    "amount_paise": line["amount_paise"],
                    "effect_paise": line["effect_paise"],
                    "day": line["day"],
                    "day_display": _day_display(line["day"]),
                    "reversed": line["reversed"],
                    "items": line["items"],
                    "confirmation": line.get("confirmation"),  # feature 08
                }
                for line in report["last_entries"]
            ],
            "reliability": None,  # feature 10
            "whatsapp_undeliverable_reason": report.get("whatsapp_undeliverable_reason"),
        }
    ).model_dump(mode="json")


LIST_TEMPLATES: Final = {
    "top_owed": (messages.LIST_TOP_OWED, messages.EMPTY_TOP_OWED),
    "overdue": (messages.LIST_OVERDUE, messages.EMPTY_OVERDUE),
    "recent_paid": (messages.LIST_RECENT_PAID, messages.EMPTY_RECENT_PAID),
}


def _rows_text(language: Language, kind: str, rows: list[dict[str, Any]]) -> str:
    """ "1) Rakesh Sharma (Station Road) ₹1,250; 2) ..." with days late or the date."""
    parts = []
    for n, row in enumerate(rows, start=1):
        part = f"{n}) {_row_name(row)} {format_inr(row['amount_paise'])}"
        if kind == "overdue" and row["days_late"] is not None:
            late = messages.message(messages.ROW_DAYS_LATE, language, days=str(row["days_late"]))
            part += f" ({late})"
        elif kind == "recent_paid" and row["day"]:
            part += f" ({_day_display(row['day'])})"
        parts.append(part)
    return "; ".join(parts)


def _list_text(language: Language, report: dict[str, Any]) -> str:
    kind = report["kind"]
    full, empty = LIST_TEMPLATES[kind]
    if not report["rows"]:
        return messages.message(empty, language)
    return messages.message(full, language, rows=_rows_text(language, kind, report["rows"]))


def _list_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "customer_id": row["customer_id"],
            "customer_name": row["customer_name"],
            "customer_area": row["customer_area"],
            "amount_paise": row["amount_paise"],
            "days_late": row["days_late"],
            "day": row["day"],
            "day_display": _day_display(row["day"]),
        }
        for row in rows
    ]


def _list_card(report: dict[str, Any]) -> dict[str, Any]:
    return CustomerListCard.model_validate(
        {"kind": report["kind"], "rows": _list_rows(report["rows"])}
    ).model_dump(mode="json")


def _summary_text(language: Language, report: dict[str, Any]) -> str:
    given, returned = report["given_today_paise"], report["returned_today_paise"]
    if given == 0 and returned == 0:
        parts = [messages.message(messages.SUMMARY_QUIET, language)]
    else:
        parts = [
            messages.message(
                messages.SUMMARY_TODAY,
                language,
                given=format_inr(given),
                returned=format_inr(returned),
            )
        ]
        net = report["net_change_paise"]
        if net > 0:
            parts.append(messages.message(messages.SUMMARY_NET_UP, language, net=format_inr(net)))
        elif net < 0:
            parts.append(
                messages.message(messages.SUMMARY_NET_DOWN, language, net=format_inr(-net))
            )
        else:
            parts.append(messages.message(messages.SUMMARY_NET_ZERO, language))
    outstanding = report["total_outstanding_paise"]
    if outstanding > 0:
        parts.append(
            messages.message(messages.SUMMARY_TOTALS, language, outstanding=format_inr(outstanding))
        )
    else:
        parts.append(messages.message(messages.EMPTY_TOP_OWED, language))
    credit = report["total_credit_paise"]
    if credit > 0:
        parts.append(messages.message(messages.SUMMARY_CREDIT, language, credit=format_inr(credit)))
    if report["top_pending"]:
        rows = _rows_text(language, "top_owed", report["top_pending"])
        parts.append(messages.message(messages.LIST_TOP_OWED, language, rows=rows))
    return " ".join(parts)


def _summary_card(report: dict[str, Any]) -> dict[str, Any]:
    return DailySummaryCard.model_validate(
        {
            "day": report["day"],
            "day_display": _day_display(report["day"]),
            "given_today_paise": report["given_today_paise"],
            "returned_today_paise": report["returned_today_paise"],
            "net_change_paise": report["net_change_paise"],
            "total_outstanding_paise": report["total_outstanding_paise"],
            "total_credit_paise": report["total_credit_paise"],
            "top_pending": _list_rows(report["top_pending"]),
        }
    ).model_dump(mode="json")


def _query_reply(
    language: Language, outcome: str, report: dict[str, Any]
) -> tuple[str, list[dict[str, Any]]]:
    if outcome == "balance":
        return _balance_text(language, report), [_balance_card(report)]
    if outcome == "customer_list":
        return _list_text(language, report), [_list_card(report)]
    return _summary_text(language, report), [_summary_card(report)]


# ---------------------------------------------------------------------------- compose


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

    report = state.get("report")
    if outcome in ("balance", "customer_list", "summary") and report is not None:
        return _query_reply(language, outcome, report)
    if intent in QUERY_INTENTS and outcome == "not_found":
        names = ", ".join(state.get("not_found", []))
        return messages.message(messages.QUERY_CUSTOMER_NOT_FOUND, language, names=names), []
    if intent in QUERY_INTENTS and outcome == "no_customer":
        return messages.message(messages.QUERY_NO_CUSTOMER, language), []

    created = state.get("created", [])
    if outcome == "saved":
        saved = state.get("saved", [])
        over_limit = state.get("over_limit_entries")
        text = _saved_text(language, saved, over_limit)
        if created:
            text = _created_text(language, created) + "\n" + text
        return text, _created_cards(created) + _saved_cards(saved, over_limit)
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
    if outcome == "limit_set":
        name = state.get("limit_set_customer_name") or ""
        limit = format_inr(state.get("limit_set_amount_paise") or 0)
        return messages.message(messages.LIMIT_SET, language, name=name, limit=limit), []
    return messages.message(SIMPLE.get(outcome, messages.UNKNOWN_REPLY), language), []


def compose_reply(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del runtime
    text, cards = compose(state)
    return {"reply_text": text, "cards": cards}
