"""``/api/customers``: minimal tenant-scoped customer resource. No DELETE of customers.

Every query here runs on ``TenantDb``, so it only ever sees the logged-in shop's rows.
Another shop's customer id therefore returns 404, never 403.

Feature 04 adds ``/api/customers/{id}/aliases``: list, add (manual), get and DELETE the
remembered spoken names. Aliases are not ledger rows, so they may be deleted.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentShop, TenantDb
from app.api.schemas import (
    AliasBrief,
    AliasCreateIn,
    AliasOut,
    CustomerCreateIn,
    CustomerOut,
    CustomerPatchIn,
    CustomerSummaryOut,
    ReliabilityOut,
)
from app.clock import now_utc
from app.models import AliasSource, Customer, CustomerAlias, Shop
from app.services import aliases, ledger, reports
from app.services.customer_summary import effective_limit_paise, is_over_limit
from app.services.dates import today_ist
from app.services.reliability import ReliabilityBadge
from app.services.settlement import Settlement, settle

router = APIRouter(prefix="/api/customers", tags=["customers"])

DUPLICATE_NUMBER = "another customer of this shop already has this WhatsApp number"


def _get_or_404(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.id == customer_id))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer not found")
    return customer


def _number_taken(db: Session, number: str | None, *, exclude: uuid.UUID | None = None) -> bool:
    if number is None:
        return False
    query = select(Customer.id).where(Customer.whatsapp_number == number)
    if exclude is not None:
        query = query.where(Customer.id != exclude)
    return db.scalar(query) is not None


def _commit_or_409(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_NUMBER) from exc


@router.get("")
def list_customers(db: TenantDb, shop: CurrentShop) -> list[CustomerOut]:
    customers = db.scalars(select(Customer).order_by(Customer.name, Customer.id)).all()
    return [CustomerOut.of(c, shop) for c in customers]


def _summary_row(
    customer: Customer,
    shop: Shop,
    result: Settlement,
    names: list[CustomerAlias],
    reliability: ReliabilityOut | None = None,
) -> CustomerSummaryOut:
    limit = effective_limit_paise(customer, shop)
    return CustomerSummaryOut(
        id=customer.id,
        name=customer.name,
        area=customer.area,
        preferred_language=customer.preferred_language,
        effective_language=customer.preferred_language or shop.preferred_language,
        balance_paise=result.balance_paise,
        outstanding_paise=result.outstanding_paise,
        credit_paise=result.credit_paise,
        credit_limit_paise=limit,
        limit_is_default=customer.credit_limit_paise is None,
        over_limit=is_over_limit(result.balance_paise, limit),
        has_whatsapp=customer.whatsapp_number is not None,
        aliases=[
            AliasBrief(id=a.id, alias_display=a.alias_display, source=a.source) for a in names
        ],
        reliability=reliability,
    )


@router.get("/summary")
def summary(db: TenantDb, shop: CurrentShop) -> list[CustomerSummaryOut]:
    """Customers with balance, credit and over-limit state. Every number comes from
    ``settle()`` (via ``ledger.balances_for_all``); the web page only formats it."""
    customers = db.scalars(select(Customer).order_by(Customer.name, Customer.id)).all()
    settlements = ledger.balances_for_all(db)
    remembered = aliases.by_customer(db)
    empty = settle([])
    # One pass over the shop's entries and confirmations (no query per customer). A customer
    # with no entries has no score here: reliability_for_all leaves them out, so they are "new".
    scores = reports.reliability_for_all(db, today_ist(now_utc()))
    new = ReliabilityOut(badge=ReliabilityBadge.NEW, score=None)
    return [
        _summary_row(
            c,
            shop,
            settlements.get(c.id, empty),
            remembered.get(c.id, []),
            ReliabilityOut.of(scores[c.id]) if c.id in scores else new,
        )
        for c in customers
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerCreateIn, db: TenantDb, shop: CurrentShop) -> CustomerOut:
    if _number_taken(db, body.whatsapp_number):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_NUMBER)
    # No shop_id here: the tenancy guard fills it from the session scope on flush.
    customer = Customer(
        name=body.name,
        area=body.area,
        whatsapp_number=body.whatsapp_number,
        preferred_language=body.preferred_language,
        credit_limit_paise=body.credit_limit_paise,
    )
    db.add(customer)
    _commit_or_409(db)
    return CustomerOut.of(customer, shop)


@router.get("/{customer_id}")
def get_customer(customer_id: uuid.UUID, db: TenantDb, shop: CurrentShop) -> CustomerOut:
    return CustomerOut.of(_get_or_404(db, customer_id), shop)


@router.patch("/{customer_id}")
def update_customer(
    customer_id: uuid.UUID, body: CustomerPatchIn, db: TenantDb, shop: CurrentShop
) -> CustomerOut:
    customer = _get_or_404(db, customer_id)
    changes = body.model_dump(include=body.model_fields_set)
    if "name" in changes and changes["name"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="name cannot be null"
        )
    if "whatsapp_number" in changes and _number_taken(
        db, changes["whatsapp_number"], exclude=customer.id
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_NUMBER)
    for field, value in changes.items():
        setattr(customer, field, value)
    _commit_or_409(db)
    return CustomerOut.of(customer, shop)


# ------------------------------------------------------------------ aliases (04)


def _alias_404(exc: ledger.NotFoundError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/{customer_id}/aliases")
def list_aliases(customer_id: uuid.UUID, db: TenantDb) -> list[AliasOut]:
    try:
        return [AliasOut.of(a) for a in aliases.for_customer(db, customer_id)]
    except ledger.NotFoundError as exc:
        raise _alias_404(exc) from exc


@router.post("/{customer_id}/aliases", status_code=status.HTTP_201_CREATED)
def add_alias(customer_id: uuid.UUID, body: AliasCreateIn, db: TenantDb) -> AliasOut:
    """A manual alias. If its key already points at another customer, this one replaces it
    (the latest confirmation wins, as for clarifications)."""
    try:
        alias = aliases.remember(db, customer_id, body.alias, AliasSource.MANUAL)
    except ledger.NotFoundError as exc:
        raise _alias_404(exc) from exc
    if alias is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="the alias has no name left after honorifics are removed",
        )
    db.commit()
    return AliasOut.of(alias)


@router.get("/{customer_id}/aliases/{alias_id}")
def get_alias(customer_id: uuid.UUID, alias_id: uuid.UUID, db: TenantDb) -> AliasOut:
    try:
        return AliasOut.of(aliases.get(db, customer_id, alias_id))
    except ledger.NotFoundError as exc:
        raise _alias_404(exc) from exc


@router.delete("/{customer_id}/aliases/{alias_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alias(customer_id: uuid.UUID, alias_id: uuid.UUID, db: TenantDb) -> None:
    try:
        aliases.forget(db, customer_id, alias_id)
    except ledger.NotFoundError as exc:
        raise _alias_404(exc) from exc
    db.commit()
