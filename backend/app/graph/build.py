"""The turn graph (SPEC.md section 7).

    classify_intent
      ├─ add_udhaar / record_payment:
      │    extract_entries ─┬─> clarify_entry (pause) ─┐   (loops until every entry has a
      │                     │<─────────────────────────┘    valid amount and direction)
      │                     └─> resolve_customer ─┬─> clarify_customer (pause) ─> resolve_customer
      │                                           └─> resolve_dates -> credit_check -> persist
      │                                                 -> notify_customer
      ├─ undo_last ──────> handle_undo
      ├─ correct_last ───> handle_correct (may pause for the amount)
      └─ everything else (queries, reminders, limits, new customer, unknown)
    ... all paths end in compose_reply.

Any outcome that stops a turn early (not found, no customer, cancelled, AI unavailable,
save failed) goes straight to compose_reply. Stubs: resolve_customer (04), resolve_dates
(05), credit_check (10), notify_customer (08).
"""

from __future__ import annotations

from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.graph.state import ENTRY_INTENTS, TurnContext, TurnState, entries_of
from app.nodes.clarify import clarify_customer, clarify_entry, first_ambiguous, first_issue
from app.nodes.classify_intent import classify_intent
from app.nodes.compose_reply import compose_reply
from app.nodes.credit_check import credit_check
from app.nodes.extract_entries import extract_entries
from app.nodes.notify_customer import notify_customer
from app.nodes.persist import persist
from app.nodes.resolve_customer import resolve_customer
from app.nodes.resolve_dates import resolve_dates
from app.nodes.undo_correct import handle_correct, handle_undo

TurnGraph = CompiledStateGraph[TurnState, TurnContext, Any, Any]


def route_intent(
    state: TurnState,
) -> Literal["extract_entries", "handle_undo", "handle_correct", "compose_reply"]:
    if state.get("outcome") is not None:
        return "compose_reply"
    intent = state.get("intent")
    if intent in ENTRY_INTENTS:
        return "extract_entries"
    if intent == "undo_last":
        return "handle_undo"
    if intent == "correct_last":
        return "handle_correct"
    return "compose_reply"


def route_entries(
    state: TurnState,
) -> Literal["clarify_entry", "resolve_customer", "compose_reply"]:
    if state.get("outcome") is not None:
        return "compose_reply"
    if first_issue(entries_of(state)) is not None:
        return "clarify_entry"
    return "resolve_customer"


def route_customers(
    state: TurnState,
) -> Literal["clarify_customer", "resolve_dates", "compose_reply"]:
    if state.get("outcome") is not None:
        return "compose_reply"
    if first_ambiguous(entries_of(state)) is not None:
        return "clarify_customer"
    return "resolve_dates"


def route_after_customer_answer(state: TurnState) -> Literal["resolve_customer", "compose_reply"]:
    return "compose_reply" if state.get("outcome") is not None else "resolve_customer"


def route_after_persist(state: TurnState) -> Literal["notify_customer", "compose_reply"]:
    return "notify_customer" if state.get("outcome") == "saved" else "compose_reply"


def build_graph() -> StateGraph[TurnState, TurnContext, Any, Any]:
    graph: StateGraph[TurnState, TurnContext, Any, Any] = StateGraph(
        TurnState, context_schema=TurnContext
    )
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("extract_entries", extract_entries)
    graph.add_node("clarify_entry", clarify_entry)
    graph.add_node("resolve_customer", resolve_customer)
    graph.add_node("clarify_customer", clarify_customer)
    graph.add_node("resolve_dates", resolve_dates)
    graph.add_node("credit_check", credit_check)
    graph.add_node("persist", persist)
    graph.add_node("notify_customer", notify_customer)
    graph.add_node("handle_undo", handle_undo)
    graph.add_node("handle_correct", handle_correct)
    graph.add_node("compose_reply", compose_reply)

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges("classify_intent", route_intent)
    graph.add_conditional_edges("extract_entries", route_entries)
    graph.add_conditional_edges("clarify_entry", route_entries)
    graph.add_conditional_edges("resolve_customer", route_customers)
    graph.add_conditional_edges("clarify_customer", route_after_customer_answer)
    graph.add_edge("resolve_dates", "credit_check")
    graph.add_edge("credit_check", "persist")
    graph.add_conditional_edges("persist", route_after_persist)
    graph.add_edge("notify_customer", "compose_reply")
    graph.add_edge("handle_undo", "compose_reply")
    graph.add_edge("handle_correct", "compose_reply")
    graph.add_edge("compose_reply", END)
    return graph


def compile_graph(checkpointer: BaseCheckpointSaver[Any]) -> TurnGraph:
    return build_graph().compile(checkpointer=checkpointer)
