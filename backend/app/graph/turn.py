"""The turn contract: one shopkeeper utterance in, one reply out (docs/contracts/turn.md).

``run_turn`` is the single entry point the API calls. Since feature 03 its body runs the
LangGraph pipeline (``app.graph.engine``); the signature and ``TurnReply`` are unchanged,
and every change to the reply shape below only adds fields or card types.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.models import Language, Shop

TurnSource = Literal["text", "voice"]
TurnStatus = Literal["stub", "ok", "clarify", "error"]


class TurnCard(BaseModel):
    """Base for structured cards. Each card type is a subclass with ``type: Literal[...]``;
    ``TurnReply.cards`` is a discriminated union of them. Clients must ignore a card whose
    ``type`` they do not know, and unknown fields."""

    model_config = ConfigDict(extra="allow")

    type: str


class UndoAction(BaseModel):
    """How the web app undoes a saved entry: a JSON ``POST`` to ``path`` (feature 06 API)."""

    method: Literal["POST"] = "POST"
    path: str


class EntrySavedCard(TurnCard):
    """One saved udhaar or payment. ``balance_paise`` is the customer's balance from
    ``settle()`` after the whole turn was saved (positive: owes; negative: advance)."""

    type: Literal["entry_saved"] = "entry_saved"
    entry_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    kind: Literal["udhaar", "payment"]
    amount_paise: int
    balance_paise: int
    items: list[dict[str, Any]] = Field(default_factory=list)
    promise_phrase: str | None = None
    # Feature 05: the date code resolved from the phrase, and "28 Nov, Sat" for display (the
    # same in every language). None when there is no phrase or the shopkeeper skipped it.
    promise_date: date | None = None
    promise_date_display: str | None = None
    undo: UndoAction
    # Feature 04: the customer's area, set only when another customer of the shop shares a
    # word of this name ("Rakesh Sharma" / "Sunita Sharma"), so the shopkeeper sees which one.
    customer_area: str | None = None


class EntryReversedCard(TurnCard):
    """An entry cancelled by voice: undo (a reversal) or correction (a reversal plus a
    replacement with the new amount)."""

    type: Literal["entry_reversed"] = "entry_reversed"
    reversal_entry_id: uuid.UUID
    reversed_entry_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str
    kind: Literal["udhaar", "payment"]  # kind of the cancelled entry
    amount_paise: int  # amount of the cancelled entry
    replacement_entry_id: uuid.UUID | None = None
    replacement_amount_paise: int | None = None
    balance_paise: int


class CustomerCreatedCard(TurnCard):
    """A customer created by this turn (feature 04): after "Naya customer banayein?" was
    answered "haan", or by the ``add_customer`` intent. The number itself is not sent back."""

    type: Literal["customer_created"] = "customer_created"
    customer_id: uuid.UUID
    customer_name: str
    customer_area: str | None = None
    has_whatsapp: bool = False


Card = Annotated[
    EntrySavedCard | EntryReversedCard | CustomerCreatedCard, Field(discriminator="type")
]


class TurnReply(BaseModel):
    # One per turn. A turn that paused for a clarification keeps its turn_id when resumed.
    turn_id: uuid.UUID
    # Exactly what was received: no trimming, no Unicode normalisation, no case change.
    input_text: str
    source: TurnSource
    # In the shop's language (reply_language), written in that language's script.
    reply_text: str
    reply_language: Language
    status: TurnStatus
    cards: list[Card] = Field(default_factory=list)


def run_turn(db: Session, shop: Shop, text: str, *, source: TurnSource) -> TurnReply:
    """Handle one utterance for ``shop``. ``db`` is scoped to that shop.

    ``text`` is passed through byte for byte; the caller has already rejected empty and
    over-long input. Runs the turn graph (feature 03), which saves all of the turn's entries
    in one transaction or none, and may pause with a clarifying question (``status="clarify"``)
    that the shop's next message answers.
    """
    from app.graph.engine import get_turn_engine  # the engine imports this module

    return get_turn_engine().run(db, shop, text, source=source)
