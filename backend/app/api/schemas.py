"""Request and response bodies. Money is integer paise. Unknown fields are ignored, so a
client-sent ``shop_id`` (or ``timezone``) has no effect."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.models import (
    AliasSource,
    Customer,
    CustomerAlias,
    EntryKind,
    EntrySource,
    Language,
    OutboundStatus,
    Shop,
)
from app.security import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.services.ledger import MAX_ENTRY_PAISE, MAX_ITEMS, LedgerAction, LineItem
from app.services.reliability import ReliabilityBadge, ReliabilityScore
from app.validation import (
    MAX_EMAIL_LENGTH,
    clean_name,
    normalize_area,
    normalize_email,
    normalize_upi_id,
    normalize_whatsapp_number,
)

# ₹10 crore. Far above any kirana limit, and well inside JavaScript's safe integer range.
MAX_LIMIT_PAISE = 10_000_000_000

Email = Annotated[str, Field(max_length=MAX_EMAIL_LENGTH + 64), AfterValidator(normalize_email)]
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)]
LoginPassword = Annotated[str, Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)]
Name = Annotated[str, StringConstraints(max_length=200), AfterValidator(clean_name)]
UpiId = Annotated[str | None, Field(max_length=300), AfterValidator(normalize_upi_id)]
WhatsappNumber = Annotated[
    str | None, Field(max_length=40), AfterValidator(normalize_whatsapp_number)
]
Area = Annotated[str | None, Field(max_length=200), AfterValidator(normalize_area)]
Paise = Annotated[int, Field(ge=0, le=MAX_LIMIT_PAISE, strict=True)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=False)


class SignupIn(RequestModel):
    email: Email
    password: Password
    shop_name: Name
    owner_name: Name
    preferred_language: Language


class LoginIn(RequestModel):
    email: Annotated[str, Field(max_length=MAX_EMAIL_LENGTH + 64)]
    password: LoginPassword


class ShopPatchIn(RequestModel):
    """Only the fields sent are changed. ``timezone`` is not editable."""

    name: Name | None = None
    owner_name: Name | None = None
    preferred_language: Language | None = None
    upi_id: UpiId = None
    default_credit_limit_paise: Paise | None = None


class ShopOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    owner_name: str
    preferred_language: Language
    upi_id: str | None
    default_credit_limit_paise: int
    timezone: str
    created_at: datetime

    @classmethod
    def of(cls, shop: Shop) -> ShopOut:
        return cls(
            id=shop.id,
            email=shop.email,
            name=shop.name,
            owner_name=shop.owner_name,
            preferred_language=shop.preferred_language,
            upi_id=shop.upi_id,
            default_credit_limit_paise=shop.default_credit_limit_paise,
            timezone=shop.timezone,
            created_at=shop.created_at,
        )


class CustomerCreateIn(RequestModel):
    name: Name
    area: Area = None
    whatsapp_number: WhatsappNumber = None
    preferred_language: Language | None = None
    credit_limit_paise: Paise | None = None


class CustomerPatchIn(RequestModel):
    """Only the fields sent are changed; ``null`` clears the optional ones."""

    name: Name | None = None
    area: Area = None
    whatsapp_number: WhatsappNumber = None
    preferred_language: Language | None = None
    credit_limit_paise: Paise | None = None


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    area: str | None
    whatsapp_number: str | None
    preferred_language: Language | None
    # The customer's language, or the shop's when the customer has none.
    effective_language: Language
    credit_limit_paise: int | None
    created_at: datetime

    @classmethod
    def of(cls, customer: Customer, shop: Shop) -> CustomerOut:
        return cls(
            id=customer.id,
            name=customer.name,
            area=customer.area,
            whatsapp_number=customer.whatsapp_number,
            preferred_language=customer.preferred_language,
            effective_language=customer.preferred_language or shop.preferred_language,
            credit_limit_paise=customer.credit_limit_paise,
            created_at=customer.created_at,
        )


class AliasCreateIn(RequestModel):
    """A manual alias: a spoken form ("Sharma ji", "शर्मा काका") for this customer."""

    alias: Name


class AliasOut(BaseModel):
    """A remembered spoken name (feature 04). ``alias_key`` is what lookups compare."""

    id: uuid.UUID
    customer_id: uuid.UUID
    alias_display: str
    alias_key: str
    source: AliasSource
    created_at: datetime

    @classmethod
    def of(cls, alias: CustomerAlias) -> AliasOut:
        return cls(
            id=alias.id,
            customer_id=alias.customer_id,
            alias_display=alias.alias_display,
            alias_key=alias.alias_key,
            source=alias.source,
            created_at=alias.created_at,
        )


class AliasBrief(BaseModel):
    id: uuid.UUID
    alias_display: str
    source: AliasSource


class ReliabilityOut(BaseModel):
    """A customer's reliability badge and 0 to 100 score (feature 10); ``score`` is null for
    a "new" customer. Computed by ``app.services.reliability``, never in the browser."""

    badge: ReliabilityBadge
    score: int | None

    @classmethod
    def of(cls, result: ReliabilityScore) -> ReliabilityOut:
        return cls(badge=result.badge, score=result.score)


class CustomerSummaryOut(BaseModel):
    """One row of the read-only customers page. Every number is computed by the backend
    (``settle()``); the web page only formats it. The WhatsApp number itself is not sent."""

    id: uuid.UUID
    name: str
    area: str | None
    preferred_language: Language | None
    effective_language: Language
    # Positive: the customer owes. Negative: an advance (= -credit_paise).
    balance_paise: int
    outstanding_paise: int
    credit_paise: int
    # The customer's own limit, or the shop default.
    credit_limit_paise: int
    limit_is_default: bool
    over_limit: bool  # balance strictly above the limit
    has_whatsapp: bool
    # Feature 04: remembered spoken names, each removable on the customers page.
    aliases: list[AliasBrief] = Field(default_factory=list)
    # UI redesign (B-2): null only if it could not be computed.
    reliability: ReliabilityOut | None = None


# --------------------------------------------------------------------------- ledger

EntryPaise = Annotated[int, Field(strict=True, gt=0, le=MAX_ENTRY_PAISE)]


class EntryCreateIn(RequestModel):
    """Structured create. ``source`` is always ``api``; reversals are not creatable here."""

    customer_id: uuid.UUID
    kind: Literal["udhaar", "payment"]
    amount_paise: EntryPaise
    items: Annotated[list[LineItem], Field(max_length=MAX_ITEMS)] | None = None
    promise_date: date | None = None
    promise_phrase: Annotated[str, Field(max_length=200)] | None = None
    raw_text: Annotated[str, Field(max_length=2000)] | None = None
    note: Annotated[str, Field(max_length=500)] | None = None


class CorrectLastIn(RequestModel):
    amount_paise: EntryPaise


class EntryOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    kind: EntryKind
    amount_paise: int  # always > 0
    # Signed effect on the balance: + udhaar, - payment, a reversal the opposite of its target.
    effect_paise: int
    reverses_entry_id: uuid.UUID | None
    replaces_entry_id: uuid.UUID | None
    reversed_by_entry_id: uuid.UUID | None
    raw_text: str | None
    items: list[dict[str, Any]] | None
    promise_date: date | None
    promise_phrase: str | None
    note: str | None
    source: EntrySource
    turn_id: uuid.UUID | None
    seq_in_turn: int
    created_at: datetime
    # Feature 08: the customer's WhatsApp answer, from the latest confirmation event.
    confirmation: Literal["verified", "disputed"] | None = None
    # UI redesign (B-3, B-4). All default to null, so old clients and tests are unaffected.
    customer_name: str | None = None
    customer_area: str | None = None
    # The customer's balance right after this entry (ledger order, ``settle()``). Only set by
    # ``GET /api/entries?customer_id=...``; null elsewhere.
    balance_after_paise: int | None = None
    # Status of the latest confirmation or correction WhatsApp message about this entry.
    # One of queued, sent, delivered, undeliverable, failed (OutboundStatus), or null.
    whatsapp_status: OutboundStatus | None = None
    whatsapp_reason: str | None = None


class AllocationOut(BaseModel):
    payment_entry_id: uuid.UUID
    udhaar_entry_id: uuid.UUID
    amount_paise: int


class OpenUdhaarOut(BaseModel):
    entry_id: uuid.UUID
    amount_paise: int
    paid_paise: int
    remaining_paise: int
    created_at: datetime
    promise_date: date | None


class BalanceOut(BaseModel):
    customer_id: uuid.UUID
    # Positive: the customer owes. Negative: the customer has an advance (= -credit_paise).
    balance_paise: int
    outstanding_paise: int
    credit_paise: int
    open_udhaar: list[OpenUdhaarOut]  # oldest first
    settled_udhaar_ids: list[uuid.UUID]
    last_entries: list[EntryOut]  # newest first, at most 5


class EntryCreatedOut(BaseModel):
    entry: EntryOut
    # How this entry was settled: what a payment paid off, or the credit an udhaar used.
    allocations: list[AllocationOut]
    balance: BalanceOut


class LedgerActionOut(BaseModel):
    action: LedgerAction
    created: list[EntryOut]
    reversed_entry: EntryOut | None
    balance: BalanceOut
