"""``undo_last`` and ``correct_last`` by voice ("Pichla entry hatao", "Nahi nahi, 540 tha").

Both call the feature 06 ledger services, which act on the shop's latest entry still in
effect, through the shop-scoped session, so they can never touch another shop. The
corrected amount always comes from the number parser in code. If the correction has no
amount, the node asks for it (and pauses) before writing anything.
"""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app import messages
from app.graph.state import ReversalFact, TurnContext, TurnState
from app.models import EntrySource
from app.nodes.clarify import Answer, Pending
from app.nodes.common import language_of
from app.services import ledger
from app.services.ledger import InvalidEntryError, LedgerResult, NothingToUndoError
from app.services.numbers import parse_amount


def _fact(state: TurnState, result: LedgerResult) -> ReversalFact:
    target = result.reversed_entry
    assert target is not None  # noqa: S101 - undo/correct always reverse an entry
    names = {c["id"]: c["name"] for c in state.get("roster", [])}
    replacement = result.created[1] if len(result.created) > 1 else None
    return ReversalFact(
        reversal_id=str(result.created[0].id),
        reversed_entry_id=str(target.id),
        customer_id=str(result.customer_id),
        customer_name=names.get(str(result.customer_id), ""),
        kind=target.kind.value,
        amount_paise=target.amount_paise,
        replacement_entry_id=str(replacement.id) if replacement else None,
        replacement_amount_paise=replacement.amount_paise if replacement else None,
        balance_paise=result.settlement.balance_paise,
    )


def handle_undo(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    try:
        result = ledger.undo_last(
            runtime.context.db,
            raw_text=state["input_text"],
            source=EntrySource(state["source"]),
            turn_id=uuid.UUID(state["turn_id"]),
        )
    except NothingToUndoError:
        return {"outcome": "nothing_to_undo"}
    return {"outcome": "undone", "reversal": _fact(state, result)}


def handle_correct(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    amount = parse_amount(state["input_text"])
    if amount is None:
        answer: Answer = interrupt(
            Pending(
                kind="correct_amount",
                entry_index=0,
                question=messages.message(messages.ASK_CORRECT_AMOUNT, language_of(state)),
                options=[],
                suggested_paise=None,
                asked_at=runtime.context.now().isoformat(),
                turn_id=state["turn_id"],
            )
        )
        if answer.get("type") != "amount" or "amount_paise" not in answer:
            return {"outcome": "cancelled"}
        amount = answer["amount_paise"]
    target = ledger.last_entry_in_effect(runtime.context.db)
    if target is None:
        return {"outcome": "nothing_to_undo"}
    if target.amount_paise == amount:
        return {"outcome": "correct_same", "same_amount_paise": amount}
    try:
        result = ledger.correct_last(
            runtime.context.db,
            amount,
            raw_text=state["input_text"],
            source=EntrySource(state["source"]),
            turn_id=uuid.UUID(state["turn_id"]),
        )
    except NothingToUndoError:
        return {"outcome": "nothing_to_undo"}
    except InvalidEntryError:  # out of range (the parser read a huge or zero amount)
        return {"outcome": "invalid_amount"}
    return {"outcome": "corrected", "reversal": _fact(state, result)}
