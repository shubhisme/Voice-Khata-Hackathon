"""The turn contract: one shopkeeper utterance in, one reply out (docs/contracts/turn.md).

``run_turn`` is the single entry point the API calls. Feature 03 replaces only its body with
the LangGraph pipeline; the signature and ``TurnReply`` stay backwards-compatible.

Today the body is an honest stub: it echoes what it received, says that understanding
arrives in step 03, and writes nothing.
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app import messages
from app.models import Language, Shop

TurnSource = Literal["text", "voice"]
TurnStatus = Literal["stub", "ok", "clarify", "error"]


class TurnCard(BaseModel):
    """Placeholder base for structured cards (saved entry with an Undo action, balance,
    summary...). It has no variants yet, so ``TurnReply.cards`` is always empty today.

    Pydantic cannot build a discriminated union of zero variants. When features 03, 06 and 07
    add the first typed cards, each becomes a subclass with ``type: Literal["..."]`` and the
    annotation below turns into ``Annotated[A | B, Field(discriminator="type")]``. That only
    adds JSON shapes: clients must ignore a card whose ``type`` they do not know.
    """

    model_config = ConfigDict(extra="allow")

    type: str


class TurnReply(BaseModel):
    turn_id: uuid.UUID
    # Exactly what was received: no trimming, no Unicode normalisation, no case change.
    input_text: str
    source: TurnSource
    # In the shop's language (reply_language), written in that language's script.
    reply_text: str
    reply_language: Language
    status: TurnStatus
    cards: list[TurnCard] = Field(default_factory=list)


def run_turn(db: Session, shop: Shop, text: str, *, source: TurnSource) -> TurnReply:
    """Handle one utterance for ``shop``. ``db`` is scoped to that shop.

    ``text`` is passed through byte for byte; the caller has already rejected empty and
    over-long input. STUB (feature 02): replies with a labelled stub and writes nothing.
    Feature 03 replaces this body with the graph.
    """
    del db  # the stub touches no table
    language = shop.preferred_language
    return TurnReply(
        turn_id=uuid.uuid4(),
        input_text=text,
        source=source,
        reply_text=messages.message(messages.STUB_REPLY, language, text=text),
        reply_language=language,
        status="stub",
    )
