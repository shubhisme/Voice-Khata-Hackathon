"""The ORM-level guard in app.tenancy, tested directly (no HTTP)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.models import Customer, Language, Shop
from app.tenancy import (
    TenancyError,
    set_shop_scope,
    shop_scoped_session,
    unscoped_session,
)


@dataclass
class Seeded:
    a: uuid.UUID
    b: uuid.UUID
    a_customer: uuid.UUID
    b_customer: uuid.UUID


def _shop(email: str) -> Shop:
    return Shop(
        email=email,
        password_hash="not-a-real-hash",
        name=email,
        owner_name="o",
        preferred_language=Language.HINDI,
    )


@pytest.fixture
def seeded(db_factory: sessionmaker[Session]) -> Seeded:
    with unscoped_session(db_factory) as db:
        a, b = _shop("a@example.com"), _shop("b@example.com")
        db.add_all([a, b])
        db.flush()
        ca, cb = Customer(shop_id=a.id, name="ca"), Customer(shop_id=b.id, name="cb")
        db.add_all([ca, cb])
        db.commit()
        return Seeded(a=a.id, b=b.id, a_customer=ca.id, b_customer=cb.id)


# ------------------------------------------------------- no scope: everything raises

UNSCOPED_READS: dict[str, Callable[[Session], object]] = {
    "select entity": lambda db: db.scalars(select(Customer)).all(),
    "select column": lambda db: db.scalars(select(Customer.name)).all(),
    "get by id": lambda db: db.get(Customer, uuid.uuid4()),
    "count": lambda db: db.scalar(select(func.count()).select_from(Customer)),
    "join only": lambda db: db.scalars(
        select(Shop).join(Customer, Customer.shop_id == Shop.id)
    ).all(),
    "subquery": lambda db: db.scalars(
        select(Shop).where(Shop.id.in_(select(Customer.shop_id)))
    ).all(),
    "core table": lambda db: db.execute(select(Customer.__table__)).all(),
    "raw sql": lambda db: db.execute(text("SELECT name FROM customers")).all(),
    "bulk update": lambda db: db.execute(update(Customer).values(name="x")),
}


@pytest.mark.parametrize("query", UNSCOPED_READS.values(), ids=UNSCOPED_READS.keys())
def test_tenant_query_without_scope_raises(
    seeded: Seeded, db_factory: sessionmaker[Session], query: Callable[[Session], object]
) -> None:
    with db_factory() as db, pytest.raises(TenancyError):
        query(db)


def test_insert_without_scope_raises(seeded: Seeded, db_factory: sessionmaker[Session]) -> None:
    with db_factory() as db:
        db.add(Customer(shop_id=seeded.a, name="sneaky"))
        with pytest.raises(TenancyError):
            db.flush()


def test_non_tenant_tables_work_without_scope(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with db_factory() as db:
        assert len(db.scalars(select(Shop)).all()) == 2
        assert db.execute(text("SELECT 1")).scalar_one() == 1


# --------------------------------------------------------------- scoped: filtered


SCOPED_READS: dict[str, Callable[[Session], set[str]]] = {
    "select entity": lambda db: {c.name for c in db.scalars(select(Customer))},
    "select column": lambda db: set(db.scalars(select(Customer.name))),
    "aliased": lambda db: {c.name for c in db.scalars(select(aliased(Customer)))},
    "join": lambda db: {
        s.name for s in db.scalars(select(Shop).join(Customer, Customer.shop_id == Shop.id))
    },
    "subquery": lambda db: set(
        db.scalars(select(Shop.name).where(Shop.id.in_(select(Customer.shop_id))))
    ),
}


@pytest.mark.parametrize("query", SCOPED_READS.values(), ids=SCOPED_READS.keys())
def test_scoped_query_never_returns_other_shops_rows(
    seeded: Seeded, db_factory: sessionmaker[Session], query: Callable[[Session], set[str]]
) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        got = query(db)
    assert got in ({"ca"}, {"a@example.com"})


def test_scoped_get_of_other_shops_id_is_none(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        assert db.get(Customer, seeded.b_customer) is None
        assert db.get(Customer, seeded.a_customer) is not None
        assert db.scalar(select(func.count()).select_from(Customer)) == 1


def test_scoped_bulk_update_touches_only_own_rows(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        db.execute(update(Customer).values(name="renamed"))
        db.commit()
    with unscoped_session(db_factory) as db:
        names = {c.shop_id: c.name for c in db.scalars(select(Customer))}
    assert names == {seeded.a: "renamed", seeded.b: "cb"}


def test_scoped_insert_fills_shop_id(seeded: Seeded, db_factory: sessionmaker[Session]) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        customer = Customer(name="new")
        db.add(customer)
        db.flush()
        assert customer.shop_id == seeded.a


def test_scoped_insert_with_other_shop_id_raises(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        db.add(Customer(shop_id=seeded.b, name="planted"))
        with pytest.raises(TenancyError):
            db.flush()


def test_scoped_session_cannot_move_a_row_to_another_shop(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        customer = db.get(Customer, seeded.a_customer)
        assert customer is not None
        customer.shop_id = seeded.b
        with pytest.raises(TenancyError):
            db.flush()


def test_scope_cannot_be_changed_or_mixed_with_escape_hatch(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with shop_scoped_session(seeded.a, db_factory) as db:
        set_shop_scope(db, seeded.a)  # same shop again is fine
        with pytest.raises(TenancyError):
            set_shop_scope(db, seeded.b)
    with unscoped_session(db_factory) as db, pytest.raises(TenancyError):
        set_shop_scope(db, seeded.a)


# ---------------------------------------------------------------- escape hatch


def test_escape_hatch_sees_every_shop(seeded: Seeded, db_factory: sessionmaker[Session]) -> None:
    with unscoped_session(db_factory) as db:
        assert {c.name for c in db.scalars(select(Customer))} == {"ca", "cb"}
        assert db.execute(text("SELECT count(*) FROM customers")).scalar_one() == 2


def test_escape_hatch_insert_requires_explicit_shop_id(
    seeded: Seeded, db_factory: sessionmaker[Session]
) -> None:
    with unscoped_session(db_factory) as db:
        db.add(Customer(name="orphan"))
        with pytest.raises(TenancyError):
            db.flush()
