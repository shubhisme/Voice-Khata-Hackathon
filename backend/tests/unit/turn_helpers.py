"""Shops, customers and a turn engine for graph tests. No network: mock mode or a fake LLM."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.graph.engine import TurnEngine
from app.graph.turn import TurnReply
from app.models import Customer, Entry, Language, Shop
from app.services.llm import StructuredLlm
from app.tenancy import shop_scoped_session, unscoped_session

# Same names and areas as the demo seed (app/seed/data.py), trimmed.
SHARMA_STORE = [
    ("Rakesh Sharma", "Station Road"),
    ("Sunita Sharma", "Gali No. 3"),
    ("Anil Verma", "Subhash Nagar"),
    ("Mohan Gupta", "Main Bazaar"),
    ("Hiren Patel", "Shanti Nagar"),
]
PATIL_KIRANA = [
    ("Amit Sharma", "Market Yard"),
    ("Sunil Verma", "Shivaji Chowk"),
    ("Rajesh Gupta", "Station Road"),
]


@dataclass
class World:
    factory: sessionmaker[Session]
    shops: dict[str, uuid.UUID]
    customers: dict[tuple[str, str], uuid.UUID]  # (shop key, customer name) -> id

    def customer(self, shop: str, name: str) -> uuid.UUID:
        return self.customers[(shop, name)]


def make_world(
    factory: sessionmaker[Session],
    languages: dict[str, Language] | None = None,
) -> World:
    languages = languages or {"sharma": Language.HINGLISH, "patil": Language.MARATHI}
    rosters = {"sharma": SHARMA_STORE, "patil": PATIL_KIRANA}
    shops: dict[str, uuid.UUID] = {}
    customers: dict[tuple[str, str], uuid.UUID] = {}
    with unscoped_session(factory) as db:
        for key, language in languages.items():
            shop = Shop(
                email=f"{key}-{uuid.uuid4().hex[:6]}@example.com",
                password_hash="x",
                name=f"{key} shop",
                owner_name="Owner",
                preferred_language=language,
            )
            db.add(shop)
            db.flush()
            shops[key] = shop.id
            for name, area in rosters.get(key, []):
                customer = Customer(shop_id=shop.id, name=name, area=area)
                db.add(customer)
                db.flush()
                customers[(key, name)] = customer.id
        db.commit()
    return World(factory, shops, customers)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 11, 28, 5, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@dataclass
class FakeLlm:
    """Returns the queued answers in order; an Exception instance is raised instead."""

    answers: list[Any] = field(default_factory=list)
    calls: list[tuple[str, str, str]] = field(default_factory=list)

    def invoke(self, schema: type[BaseModel], system: str, user: str) -> object:
        self.calls.append((schema.__name__, system, user))
        if not self.answers:
            raise AssertionError(f"unexpected LLM call for {schema.__name__}")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def make_engine(clock: Clock, llm: StructuredLlm | None = None) -> TurnEngine:
    return TurnEngine(InMemorySaver(), clock=clock, llm=llm)


class Turns:
    """Send messages as one shop, each in its own scoped session (like one HTTP request)."""

    def __init__(self, world: World, engine: TurnEngine, shop: str) -> None:
        self.world, self.engine, self.shop_key = world, engine, shop

    def say(self, text: str, source: str = "text") -> TurnReply:
        if isinstance(self.engine.clock, Clock):
            self.engine.clock.advance(seconds=1)  # each message a moment after the last
        with self.session() as db:
            shop = db.scalars(select(Shop).where(Shop.id == self.world.shops[self.shop_key])).one()
            return self.engine.run(db, shop, text, source=source)  # type: ignore[arg-type]

    @contextmanager
    def session(self) -> Iterator[Session]:
        with shop_scoped_session(self.world.shops[self.shop_key], self.world.factory) as db:
            yield db

    def entries(self) -> list[Entry]:
        from app.models import ENTRY_ORDER

        with self.session() as db:
            return list(db.scalars(select(Entry).order_by(*ENTRY_ORDER)))

    def balance(self, name: str) -> int:
        from app.services import ledger

        with self.session() as db:
            return ledger.balance_for(db, self.world.customer(self.shop_key, name)).balance_paise


def all_entries(factory: sessionmaker[Session]) -> list[Entry]:
    with unscoped_session(factory) as db:
        return list(db.scalars(select(Entry)))


TurnsFactory = Callable[[str], Turns]
