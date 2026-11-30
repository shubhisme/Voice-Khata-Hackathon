"""The ``add_customer`` intent (feature 04): "Naya customer Ramesh Yadav, Station Road,
number 98765 43210".

``extract_customer`` reads the name (required), the area and the number (both optional):
with the rules in mock mode, with the LLM (``extract_v3``) in real mode, and every LLM
value is checked in code (the name and area must occur in the utterance, the number is
always read from the utterance by code). ``clarify_add_customer`` asks when the number is
not a valid WhatsApp number, or when the name is already a confident match for a customer
("Rakesh Sharma pehle se hai, phir bhi banayein?"). ``create_customer`` writes the row.

Logs never carry the name, and the number only masked (all but the last 4 digits).
"""

from __future__ import annotations

import logging
from typing import Any, Final

from langgraph.runtime import Runtime
from langgraph.types import interrupt
from sqlalchemy import select

from app import messages, prompts
from app.graph.state import CreatedFact, CustomerDraft, TurnContext, TurnState
from app.log import mask_phone
from app.mock import rules
from app.models import Customer
from app.nodes.clarify import Answer, _pending
from app.nodes.common import language_of, prompt_values
from app.nodes.extract_entries import EXTRACT_PROMPT, name_grounded
from app.services import aliases
from app.services.llm import LlmExtraction, call_structured
from app.services.numbers import ascii_digits, tokenize
from app.services.resolve import EXACT_RULES, display_name, resolve
from app.validation import MAX_AREA_LENGTH, spoken_whatsapp_number

logger = logging.getLogger("voicekhata.customers")

MAX_NAME_LENGTH: Final = 100


def _words(text: str) -> list[str]:
    return [t.key for t in tokenize(text) if t.kind in ("word", "num")]


def _grounded(value: str, text: str) -> bool:
    """Every word of ``value`` occurs in ``text`` (case and nukta ignored)."""
    words = _words(value)
    present = set(_words(text))
    return bool(words) and all(w in present for w in words)


def _digits(value: str | None) -> str:
    return "".join(ch for ch in ascii_digits(value or "") if ch.isdigit())


def check_number(number_text: str | None, llm_number: str | None = None) -> tuple[str | None, bool]:
    """(E.164 number or None, invalid). The number is always the code's reading of the
    utterance; an LLM number that disagrees with it makes it invalid, so the graph asks."""
    if number_text is None:
        return None, llm_number is not None and bool(_digits(llm_number))
    if llm_number is not None and _digits(llm_number) != _digits(number_text):
        return None, True
    try:
        return spoken_whatsapp_number(ascii_digits(number_text)), False
    except ValueError:
        return None, True


def _duplicate(state: TurnState, runtime: Runtime[TurnContext], spoken: str) -> str | None:
    """The existing customer(s) the new name already names exactly, as "Name (Area)"."""
    db = runtime.context.db
    result = resolve(spoken, aliases.roster(db), aliases.alias_rows(db))
    exact = [c for c in result.candidates if c.rule in EXACT_RULES]
    if result.kind == "match" or exact:
        chosen = exact or list(result.candidates[:1])
        areas = {c["id"]: c["area"] for c in state.get("roster", [])}
        return ", ".join(
            c.name + (f" ({areas[c.customer_id]})" if areas.get(c.customer_id) else "")
            for c in chosen
        )
    return None


def extract_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    text = state["input_text"]
    llm = runtime.context.llm
    parsed = rules.extract_new_customer(text)
    name, area, llm_number = parsed.name, parsed.area, None
    if state.get("extraction_source") == "llm" and llm is not None:
        result = call_structured(
            llm,
            LlmExtraction,
            prompts.render(EXTRACT_PROMPT, **prompt_values(state, runtime)),
            prompts.user_message(text),
            purpose="extract",
        )
        if result is not None and result.new_customer is not None:
            proposed = result.new_customer
            name = proposed.name if name_grounded(proposed.name, text) else None
            area = proposed.area if proposed.area and _grounded(proposed.area, text) else None
            llm_number = proposed.whatsapp_number
        # No result, or no new_customer in it: the rules' reading stands.
    display = display_name(name or "")[:MAX_NAME_LENGTH]
    if not name or not display:
        return {"outcome": "add_customer_no_name", "new_customer": None}
    number, invalid = check_number(parsed.number_text, llm_number)
    draft = CustomerDraft(
        name=display,
        spoken=name,
        area=(area or None) and " ".join((area or "").split())[:MAX_AREA_LENGTH],
        whatsapp_number=number,
        number_invalid=invalid,
        duplicate_of=_duplicate(state, runtime, name),
        confirmed=False,
    )
    logger.info(
        "add customer: has_area=%s number=%s number_invalid=%s duplicate=%s",
        draft["area"] is not None,
        mask_phone(number),
        invalid,
        draft["duplicate_of"] is not None,
    )
    return {"new_customer": draft}


def needs_question(draft: CustomerDraft) -> bool:
    return draft["number_invalid"] or (draft["duplicate_of"] is not None and not draft["confirmed"])


def clarify_add_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    draft = state.get("new_customer")
    if draft is None:  # pragma: no cover - the router only sends a draft
        return {}
    draft = CustomerDraft(**draft)
    language = language_of(state)
    if draft["number_invalid"]:
        question = messages.message(messages.ASK_CUSTOMER_NUMBER, language)
        answer: Answer = interrupt(_pending(state, runtime, "customer_number", 0, question))
        if answer.get("type") == "skip":
            draft["whatsapp_number"], draft["number_invalid"] = None, False
        elif answer.get("type") == "number":
            number, invalid = check_number(answer.get("number"))
            draft["whatsapp_number"], draft["number_invalid"] = number, invalid
        else:
            return {"outcome": "cancelled"}
        return {"new_customer": draft, "clarified": True}
    question = messages.message(
        messages.ASK_DUPLICATE_CUSTOMER,
        language,
        existing=draft["duplicate_of"] or "",
        name=draft["name"],
    )
    answer = interrupt(_pending(state, runtime, "duplicate_customer", 0, question))
    if answer.get("type") != "yes":
        return {"outcome": "cancelled"}
    draft["confirmed"] = True
    return {"new_customer": draft, "clarified": True}


def create_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    db = runtime.context.db
    draft = state.get("new_customer")
    if draft is None:  # pragma: no cover - the router only sends a draft
        return {}
    number = draft["whatsapp_number"]
    if number is not None:
        taken = db.scalar(select(Customer).where(Customer.whatsapp_number == number))
        if taken is not None:
            logger.info("add customer refused: number %s already used", mask_phone(number))
            return {"outcome": "number_taken", "taken_by": taken.name}
    # No shop_id here: the tenancy guard fills it from the session's scope.
    customer = Customer(name=draft["name"], area=draft["area"], whatsapp_number=number)
    db.add(customer)
    db.flush()
    logger.info("customer created: id=%s number=%s", customer.id, mask_phone(number))
    fact = CreatedFact(
        customer_id=str(customer.id),
        customer_name=customer.name,
        customer_area=customer.area,
        has_whatsapp=number is not None,
        number_masked=mask_phone(number) or None,
    )
    return {"outcome": "customer_created", "created": [fact]}
