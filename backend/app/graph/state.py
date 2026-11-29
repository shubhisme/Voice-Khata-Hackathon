"""The turn graph's state and the shapes the nodes pass along.

The state is a ``TypedDict`` of JSON-native values only (strings, ints, lists, dicts), so the
checkpointer can store and reload it without any custom types. ``ExtractedEntry`` is the
typed view of one entry; nodes load it with ``entries_of(state)`` and store it back with
``dump_entries``.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from app.models import Shop

if TYPE_CHECKING:
    from app.services.llm import StructuredLlm

Intent = Literal[
    "add_udhaar",
    "record_payment",
    "query_balance",
    "query_list",
    "daily_summary",
    "correct_last",
    "undo_last",
    "send_reminder",
    "set_limit",
    "add_customer",
    "clarification_answer",
    "unknown",
]
INTENTS: tuple[Intent, ...] = (
    "add_udhaar",
    "record_payment",
    "query_balance",
    "query_list",
    "daily_summary",
    "correct_last",
    "undo_last",
    "send_reminder",
    "set_limit",
    "add_customer",
    "clarification_answer",
    "unknown",
)
ENTRY_INTENTS: frozenset[str] = frozenset({"add_udhaar", "record_payment"})
# Feature 07: answered from app.services.reports. They never write and never commit.
QUERY_INTENTS: frozenset[str] = frozenset({"query_balance", "query_list", "daily_summary"})
# Classified honestly, answered with "arrives in step NN", nothing written.
NOT_YET_INTENTS: dict[str, str] = {
    "send_reminder": "09",
}
# Feature 07: the lists a query_list can ask for. Default: top_owed.
ListKind = Literal["top_owed", "overdue", "recent_paid"]
LIST_KINDS: tuple[ListKind, ...] = ("top_owed", "overdue", "recent_paid")
Direction = Literal["udhaar", "payment"]
LanguageCode = Literal["hinglish", "hindi", "marathi", "gujarati"]

# What a turn ended with. compose_reply turns it into text and cards.
Outcome = Literal[
    "saved",
    "not_found",
    "no_customer",
    "not_yet",
    "unknown",
    "ai_unavailable",
    "undone",
    "corrected",
    "nothing_to_undo",
    "correct_same",
    "invalid_amount",
    "cancelled",
    "no_pending",
    "save_failed",
    "customer_created",
    "add_customer_no_name",
    "number_taken",
    # Feature 07: read-only answers (state["report"] holds the numbers).
    "balance",
    "customer_list",
    "summary",
    # Feature 10: credit limit set.
    "limit_set",
]
# matched: one customer. ambiguous: "which one?" (or "did you mean ...?" for one candidate).
# unknown: nobody, so the graph asks "Naya customer banayein?"; new: the shopkeeper said
# yes, persist creates the customer. not_found: no usable name (an LLM name that is not in
# the utterance, or only honorifics): nothing is saved and nothing is created.
Resolution = Literal["matched", "ambiguous", "unknown", "new", "not_found"]


class Item(BaseModel):
    """One line item, the ledger's item schema (``app.services.ledger.LineItem``)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    qty: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)] | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    amount_paise: Annotated[int, Field(ge=0)] | None = None


class ExtractedEntry(BaseModel):
    """One ledger action read from the utterance.

    ``extract_entries`` fills the first block. ``resolve_customer`` (04) and
    ``resolve_dates`` (05) fill the second. The third is bookkeeping for clarifications.
    """

    model_config = ConfigDict(extra="forbid")

    # From extraction. Amounts are integer paise, always from the number parser in code.
    customer_as_spoken: str | None
    amount_paise: int | None = None
    direction: Direction | None = None
    items: list[Item] = Field(default_factory=list)
    promise_phrase: str | None = None
    note: str | None = None

    # From resolution (04 customer, 05 date).
    customer_id: uuid.UUID | None = None
    promise_date: date | None = None

    # Clarification bookkeeping (not part of the ledger row).
    resolution: Resolution | None = None
    candidate_ids: list[uuid.UUID] = Field(default_factory=list)
    # Parser and LLM disagreed: [parser paise or None, LLM paise or None].
    amount_conflict: list[int | None] | None = None
    # The LLM reported a name that does not occur in the utterance: never matched.
    name_grounded: bool = True
    # Feature 04: the spoken name's key (app.services.resolve.name_key), the name a new
    # customer would get, and whether persist stores the spoken form as an alias (set when
    # the shopkeeper confirmed which customer was meant).
    normalized_key: str | None = None
    new_customer_name: str | None = None
    remember_alias: bool = False
    # Feature 05: the shopkeeper answered "pata nahi" to the date question; the phrase is
    # kept as spoken and no date is stored.
    date_skipped: bool = False


class RosterEntry(TypedDict):
    id: str
    name: str
    area: str | None


class SavedFact(TypedDict):
    """One saved entry, for the reply. ``balance_paise`` comes from ``settle()``.
    ``customer_area`` is set only when another customer shares a word of this name."""

    entry_id: str
    customer_id: str
    customer_name: str
    customer_area: str | None
    kind: str
    amount_paise: int
    balance_paise: int
    items: list[dict[str, Any]]
    promise_phrase: str | None
    promise_date: str | None  # ISO date, resolved by code (feature 05)


class ReversalFact(TypedDict):
    reversal_id: str
    reversed_entry_id: str
    customer_id: str
    customer_name: str
    kind: str  # kind of the cancelled entry
    amount_paise: int  # amount of the cancelled entry
    replacement_entry_id: str | None
    replacement_amount_paise: int | None
    balance_paise: int


class CreatedFact(TypedDict):
    """A customer created in this turn (feature 04). The number itself is never kept here."""

    customer_id: str
    customer_name: str
    customer_area: str | None
    has_whatsapp: bool
    number_masked: str | None  # app.log.mask_phone: all but the last 4 digits hidden


class CustomerDraft(TypedDict):
    """An ``add_customer`` request, read from the utterance and checked in code."""

    name: str  # display name: honorifics stripped, own script, Roman capitalised
    spoken: str  # the name as written in the utterance
    area: str | None
    whatsapp_number: str | None  # E.164, valid, or None
    number_invalid: bool  # a number was given but is not valid: the graph asks again
    duplicate_of: str | None  # the existing customer(s) the name already names, "Name (Area)"
    confirmed: bool  # the shopkeeper said "haan" to creating it anyway


class TurnState(TypedDict, total=False):
    # Shop context (snapshot taken when the turn starts).
    shop_id: str
    shop_language: LanguageCode
    roster: list[RosterEntry]  # every customer of the shop, most recently active first
    # The turn.
    turn_id: str
    input_text: str
    source: Literal["text", "voice"]
    now_iso: str  # when the turn started (UTC)
    # Understanding.
    intent: Intent
    detected_language: LanguageCode
    extraction_source: Literal["rules", "llm", "rules_fallback"]
    entries: list[dict[str, Any]]  # ExtractedEntry, JSON form
    # Results.
    outcome: Outcome
    not_found: list[str]
    saved: list[SavedFact]
    reversal: ReversalFact | None
    created: list[CreatedFact]  # customers created by this turn (feature 04)
    new_customer: CustomerDraft | None  # the add_customer intent (feature 04)
    taken_by: str | None  # number_taken: the customer who already has that number
    same_amount_paise: int | None  # correct_same: the amount the last entry already has
    clarified: bool
    # Feature 07: which list a query_list asked for, and the report the answer node read
    # (JSON form of app.services.reports results, built by app.nodes.answer_query).
    list_kind: ListKind | None
    report: dict[str, Any] | None
    # Feature 10: credit limit warnings (entry_index, limit_paise, new_balance_paise, customer_name).
    over_limit_entries: list[dict[str, Any]] | None
    # Feature 10: set_limit intent state.
    limit_customer_as_spoken: str | None
    limit_amount_paise: int | None
    limit_customer_id: str | None
    limit_customer_name: str | None
    limit_resolution: Resolution | None
    limit_candidate_ids: list[str] | None
    limit_set_customer_name: str | None
    limit_set_amount_paise: int | None
    reply_text: str
    cards: list[dict[str, Any]]


@dataclass(frozen=True)
class TurnContext:
    """Per-run values that are never checkpointed: the scoped session, the shop, the LLM."""

    db: Session
    shop: Shop
    llm: StructuredLlm | None  # None = mock mode (rules only)
    now: Callable[[], datetime]


def entries_of(state: TurnState) -> list[ExtractedEntry]:
    return [ExtractedEntry.model_validate(raw) for raw in state.get("entries", [])]


def dump_entries(entries: list[ExtractedEntry]) -> list[dict[str, Any]]:
    return [entry.model_dump(mode="json") for entry in entries]
