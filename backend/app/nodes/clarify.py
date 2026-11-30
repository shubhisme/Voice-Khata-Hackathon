"""Clarifications: the graph pauses with LangGraph ``interrupt`` and resumes on the answer.

``clarify_entry`` asks about the first entry with a missing or doubtful amount or an unclear
direction; ``clarify_customer`` asks "which Sharma?" (feature 04: each option with up to
three descriptors, area, last item and balance from ``settle()``; one weak candidate is
asked as "did you mean ...?"); ``clarify_new_customer`` asks "Naya customer banayein?" for a
name nobody in the shop has. Each node builds its question, then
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
from typing import Any, Literal, NotRequired, TypedDict

from langgraph.runtime import Runtime
from langgraph.types import interrupt
from sqlalchemy.orm import Session

from app import messages
from app.graph.state import ExtractedEntry, TurnContext, TurnState, dump_entries, entries_of
from app.models import EntryKind, Language
from app.nodes.common import language_of
from app.services import ledger
from app.services.dates import resolve_promise, today_ist
from app.services.ledger import MAX_ENTRY_PAISE
from app.services.numbers import format_inr
from app.services.resolve import display_name
from app.services.settlement import settle

PendingKind = Literal[
    "amount",
    "amount_mismatch",
    "direction",
    "customer",
    "correct_amount",
    # Feature 04
    "new_customer",  # "Naya customer banayein?" for an entry's unknown name
    "customer_number",  # add_customer: the number was not valid
    "duplicate_customer",  # add_customer: the name is already a customer
    "date",  # feature 05: the promise phrase could not be turned into a date
]


class Option(TypedDict):
    customer_id: str
    name: str
    area: str | None
    # Feature 04 descriptors (absent in questions asked before 04).
    last_item: NotRequired[str | None]
    balance_paise: NotRequired[int | None]


class Pending(TypedDict):
    kind: PendingKind
    entry_index: int
    question: str
    options: list[Option]
    suggested_paise: int | None
    asked_at: str  # ISO 8601, UTC
    turn_id: str


class Answer(TypedDict, total=False):
    type: Literal["amount", "yes", "no", "direction", "choice", "cancel", "number", "skip", "date"]
    amount_paise: int
    direction: Literal["udhaar", "payment"]
    customer_id: str
    number: str  # customer_number: the digits as said; validated by the node
    phrase: str  # date: the words said, resolved by the node against today's date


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


def describe(db: Session, customer_id: uuid.UUID) -> tuple[str | None, int]:
    """(last item, balance) for the "which one?" list: the first item of the customer's
    latest live entry (if it has items), and the balance from ``settle()``."""
    rows = ledger.customer_entries(db, customer_id)
    reversed_ids = {r.reverses_entry_id for r in rows if r.kind is EntryKind.REVERSAL}
    live = [r for r in rows if r.kind is not EntryKind.REVERSAL and r.id not in reversed_ids]
    last_item: str | None = None
    if live and live[-1].items:
        first = live[-1].items[0]
        name = first.get("name") if isinstance(first, dict) else None
        last_item = name if isinstance(name, str) and name else None
    return last_item, settle(rows).balance_paise


def customer_options(
    state: TurnState, entry: ExtractedEntry, db: Session | None = None
) -> list[Option]:
    by_id = {c["id"]: c for c in state.get("roster", [])}
    options: list[Option] = []
    for cid in entry.candidate_ids:
        row = by_id.get(str(cid))
        if row is None:
            continue
        option = Option(customer_id=str(cid), name=row["name"], area=row["area"])
        if db is not None:
            option["last_item"], option["balance_paise"] = describe(db, cid)
        options.append(option)
    return sorted(options, key=lambda o: (o["name"].lower(), o["area"] or "", o["customer_id"]))


def _balance_descriptor(language: Language, balance: int) -> str:
    if balance > 0:
        return messages.message(messages.OPTION_BALANCE_DUE, language, balance=format_inr(balance))
    if balance < 0:
        return messages.message(
            messages.OPTION_BALANCE_ADVANCE, language, balance=format_inr(-balance)
        )
    return messages.message(messages.OPTION_BALANCE_CLEAR, language)


def option_text(language: Language, option: Option) -> str:
    """ "Rakesh Sharma, Station Road, pichhli baar doodh, baaki ₹450": the name and up to
    three descriptors."""
    parts = [option["name"]]
    if option["area"]:
        parts.append(option["area"])
    if option.get("last_item"):
        parts.append(
            messages.message(messages.OPTION_LAST_ITEM, language, item=option["last_item"] or "")
        )
    balance = option.get("balance_paise")
    if balance is not None:
        parts.append(_balance_descriptor(language, balance))
    return ", ".join(parts)


def customer_question(state: TurnState, entry: ExtractedEntry, options: list[Option]) -> str:
    language = language_of(state)
    if len(options) == 1:
        return messages.message(
            messages.ASK_CUSTOMER_CONFIRM, language, option=option_text(language, options[0])
        )
    listed = "; ".join(f"{n}) {option_text(language, o)}" for n, o in enumerate(options, start=1))
    return messages.message(
        messages.ASK_CUSTOMER,
        language,
        name=entry.customer_as_spoken or "",
        options=listed,
    )


def first_ambiguous(entries: list[ExtractedEntry]) -> int | None:
    for index, entry in enumerate(entries):
        if entry.customer_id is None and entry.resolution == "ambiguous":
            return index
    return None


def first_unknown(entries: list[ExtractedEntry]) -> int | None:
    for index, entry in enumerate(entries):
        if entry.customer_id is None and entry.resolution == "unknown":
            return index
    return None


def _same_name(entries: list[ExtractedEntry], asked: ExtractedEntry) -> list[ExtractedEntry]:
    """The asked entry and every other entry of the turn waiting on the same spoken name,
    so "Ramesh ji 100, Ramesh ji ne 50 wapas" asks once."""
    return [
        e
        for e in entries
        if e.customer_id is None
        and e.resolution == asked.resolution
        and e.normalized_key == asked.normalized_key
        and e.candidate_ids == asked.candidate_ids
    ]


def clarify_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    entries = entries_of(state)
    index = first_ambiguous(entries)
    if index is None:  # pragma: no cover - the router only sends an ambiguous entry
        return {}
    entry = entries[index]
    options = customer_options(state, entry, runtime.context.db)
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
    group = _same_name(entries, entry)
    if answer.get("type") == "no" and len(options) == 1:
        # "Did you mean Rakesh Sharma?" "nahi": then nobody here is meant; offer a new one.
        for e in group:
            e.resolution = "unknown"
            e.candidate_ids = []
            e.new_customer_name = display_name(e.customer_as_spoken or "")
        return {"entries": dump_entries(entries), "clarified": True}
    chosen = answer.get("customer_id")
    if chosen is not None and chosen in {o["customer_id"] for o in options}:
        for e in group:
            e.customer_id = uuid.UUID(chosen)
            e.resolution = "matched"
            e.candidate_ids = []
            e.remember_alias = True  # persist stores the spoken form for this customer
    return {"entries": dump_entries(entries), "clarified": True}


def new_customer_question(state: TurnState, entry: ExtractedEntry) -> str:
    return messages.message(
        messages.ASK_NEW_CUSTOMER, language_of(state), name=entry.new_customer_name or ""
    )


def clarify_new_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """ "Naya customer banayein?" haan: persist creates the customer (number NULL) and saves
    the entry under the original ``turn_id``. nahi: the turn is dropped, nothing is saved."""
    entries = entries_of(state)
    index = first_unknown(entries)
    if index is None:  # pragma: no cover - the router only sends an unknown entry
        return {}
    entry = entries[index]
    pending = _pending(state, runtime, "new_customer", index, new_customer_question(state, entry))
    answer: Answer = interrupt(pending)
    if answer.get("type") != "yes":
        return {"outcome": "cancelled"}
    for e in _same_name(entries, entry):
        e.resolution = "new"
    return {"entries": dump_entries(entries), "clarified": True}


def needs_date(entry: ExtractedEntry) -> bool:
    """An udhaar with a promise phrase whose date is not known and was not skipped."""
    return (
        entry.direction == "udhaar"
        and bool(entry.promise_phrase)
        and entry.promise_date is None
        and not entry.date_skipped
    )


def first_undated(entries: list[ExtractedEntry]) -> int | None:
    for index, entry in enumerate(entries):
        if needs_date(entry):
            return index
    return None


def date_question(state: TurnState, entry: ExtractedEntry) -> str:
    return messages.message(
        messages.ASK_DATE,
        language_of(state),
        name=entry.customer_as_spoken or "",
        phrase=entry.promise_phrase or "",
    )


def clarify_date(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """ "Kab tak?" for a promise phrase code could not read. A date phrase sets the date;
    "pata nahi" saves the entry with no date and the phrase as spoken."""
    entries = entries_of(state)
    index = first_undated(entries)
    if index is None:  # pragma: no cover - the router only sends an undated entry
        return {}
    entry = entries[index]
    pending = _pending(state, runtime, "date", index, date_question(state, entry))
    answer: Answer = interrupt(pending)
    if answer.get("type") == "cancel":
        return {"outcome": "cancelled"}
    if answer.get("type") == "skip":
        entry.date_skipped = True
    elif answer.get("type") == "date":
        found = resolve_promise(answer.get("phrase", ""), today=today_ist(runtime.context.now()))
        if found.date is not None:
            entry.promise_date = found.date
    return {"entries": dump_entries(entries), "clarified": True}
