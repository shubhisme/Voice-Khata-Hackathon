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


class BalanceEntryLine(BaseModel):
    """One of the last 5 entries on a balance card, newest first (reversals included)."""

    entry_id: uuid.UUID
    kind: Literal["udhaar", "payment", "reversal"]
    amount_paise: int
    effect_paise: int  # signed effect on the balance, computed by the backend
    day: date  # Asia/Kolkata calendar day
    day_display: str  # "28 Nov, Sat"
    reversed: bool = False  # a later reversal cancelled it
    items: list[dict[str, Any]] = Field(default_factory=list)
    # Feature 08: the customer's WhatsApp answer (green tick / red flag). None: no answer yet.
    confirmation: Literal["verified", "disputed"] | None = None


class BalanceCard(TurnCard):
    """Feature 07: one customer's balance. Every number comes from ``settle()``."""

    type: Literal["balance"] = "balance"
    customer_id: uuid.UUID
    customer_name: str
    customer_area: str | None = None
    balance_paise: int  # positive: owes; negative: advance
    outstanding_paise: int = 0
    credit_paise: int = 0
    next_promise_date: date | None = None  # earliest promise date among open udhaar
    next_promise_date_display: str | None = None
    overdue: bool = False  # an open udhaar's promise date is before today
    overdue_paise: int = 0
    days_late: int = 0
    last_entries: list[BalanceEntryLine] = Field(default_factory=list)
    # Feature 10 fills this (the reliability badge). None until then; the web hides it.
    reliability: dict[str, Any] | None = None
    # Feature 08: the reason when the customer's latest WhatsApp message could not be
    # delivered ("no_number", "63016 outside_24h_window", ...). None when it was fine.
    whatsapp_undeliverable_reason: str | None = None


class ListRow(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    customer_area: str | None = None
    amount_paise: int
    days_late: int | None = None  # overdue only
    # overdue: the earliest passed promise date; recent_paid: the payment's day.
    day: date | None = None
    day_display: str | None = None


class CustomerListCard(TurnCard):
    """Feature 07: a ranked list. ``top_owed`` by outstanding, ``overdue`` by days late,
    ``recent_paid`` newest first. Empty ``rows`` is the friendly empty state."""

    type: Literal["customer_list"] = "customer_list"
    kind: Literal["top_owed", "overdue", "recent_paid"]
    rows: list[ListRow] = Field(default_factory=list)


class DailySummaryCard(TurnCard):
    """Feature 07: today's (Asia/Kolkata) totals. Reversed entries do not count; correction
    replacements do. ``total_*`` are the shop's totals now, from ``settle()``."""

    type: Literal["daily_summary"] = "daily_summary"
    day: date
    day_display: str
    given_today_paise: int
    returned_today_paise: int
    net_change_paise: int
    total_outstanding_paise: int
    total_credit_paise: int = 0
    top_pending: list[ListRow] = Field(default_factory=list)


Card = Annotated[
    EntrySavedCard
    | EntryReversedCard
    | CustomerCreatedCard
    | BalanceCard
    | CustomerListCard
    | DailySummaryCard,
    Field(discriminator="type"),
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
