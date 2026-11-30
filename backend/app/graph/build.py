"""The turn graph (SPEC.md section 7).

    classify_intent
      ├─ add_udhaar / record_payment:
      │    extract_entries ─┬─> clarify_entry (pause) ─┐   (loops until every entry has a
      │                     │<─────────────────────────┘    valid amount and direction)
      │                     └─> resolve_customer ─┬─> clarify_customer (pause, "which one?")
      │                                           ├─> clarify_new_customer (pause, "naya?")
      │                                           │     (both loop back until every entry has
      │                                           │      a customer, or the turn is dropped)
      │                                           └─> resolve_dates ─┬─> clarify_date (pause,
      │                                                 │   "kab tak?"), then back to resolve_dates
      │                                                 └─> credit_check -> persist
      │                                                       -> notify_customer
      ├─ add_customer ───> extract_customer ─┬─> clarify_add_customer (pause: bad number,
      │                                      │     or the name is already a customer)
      │                                      └─> create_customer
      ├─ undo_last ──────> handle_undo ─┐   (an undo or correction that wrote goes through
      ├─ correct_last ───> handle_correct ┴─> notify_customer for the correction message;
      │                    (may pause for the amount)   otherwise straight to compose_reply)
      ├─ query_balance ──> extract_query -> resolve_customer ─┬─> clarify_customer (pause,
      │                                                       │     "which one?"), loops back
      │                                                       └─> answer_balance (an unknown
      │                                                             name is "not found")
      ├─ query_list ─────> extract_query -> answer_list
      ├─ daily_summary ──> answer_summary
      └─ everything else (reminders, limits, unknown)
    ... all paths end in compose_reply. The query paths (feature 07) only read.

Any outcome that stops a turn early (not found, no customer, cancelled, AI unavailable,
save failed) goes straight to compose_reply. resolve_dates (05) sets promise dates in code
and loops through clarify_date for a phrase it cannot read. notify_customer (08) queues the
customer's WhatsApp confirmation or correction (sent after the commit), and, through the same
shared path, schedules or cancels the udhaar's reminders (15). credit_check (10) is real: it
flags an udhaar that crosses the customer's limit but never blocks the save.
"""

from __future__ import annotations

from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.graph.state import ENTRY_INTENTS, TurnContext, TurnState, entries_of
from app.nodes.answer_query import answer_balance, answer_list, answer_summary
from app.nodes.add_customer import (
    clarify_add_customer,
    create_customer,
    extract_customer,
    needs_question,
)
from app.nodes.clarify import (
    clarify_customer,
    clarify_date,
    clarify_entry,
    clarify_new_customer,
    first_ambiguous,
    first_issue,
    first_undated,
    first_unknown,
)
from app.nodes.classify_intent import classify_intent
from app.nodes.compose_reply import compose_reply
from app.nodes.credit_check import credit_check
from app.nodes.extract_entries import extract_entries
from app.nodes.extract_query import extract_query
from app.nodes.notify_customer import notify_customer
from app.nodes.persist import persist
from app.nodes.resolve_customer import resolve_customer
from app.nodes.resolve_dates import resolve_dates
from app.nodes.set_limit import handle_set_limit
from app.nodes.undo_correct import handle_correct, handle_undo

TurnGraph = CompiledStateGraph[TurnState, TurnContext, Any, Any]


def route_intent(
    state: TurnState,
) -> Literal[
    "extract_entries",
    "extract_customer",
    "handle_undo",
    "handle_correct",
    "handle_set_limit",
    "extract_query",
    "answer_summary",
    "compose_reply",
]:
    if state.get("outcome") is not None:
        return "compose_reply"
    intent = state.get("intent")
    if intent in ENTRY_INTENTS:
        return "extract_entries"
    if intent in ("query_balance", "query_list"):
        return "extract_query"
    if intent == "daily_summary":
        return "answer_summary"
    if intent == "add_customer":
        return "extract_customer"
    if intent == "undo_last":
        return "handle_undo"
    if intent == "correct_last":
        return "handle_correct"
    if intent == "set_limit":
        return "handle_set_limit"
    return "compose_reply"


def route_entries(
    state: TurnState,
) -> Literal["clarify_entry", "resolve_customer", "compose_reply"]:
    if state.get("outcome") is not None:
        return "compose_reply"
    if first_issue(entries_of(state)) is not None:
        return "clarify_entry"
    return "resolve_customer"


def route_query(
    state: TurnState,
) -> Literal["resolve_customer", "answer_list", "compose_reply"]:
    if state.get("outcome") is not None:
        return "compose_reply"
    return "answer_list" if state.get("intent") == "query_list" else "resolve_customer"


def route_customers(
    state: TurnState,
) -> Literal[
    "clarify_customer", "clarify_new_customer", "resolve_dates", "answer_balance", "compose_reply"
]:
    """ "Which one?" questions first, then "naya customer?": ambiguity among existing
    customers never offers a new one before it has been asked about. A balance query asks
    "which one?" too, but never offers a new customer: it goes to answer_balance, which
    answers "not found" for an unknown name."""
    if state.get("outcome") is not None:
        return "compose_reply"
    entries = entries_of(state)
    if first_ambiguous(entries) is not None:
        return "clarify_customer"
    if state.get("intent") == "query_balance":
        return "answer_balance"
    if first_unknown(entries) is not None:
        return "clarify_new_customer"
    return "resolve_dates"


def route_dates(state: TurnState) -> Literal["clarify_date", "credit_check", "compose_reply"]:
    """A promise phrase code could not read is asked about, after customer and amount."""
    if state.get("outcome") is not None:
        return "compose_reply"
    return "clarify_date" if first_undated(entries_of(state)) is not None else "credit_check"


def route_new_customer(
    state: TurnState,
) -> Literal["clarify_add_customer", "create_customer", "compose_reply"]:
    draft = state.get("new_customer")
    if state.get("outcome") is not None or draft is None:
        return "compose_reply"
    return "clarify_add_customer" if needs_question(draft) else "create_customer"


def route_after_persist(state: TurnState) -> Literal["notify_customer", "compose_reply"]:
    return "notify_customer" if state.get("outcome") == "saved" else "compose_reply"


def route_after_reversal(state: TurnState) -> Literal["notify_customer", "compose_reply"]:
    """Feature 08: an undo or correction that wrote may owe the customer a correction."""
    wrote = state.get("outcome") in ("undone", "corrected")
    return "notify_customer" if wrote else "compose_reply"


def build_graph() -> StateGraph[TurnState, TurnContext, Any, Any]:
    graph: StateGraph[TurnState, TurnContext, Any, Any] = StateGraph(
        TurnState, context_schema=TurnContext
    )
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("extract_entries", extract_entries)
    graph.add_node("clarify_entry", clarify_entry)
    graph.add_node("resolve_customer", resolve_customer)
    graph.add_node("clarify_customer", clarify_customer)
    graph.add_node("clarify_new_customer", clarify_new_customer)
    graph.add_node("extract_customer", extract_customer)
    graph.add_node("clarify_add_customer", clarify_add_customer)
    graph.add_node("create_customer", create_customer)
    graph.add_node("resolve_dates", resolve_dates)
    graph.add_node("clarify_date", clarify_date)
    graph.add_node("credit_check", credit_check)
    graph.add_node("persist", persist)
    graph.add_node("notify_customer", notify_customer)
    graph.add_node("handle_undo", handle_undo)
    graph.add_node("handle_correct", handle_correct)
    graph.add_node("handle_set_limit", handle_set_limit)
    graph.add_node("extract_query", extract_query)
    graph.add_node("answer_balance", answer_balance)
    graph.add_node("answer_list", answer_list)
    graph.add_node("answer_summary", answer_summary)
    graph.add_node("compose_reply", compose_reply)

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges("classify_intent", route_intent)
    graph.add_conditional_edges("extract_entries", route_entries)
    graph.add_conditional_edges("clarify_entry", route_entries)
    graph.add_conditional_edges("resolve_customer", route_customers)
    graph.add_conditional_edges("clarify_customer", route_customers)
    graph.add_conditional_edges("clarify_new_customer", route_customers)
    graph.add_conditional_edges("extract_customer", route_new_customer)
    graph.add_conditional_edges("clarify_add_customer", route_new_customer)
    graph.add_edge("create_customer", "compose_reply")
    graph.add_conditional_edges("resolve_dates", route_dates)
    graph.add_edge("clarify_date", "resolve_dates")
    graph.add_edge("credit_check", "persist")
    graph.add_conditional_edges("persist", route_after_persist)
    graph.add_edge("notify_customer", "compose_reply")
    graph.add_conditional_edges("handle_undo", route_after_reversal)
    graph.add_conditional_edges("handle_correct", route_after_reversal)
    graph.add_edge("handle_set_limit", "compose_reply")
    graph.add_conditional_edges("extract_query", route_query)
    graph.add_edge("answer_balance", "compose_reply")
    graph.add_edge("answer_list", "compose_reply")
    graph.add_edge("answer_summary", "compose_reply")
    graph.add_edge("compose_reply", END)
    return graph


def compile_graph(checkpointer: BaseCheckpointSaver[Any]) -> TurnGraph:
    return build_graph().compile(checkpointer=checkpointer)
