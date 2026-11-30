"""Groq LLM with structured output, plus the retry-once-then-give-up wrapper.

The LLM only classifies and extracts (AGENTS.md section 3). The schemas below have no
balance, total or sum fields, and every amount the LLM reports is re-read by the number
parser in code (``app.nodes.extract_entries``).

``StructuredLlm`` is the seam for tests: a fake implements ``invoke`` and returns canned
objects, garbage, or raises. Tests never call Groq.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any, Literal, Protocol, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from app.config import Settings
from app.graph.state import INTENTS, Intent, ListKind
from app.modes import detect_modes

logger = logging.getLogger("voicekhata.llm")

LLM_TIMEOUT_SECONDS = 15.0
ATTEMPTS = 2  # one call plus one retry

ModelT = TypeVar("ModelT", bound=BaseModel)


# --------------------------------------------------------------------------- schemas


class LlmClassification(BaseModel):
    """What ``classify_v1`` asks for."""

    model_config = ConfigDict(extra="ignore")

    intent: Intent = Field(description="One of: " + ", ".join(INTENTS))
    language: Literal["hinglish", "hindi", "marathi", "gujarati"]


class LlmItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    qty: Annotated[str, StringConstraints(pattern=r"^\d{1,6}(\.\d{1,3})?$")] | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None


class LlmEntry(BaseModel):
    """One entry as the LLM reads it. No balance, no total: code computes those."""

    model_config = ConfigDict(extra="ignore")

    customer_as_spoken: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ] = Field(description="The customer's name exactly as written in the message")
    amount_spoken: Annotated[str, StringConstraints(max_length=40)] | None = Field(
        default=None, description="The amount exactly as written, e.g. '450' or 'dedh sau'"
    )
    amount_rupees: Annotated[str, StringConstraints(pattern=r"^\d{1,7}(\.\d{1,2})?$")] | None = (
        Field(default=None, description="The same amount in rupees as digits, e.g. '150'")
    )
    direction: Literal["udhaar", "payment"] | None = None
    items: Annotated[list[LlmItem], Field(max_length=20)] = Field(default_factory=list)
    promise_phrase: Annotated[str, StringConstraints(max_length=100)] | None = None
    note: Annotated[str, StringConstraints(max_length=200)] | None = None


class LlmNewCustomer(BaseModel):
    """A customer the shopkeeper asks to add (feature 04). Every value is checked in code:
    the name and the area must occur in the message, and the number is read by code."""

    model_config = ConfigDict(extra="ignore")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] = (
        Field(description="The new customer's name exactly as written in the message")
    )
    area: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    whatsapp_number: Annotated[str, StringConstraints(max_length=25)] | None = Field(
        default=None, description="The phone number exactly as written, if any"
    )


class LlmExtraction(BaseModel):
    """What ``extract_v3`` asks for. ``extract_v1`` had ``entries`` only (at least one);
    ``extract_v2`` added ``new_customer``; ``extract_v3`` (feature 07) adds the two query
    fields. The query fields carry no number: the answers are computed by code."""

    model_config = ConfigDict(extra="ignore")

    entries: Annotated[list[LlmEntry], Field(max_length=10)] = Field(default_factory=list)
    new_customer: LlmNewCustomer | None = None
    # Feature 07. query_balance: whose balance; checked against the utterance in code.
    query_customer_as_spoken: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
        | None
    ) = Field(default=None, description="For a balance question: the name exactly as written")
    # Feature 07. query_list: which list.
    list_kind: ListKind | None = Field(
        default=None, description="For a list question: top_owed, overdue or recent_paid"
    )

    @model_validator(mode="after")
    def _not_empty(self) -> LlmExtraction:
        # An answer that read nothing fails validation, so call_structured retries once and
        # then the rules take over.
        if (
            not self.entries
            and self.new_customer is None
            and self.query_customer_as_spoken is None
            and self.list_kind is None
        ):
            raise ValueError("empty extraction")
        return self


# ---------------------------------------------------------------------------- client


class StructuredLlm(Protocol):
    def invoke(self, schema: type[BaseModel], system: str, user: str) -> object:
        """One model call that should return an instance of ``schema`` (or its dict)."""
        ...


class GroqLlm:
    """``ChatGroq`` with temperature 0, a 15 s timeout and no library retries (we retry)."""

    def __init__(self, api_key: str, model: str) -> None:
        from langchain_groq import ChatGroq  # imported lazily: mock mode never needs it
        from pydantic import SecretStr

        self._chat = ChatGroq(
            model_name=model,
            groq_api_key=SecretStr(api_key),
            temperature=0,
            request_timeout=LLM_TIMEOUT_SECONDS,
            max_retries=0,
        )

    def invoke(self, schema: type[BaseModel], system: str, user: str) -> object:
        from langchain_core.messages import HumanMessage, SystemMessage

        runnable = self._chat.with_structured_output(schema, method="function_calling")
        return runnable.invoke([SystemMessage(content=system), HumanMessage(content=user)])


def llm_from_settings(settings: Settings) -> StructuredLlm | None:
    """The real LLM when configured (key and model set, ``MOCK_MODE`` not true), else None."""
    if not detect_modes(settings).llm.is_real:
        return None
    assert settings.groq_api_key is not None  # noqa: S101 - is_real implies both are set
    assert settings.groq_llm_model is not None  # noqa: S101
    return GroqLlm(settings.groq_api_key.get_secret_value(), settings.groq_llm_model)


def call_structured(
    llm: StructuredLlm, schema: type[ModelT], system: str, user: str, *, purpose: str
) -> ModelT | None:
    """Call the model, validate against ``schema``, retry once, then give up with None.

    Any failure counts: timeout, network or API error, or output that does not validate.
    Only the failure type is logged, never the prompt, the reply or a key.
    """
    for attempt in range(1, ATTEMPTS + 1):
        try:
            raw: Any = llm.invoke(schema, system, user)
            if isinstance(raw, schema):
                return raw
            if isinstance(raw, BaseModel):
                raw = raw.model_dump()
            return schema.model_validate(raw)
        except ValidationError:
            logger.warning("llm %s attempt %d: output failed validation", purpose, attempt)
        except Exception as exc:
            logger.warning("llm %s attempt %d failed: %s", purpose, attempt, type(exc).__name__)
    return None
