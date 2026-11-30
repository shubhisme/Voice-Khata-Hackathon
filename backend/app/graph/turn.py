"""The turn contract: one shopkeeper utterance in, one reply out (docs/contracts/turn.md).

``run_turn`` is the single entry point the API calls. Since feature 03 its body runs the
LangGraph pipeline (``app.graph.engine``); the signature and ``TurnReply`` are unchanged,
and every change to the reply shape below only adds fields or card types.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from app.models import Language, Shop, Turn, utcnow
from app.tenancy import shop_scoped_session

logger = logging.getLogger("voicekhata.turn")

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


class LimitWarning(BaseModel):
    """UI redesign B-9: the entry was saved, and it pushed the customer over their credit
    limit. Both numbers are integer paise from ``credit_check`` (the limit and the new balance)."""

    limit_paise: int
    balance_paise: int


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
    # UI redesign B-9: set when this entry pushed the customer's balance over their limit.
    # The entry is saved either way. None otherwise.
    limit_warning: LimitWarning | None = None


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


class ClarificationOption(BaseModel):
    """One answer to "which customer?". ``position`` (1-based) is the number the backend
    already accepts as the answer, so a chip submits ``str(position)`` as the next turn."""

    position: int
    label: str
    area: str | None = None


class ClarificationCard(TurnCard):
    """UI redesign B-8: the graph paused with a question (``status="clarify"``). ``kind`` is
    the question's kind (``customer``, ``amount``, ``direction``, ``date``, ``new_customer``...).
    ``options`` is filled only for a "which customer?" question and is empty otherwise;
    ``reply_text`` stays the full question."""

    type: Literal["clarification"] = "clarification"
    kind: str
    options: list[ClarificationOption] = Field(default_factory=list)


def clarification_card(kind: str, options: Sequence[Mapping[str, object]]) -> ClarificationCard:
    """The card for a pending question. Pure: ``options`` are the pending question's options
    (``customer_id``, ``name``, ``area``, in the order the question lists them)."""
    chips: list[ClarificationOption] = []
    if kind == "customer":
        for n, option in enumerate(options, start=1):
            area = option.get("area")
            chips.append(
                ClarificationOption(
                    position=n,
                    label=str(option["name"]),
                    area=area if isinstance(area, str) else None,
                )
            )
    return ClarificationCard(kind=kind, options=chips)


Card = Annotated[
    EntrySavedCard
    | EntryReversedCard
    | CustomerCreatedCard
    | BalanceCard
    | CustomerListCard
    | DailySummaryCard
    | ClarificationCard,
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

    shop_id = shop.id  # read now: the engine may roll the session back, which expires ``shop``
    engine = get_turn_engine()
    reply = engine.run(db, shop, text, source=source)
    log_turn(db, shop_id, reply, engine.last_intent)
    return reply


# ------------------------------------------------------------------ conversation log (B-5)


def log_fields(reply: TurnReply) -> tuple[uuid.UUID | None, list[str]]:
    """``(customer_id, entry_ids)`` of a reply, read from its cards. Pure.

    The customer is the first card that names one. ``entry_ids`` are the ledger entries the
    turn wrote: each saved entry, and for a voice undo or correction the reversal and the
    replacement.
    """
    customer_id: uuid.UUID | None = None
    entry_ids: list[str] = []
    for card in reply.cards:
        named = getattr(card, "customer_id", None)
        if customer_id is None and isinstance(named, uuid.UUID):
            customer_id = named
        if isinstance(card, EntrySavedCard):
            entry_ids.append(str(card.entry_id))
        elif isinstance(card, EntryReversedCard):
            entry_ids.append(str(card.reversal_entry_id))
            if card.replacement_entry_id is not None:
                entry_ids.append(str(card.replacement_entry_id))
    return customer_id, entry_ids


def log_turn(db: Session, shop_id: uuid.UUID, reply: TurnReply, intent: str | None) -> None:
    """Append one ``turns`` row for this message, in its own session and commit.

    Never raises and never changes the reply: a failure is logged by exception type only
    (the text is the shopkeeper's own words and is never logged). ``db`` is used only to find
    the engine to write through; its transaction is not touched.
    """
    try:
        customer_id, entry_ids = log_fields(reply)
        factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
        with shop_scoped_session(shop_id, factory) as session:
            session.add(
                Turn(
                    turn_id=reply.turn_id,
                    source=reply.source,
                    input_text=reply.input_text,
                    reply_text=reply.reply_text,
                    reply_language=reply.reply_language,
                    status=reply.status,
                    intent=intent,
                    customer_id=customer_id,
                    entry_ids=entry_ids,
                    created_at=utcnow(),
                )
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001 - a log failure must never fail the turn
        logger.warning("turn log write failed: %s", type(exc).__name__)
