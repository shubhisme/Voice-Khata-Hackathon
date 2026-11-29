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
# Classified honestly, answered with "arrives in step NN", nothing written.
NOT_YET_INTENTS: dict[str, str] = {
    "query_balance": "07",
    "query_list": "07",
    "daily_summary": "07",
    "send_reminder": "09",
    "set_limit": "10",
    "add_customer": "04",
}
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
]
Resolution = Literal["matched", "ambiguous", "not_found"]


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
    canonical_spoken: str | None = None  # for alias storage after clarification (04)
    # Parser and LLM disagreed: [parser paise or None, LLM paise or None].
    amount_conflict: list[int | None] | None = None
    # The LLM reported a name that does not occur in the utterance: never matched.
    name_grounded: bool = True


class RosterEntry(TypedDict):
    id: str
    name: str
    area: str | None
    aliases: list[str]  # learned alternative names (feature 04)


class SavedFact(TypedDict):
    """One saved entry, for the reply. ``balance_paise`` comes from ``settle()``."""

    entry_id: str
    customer_id: str
    customer_name: str
    kind: str
    amount_paise: int
    balance_paise: int
    items: list[dict[str, Any]]
    promise_phrase: str | None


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
    same_amount_paise: int | None  # correct_same: the amount the last entry already has
    clarified: bool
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
