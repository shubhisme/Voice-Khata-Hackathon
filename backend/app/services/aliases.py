"""Aliases and the resolver's inputs, read and written through a shop-scoped session.

``app.services.resolve`` is pure; this module feeds it. Every function needs a session
scoped to one shop (``TenantDb`` or ``shop_scoped_session``) and raises ``TenancyError``
otherwise, so resolution only ever sees the current shop's customers and aliases. Functions
flush but never commit: the caller owns the transaction (a turn commits only if it saved).

Replacement policy: one key points at one customer per shop. Remembering a key that already
points at another customer **replaces** that row (the latest confirmation wins).
"""

from __future__ import annotations

import uuid
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AliasSource, Customer, CustomerAlias
from app.services.ledger import NotFoundError
from app.services.resolve import AliasRow, RosterCustomer, name_key
from app.tenancy import TenancyError, get_shop_scope

MAX_DISPLAY: Final = 100


def _require_scope(db: Session) -> None:
    if get_shop_scope(db) is None:
        raise TenancyError("alias calls need a session scoped to one shop")


def roster(db: Session) -> list[RosterCustomer]:
    """Every customer of the scoped shop, for ``resolve``."""
    _require_scope(db)
    rows = db.scalars(select(Customer).order_by(Customer.created_at, Customer.id))
    return [RosterCustomer(id=str(c.id), name=c.name, area=c.area) for c in rows]


def alias_rows(db: Session) -> list[AliasRow]:
    """Every alias of the scoped shop, for ``resolve``."""
    _require_scope(db)
    rows = db.scalars(select(CustomerAlias).order_by(CustomerAlias.created_at))
    return [
        AliasRow(id=str(a.id), customer_id=str(a.customer_id), alias_key=a.alias_key) for a in rows
    ]


def _customer(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.id == customer_id))
    if customer is None:
        raise NotFoundError("customer not found")
    return customer


def remember(
    db: Session, customer_id: uuid.UUID, spoken: str, source: AliasSource
) -> CustomerAlias | None:
    """Store ``spoken``'s key as an alias of the customer, replacing any other customer's
    alias with the same key. None when the spoken form has no name left to remember."""
    _require_scope(db)
    _customer(db, customer_id)  # same shop only: another shop's customer is "not found"
    key = name_key(spoken)
    if not key or len(key) > MAX_DISPLAY:
        return None
    display = " ".join(spoken.split())[:MAX_DISPLAY]
    existing = db.scalar(select(CustomerAlias).where(CustomerAlias.alias_key == key))
    if existing is not None:
        if existing.customer_id == customer_id:
            return existing
        db.delete(existing)
        db.flush()  # free the (shop, key) slot before the new row is inserted
    alias = CustomerAlias(
        customer_id=customer_id, alias_key=key, alias_display=display, source=source
    )
    db.add(alias)
    db.flush()
    return alias


def for_customer(db: Session, customer_id: uuid.UUID) -> list[CustomerAlias]:
    _require_scope(db)
    _customer(db, customer_id)
    query = (
        select(CustomerAlias)
        .where(CustomerAlias.customer_id == customer_id)
        .order_by(CustomerAlias.created_at, CustomerAlias.id)
    )
    return list(db.scalars(query))


def by_customer(db: Session) -> dict[uuid.UUID, list[CustomerAlias]]:
    """All of the shop's aliases, grouped by customer (one query, for the customers page)."""
    _require_scope(db)
    grouped: dict[uuid.UUID, list[CustomerAlias]] = {}
    for alias in db.scalars(
        select(CustomerAlias).order_by(CustomerAlias.created_at, CustomerAlias.id)
    ):
        grouped.setdefault(alias.customer_id, []).append(alias)
    return grouped


def get(db: Session, customer_id: uuid.UUID, alias_id: uuid.UUID) -> CustomerAlias:
    _require_scope(db)
    alias = db.scalar(
        select(CustomerAlias).where(
            CustomerAlias.id == alias_id, CustomerAlias.customer_id == customer_id
        )
    )
    if alias is None:
        raise NotFoundError("alias not found")
    return alias


def forget(db: Session, customer_id: uuid.UUID, alias_id: uuid.UUID) -> None:
    """Delete one alias of the customer. Another customer's or shop's alias is not found."""
    db.delete(get(db, customer_id, alias_id))
    db.flush()
