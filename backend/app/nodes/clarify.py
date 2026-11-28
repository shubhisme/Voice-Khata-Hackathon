"""Clarifications: the graph pauses with LangGraph ``interrupt`` and resumes on the answer.

``clarify_entry`` asks about the first entry with a missing or doubtful amount or an unclear
direction; ``clarify_customer`` asks "which Sharma?". Each node builds its question, then
calls ``interrupt``: the first run stops there and the question becomes the reply
(``status="clarify"``). On the next message, ``app.graph.answers.parse_answer`` decides in
code whether it answers the question; if so the graph resumes with
``Command(resume=answer)``, the node runs again from the top, ``interrupt`` returns the
answer, and the node applies it. Nothing before ``interrupt`` has side effects.

The interrupt payload (``Pending``) carries what the next turn needs: the kind of question,
its options and the time it was asked (pending questions expire after 10 minutes).
"""

from __future__ import annotations

import uuid
from typing import Any, Literal, TypedDict

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app import messages
from app.graph.state import ExtractedEntry, TurnContext, TurnState, dump_entries, entries_of
from app.nodes.common import language_of
from app.services.ledger import MAX_ENTRY_PAISE
from app.services.numbers import format_inr

PendingKind = Literal["amount", "amount_mismatch", "direction", "customer", "correct_amount"]


class Option(TypedDict):
    customer_id: str
    name: str
    area: str | None


class Pending(TypedDict):
    kind: PendingKind
    entry_index: int
    question: str
    options: list[Option]
    suggested_paise: int | None
    asked_at: str  # ISO 8601, UTC
    turn_id: str


class Answer(TypedDict, total=False):
    type: Literal["amount", "yes", "direction", "choice", "cancel"]
    amount_paise: int
    direction: Literal["udhaar", "payment"]
    customer_id: str


def entry_issue(entry: ExtractedEntry) -> PendingKind | None:
    """What must be asked about this entry before it can be saved, if anything."""
    if entry.amount_conflict is not None:
        return "amount_mismatch"
    if entry.amount_paise is None or not 0 < entry.amount_paise <= MAX_ENTRY_PAISE:
        return "amount"
    if entry.direction is None:
        return "direction"
    return None


def first_issue(entries: list[ExtractedEntry]) -> tuple[int, PendingKind] | None:
    for index, entry in enumerate(entries):
        issue = entry_issue(entry)
        if issue is not None:
            return index, issue
    return None


def _pending(
    state: TurnState,
    runtime: Runtime[TurnContext],
    kind: PendingKind,
    index: int,
    question: str,
    *,
    options: list[Option] | None = None,
    suggested: int | None = None,
) -> Pending:
    return Pending(
        kind=kind,
        entry_index=index,
        question=question,
        options=options or [],
        suggested_paise=suggested,
        asked_at=runtime.context.now().isoformat(),
        turn_id=state["turn_id"],
    )


def entry_question(state: TurnState, entry: ExtractedEntry, kind: PendingKind) -> str:
    language = language_of(state)
    name = entry.customer_as_spoken or ""
    if kind == "amount_mismatch":
        parsed = entry.amount_conflict[0] if entry.amount_conflict else None
        if parsed is not None:
            return messages.message(
                messages.ASK_AMOUNT_CONFIRM, language, name=name, amount=format_inr(parsed)
            )
        return messages.message(messages.ASK_AMOUNT, language, name=name)
    if kind == "direction":
        amount = format_inr(entry.amount_paise or 0)
        return messages.message(messages.ASK_DIRECTION, language, name=name, amount=amount)
    return messages.message(messages.ASK_AMOUNT, language, name=name)


def clarify_entry(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    entries = entries_of(state)
    found = first_issue(entries)
    if found is None:  # pragma: no cover - the router only sends entries with an issue
        return {}
    index, kind = found
    entry = entries[index]
    suggested = (
        entry.amount_conflict[0] if kind == "amount_mismatch" and entry.amount_conflict else None
    )
    pending = _pending(
        state, runtime, kind, index, entry_question(state, entry, kind), suggested=suggested
    )
    answer: Answer = interrupt(pending)
    if answer.get("type") == "cancel":
        return {"outcome": "cancelled"}
    if answer.get("type") == "yes" and suggested is not None:
        entry.amount_paise = suggested
        entry.amount_conflict = None
    elif answer.get("type") == "amount" and "amount_paise" in answer:
        entry.amount_paise = answer["amount_paise"]
        entry.amount_conflict = None
    elif answer.get("type") == "direction" and "direction" in answer:
        entry.direction = answer["direction"]
        if entry.direction == "payment":
            entry.promise_phrase = None
    return {"entries": dump_entries(entries), "clarified": True}


def customer_options(state: TurnState, entry: ExtractedEntry) -> list[Option]:
    by_id = {c["id"]: c for c in state.get("roster", [])}
    options = [
        Option(customer_id=str(cid), name=by_id[str(cid)]["name"], area=by_id[str(cid)]["area"])
        for cid in entry.candidate_ids
        if str(cid) in by_id
    ]
    return sorted(options, key=lambda o: (o["name"].lower(), o["area"] or "", o["customer_id"]))


def customer_question(state: TurnState, entry: ExtractedEntry, options: list[Option]) -> str:
    listed = "; ".join(
        f"{n}) {o['name']}" + (f", {o['area']}" if o["area"] else "")
        for n, o in enumerate(options, start=1)
    )
    return messages.message(
        messages.ASK_CUSTOMER,
        language_of(state),
        name=entry.customer_as_spoken or "",
        options=listed,
    )


def first_ambiguous(entries: list[ExtractedEntry]) -> int | None:
    for index, entry in enumerate(entries):
        if entry.customer_id is None and entry.resolution == "ambiguous":
            return index
    return None


def clarify_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    entries = entries_of(state)
    index = first_ambiguous(entries)
    if index is None:  # pragma: no cover - the router only sends an ambiguous entry
        return {}
    entry = entries[index]
    options = customer_options(state, entry)
    pending = _pending(
        state,
        runtime,
        "customer",
        index,
        customer_question(state, entry, options),
        options=options,
    )
    answer: Answer = interrupt(pending)
    if answer.get("type") == "cancel":
        return {"outcome": "cancelled"}
    chosen = answer.get("customer_id")
    if chosen is not None and chosen in {o["customer_id"] for o in options}:
        entry.customer_id = uuid.UUID(chosen)
        entry.resolution = "matched"
        entry.candidate_ids = []
    return {"entries": dump_entries(entries), "clarified": True}
