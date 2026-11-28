"""Tenant isolation at the ORM layer. Fails closed.

Every SQLAlchemy ``Session`` in the process carries one of three states in ``session.info``:

* **scoped** to one shop (``set_shop_scope``). Every ORM statement that touches a
  ``ShopScoped`` model gets ``WHERE shop_id = <scope>`` added through
  ``with_loader_criteria``. That includes joins, subqueries, relationship loads and ORM
  bulk UPDATE/DELETE. New ``ShopScoped`` rows get ``shop_id`` from the scope.
* **unscoped**, the escape hatch (``unscoped_session``). Nothing is filtered. Callers must
  set ``shop_id`` themselves.
* **neither** (the default). Any statement or flush that touches a ``ShopScoped`` table
  raises ``TenancyError``. There are no silent unscoped reads.

Request handlers get a scoped session through ``app.api.deps.tenant_db``, with the shop
taken from the session cookie, never from the client.

Rules for code that touches tenant tables:
* Query through ORM entities (``select(Customer)``). Raw ``text()`` SQL naming a tenant
  table raises outside the escape hatch. Core table references such as
  ``select(Customer.__table__)`` raise on a session with no scope, but on a scoped
  session ``with_loader_criteria`` cannot filter them, so do not write them.
* ``unscoped_session()`` is only for trusted system contexts that have no logged-in shop:
  the seed hook, the worker (to find work across shops, then it should scope per shop with
  ``shop_scoped_session``), and the Twilio webhook (feature 08), which must map an inbound
  number to a shop before it can scope. Never use it in a route that serves a logged-in
  shop. Grep for ``unscoped_session(`` to audit every use.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any, cast

from sqlalchemy import Table, event
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker, with_loader_criteria
from sqlalchemy.sql import util as sql_util
from sqlalchemy.sql.elements import ClauseElement, TextClause

from app.db import get_sessionmaker
from app.models.base import Base, ShopScoped

SHOP_SCOPE_KEY = "voicekhata.shop_scope"
UNSCOPED_KEY = "voicekhata.unscoped"


class TenancyError(RuntimeError):
    """A tenant table was touched without a shop scope, or across scopes. A bug, not a 4xx."""


# --------------------------------------------------------------------------- scope state


def set_shop_scope(session: Session, shop_id: uuid.UUID) -> None:
    """Scope ``session`` to one shop. A session is scoped at most once, to one shop."""
    if session.info.get(UNSCOPED_KEY):
        raise TenancyError("cannot scope an unscoped (escape-hatch) session")
    existing = session.info.get(SHOP_SCOPE_KEY)
    if existing is not None and existing != shop_id:
        raise TenancyError("session is already scoped to a different shop")
    session.info[SHOP_SCOPE_KEY] = shop_id


def get_shop_scope(session: Session) -> uuid.UUID | None:
    scope = session.info.get(SHOP_SCOPE_KEY)
    return scope if isinstance(scope, uuid.UUID) else None


def is_unscoped(session: Session) -> bool:
    return bool(session.info.get(UNSCOPED_KEY))


def _default_factory() -> sessionmaker[Session]:
    return get_sessionmaker()


@contextmanager
def unscoped_session(factory: sessionmaker[Session] | None = None) -> Iterator[Session]:
    """ESCAPE HATCH: a session that sees every shop's rows.

    Allowed callers only: seed, worker, Twilio webhook shop matching. See module docstring.
    The caller commits; the session is closed (and uncommitted work rolled back) on exit.
    """
    session = (factory or _default_factory())()
    session.info[UNSCOPED_KEY] = True
    try:
        yield session
    finally:
        session.close()


@contextmanager
def shop_scoped_session(
    shop_id: uuid.UUID, factory: sessionmaker[Session] | None = None
) -> Iterator[Session]:
    """A session scoped to ``shop_id``, for system code acting on behalf of one shop."""
    session = (factory or _default_factory())()
    set_shop_scope(session, shop_id)
    try:
        yield session
    finally:
        session.close()


# ------------------------------------------------------------------------------- guard


def _tenant_tables() -> frozenset[Table]:
    tables: set[Table] = set()
    for mapper in Base.registry.mappers:
        if issubclass(mapper.class_, ShopScoped) and isinstance(mapper.local_table, Table):
            tables.add(mapper.local_table)
    return frozenset(tables)


def _text_names_tenant_table(clause: TextClause) -> bool:
    return any(
        re.search(rf"\b{re.escape(table.name)}\b", clause.text, re.IGNORECASE)
        for table in _tenant_tables()
    )


def _touches_tenant_table(state: ORMExecuteState) -> bool:
    if any(issubclass(m.class_, ShopScoped) for m in state.all_mappers):
        return True
    # Also catch tenant tables that appear only in joins, subqueries or Core references.
    found: Iterable[Any] = sql_util.find_tables(
        cast(ClauseElement, state.statement),
        check_columns=True,
        include_aliases=True,
        include_joins=True,
        include_selects=True,
        include_crud=True,
    )
    tenant = _tenant_tables()
    return any(table in tenant for table in found)


@event.listens_for(Session, "do_orm_execute")
def _scope_orm_statements(state: ORMExecuteState) -> None:
    session = state.session
    if is_unscoped(session):
        return
    if state.is_column_load:
        # Refreshing an attribute of an object this session already loaded (by primary
        # key). The object itself passed the filter when it was loaded.
        return
    if isinstance(state.statement, TextClause):
        # Raw SQL cannot be filtered, so it may name a tenant table only in the escape hatch.
        if _text_names_tenant_table(state.statement):
            raise TenancyError("raw SQL on a shop-scoped table; use ORM entities")
        return
    if not _touches_tenant_table(state):
        return

    scope = get_shop_scope(session)
    if scope is None:
        raise TenancyError(
            "query touches a shop-scoped table but the session has no shop scope; "
            "use a tenant session (app.api.deps.tenant_db) or, for trusted system code "
            "only, app.tenancy.unscoped_session()"
        )
    if state.is_insert:
        raise TenancyError("bulk INSERT into a shop-scoped table; use session.add()")
    if state.is_relationship_load:
        # Criteria from the parent statement propagate to relationship loads.
        return
    state.statement = state.statement.options(
        with_loader_criteria(
            ShopScoped,
            lambda cls: cls.shop_id == scope,
            include_aliases=True,
        )
    )


@event.listens_for(Session, "before_flush")
def _guard_flush(session: Session, _flush_context: object, _instances: object) -> None:
    unscoped = is_unscoped(session)
    scope = get_shop_scope(session)

    for obj in session.new:
        if not isinstance(obj, ShopScoped):
            continue
        if unscoped:
            if obj.shop_id is None:
                raise TenancyError("unscoped session inserting a tenant row without shop_id")
            continue
        if scope is None:
            raise TenancyError("insert into a shop-scoped table without a shop scope")
        if obj.shop_id is None:
            obj.shop_id = scope
        elif obj.shop_id != scope:
            raise TenancyError("insert with a shop_id different from the session's scope")

    if unscoped:
        return
    for obj in (*session.dirty, *session.deleted):
        if not isinstance(obj, ShopScoped):
            continue
        if scope is None:
            raise TenancyError("write to a shop-scoped table without a shop scope")
        if obj.shop_id != scope:
            raise TenancyError("write to a row outside the session's shop scope")
