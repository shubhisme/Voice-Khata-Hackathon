"""Runs one turn through the graph: new turn, resume, abandon, expiry, and the transaction.

Conversation key: ``thread_id`` = the shop id. So each shop has at most one open
clarification, the next message from that shop is checked against it, and two shops never
see each other's questions. The run's ``turn_id`` goes in the run metadata.

For each message:

1. If the shop has a pending question younger than 10 minutes and the message answers it
   (``app.graph.answers.parse_answer``), resume with ``Command(resume=answer)``. The turn
   keeps its original ``turn_id``, and its entries are saved together under it.
2. Otherwise the pending question (if any) is dropped (the reply says so), the shop's thread
   is cleared, and the message starts a new turn.

Transaction: the graph's nodes only flush. After the graph returns, this commits if the
turn wrote something (saved, undone, corrected, customer created) and rolls back otherwise,
including on any error. A turn therefore saves all of its entries (and any customers and
aliases it created) or none. The query outcomes (feature 07: balance, customer_list,
summary) are not in ``WRITES``: a question is always rolled back, never committed.

WhatsApp (feature 08): ``notify_customer`` queues the customer's messages in the turn's
transaction (the outbox). Only after a successful commit, and after the shop's lock is
released, ``run`` sends them with ``whatsapp.dispatch_queued``, which never raises. A turn
that did not commit sends nothing.
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Final, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import messages
from app.config import get_settings
from app.graph.answers import parse_answer
from app.graph.build import TurnGraph, compile_graph
from app.graph.state import RosterEntry, TurnContext, TurnState
from app.graph.turn import TurnReply, TurnSource, TurnStatus, clarification_card
from app.models import Customer, Entry, Language, Shop, utcnow
from app.nodes.clarify import Pending
from app.services import whatsapp
from app.services.llm import StructuredLlm, llm_from_settings

logger = logging.getLogger("voicekhata.turn")

PENDING_TTL: Final = timedelta(minutes=10)
WRITES: Final = frozenset({"saved", "undone", "corrected", "customer_created"})
ERROR_OUTCOMES: Final = frozenset({"ai_unavailable", "save_failed"})


class _UseSettings:
    """Sentinel: pick the LLM from the settings on every run (real when configured)."""


USE_SETTINGS: Final = _UseSettings()


def load_roster(db: Session) -> list[RosterEntry]:
    """Every customer of the scoped shop, most recently active first (then newest)."""
    rows = db.execute(
        select(Entry.customer_id, func.max(Entry.created_at)).group_by(Entry.customer_id)
    )
    last_active: dict[uuid.UUID, datetime] = {cid: at for cid, at in rows}
    customers = list(db.scalars(select(Customer)))
    floor = datetime.min.replace(tzinfo=utcnow().tzinfo)

    def recency(c: Customer) -> tuple[datetime, datetime]:
        active = last_active.get(c.id)
        return (_aware(active) if active is not None else floor, _aware(c.created_at))

    customers.sort(key=recency, reverse=True)
    return [RosterEntry(id=str(c.id), name=c.name, area=c.area) for c in customers]


def _aware(value: datetime) -> datetime:
    # SQLite's func.max() returns a naive value (the column type is not applied to it).
    return value if value.tzinfo is not None else value.replace(tzinfo=utcnow().tzinfo)


class TurnEngine:
    def __init__(
        self,
        checkpointer: BaseCheckpointSaver[Any],
        *,
        clock: Callable[[], datetime] = utcnow,
        llm: StructuredLlm | _UseSettings | None = USE_SETTINGS,
    ) -> None:
        self.checkpointer = checkpointer
        self.graph: TurnGraph = compile_graph(checkpointer)
        self.clock = clock
        self._llm = llm
        self._locks: dict[uuid.UUID, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        # .committed: did this thread's turn commit? .intent: what it was classified as.
        self._local = threading.local()

    # ------------------------------------------------------------------------ helpers

    def _lock(self, shop_id: uuid.UUID) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(shop_id, threading.Lock())

    def _llm_for_run(self) -> StructuredLlm | None:
        if isinstance(self._llm, _UseSettings):
            return llm_from_settings(get_settings())
        return self._llm

    @staticmethod
    def _config(shop: Shop, turn_id: str) -> RunnableConfig:
        return {"configurable": {"thread_id": str(shop.id)}, "metadata": {"turn_id": turn_id}}

    def pending(self, shop: Shop) -> Pending | None:
        """The shop's open question, if the graph is paused on one."""
        snapshot = self.graph.get_state({"configurable": {"thread_id": str(shop.id)}})
        for item in snapshot.interrupts:
            value = item.value
            if isinstance(value, dict) and "kind" in value:
                return cast(Pending, value)
        return None

    @property
    def last_intent(self) -> str | None:
        """The intent of the turn this thread ran last (for the conversation log), or None
        when it failed before it was classified. Read it right after ``run``."""
        value = getattr(self._local, "intent", None)
        return value if isinstance(value, str) else None

    def _expired(self, pending: Pending) -> bool:
        try:
            asked = datetime.fromisoformat(pending["asked_at"])
        except (KeyError, ValueError):
            return True
        return self.clock() - asked > PENDING_TTL

    # ---------------------------------------------------------------------------- run

    def run(self, db: Session, shop: Shop, text: str, *, source: TurnSource) -> TurnReply:
        self._local.committed = False
        self._local.intent = None
        with self._lock(shop.id):
            reply = self._run(db, shop, text, source)
        if self._local.committed:
            # After the commit and outside the lock: a slow send never blocks the shop.
            whatsapp.dispatch_queued(db)
        return reply

    def _run(self, db: Session, shop: Shop, text: str, source: TurnSource) -> TurnReply:
        context = TurnContext(db=db, shop=shop, llm=self._llm_for_run(), now=self.clock)
        notice: str | None = None
        pending = self.pending(shop)
        if pending is not None:
            if self._expired(pending):
                notice = messages.QUESTION_EXPIRED
            else:
                answer = parse_answer(pending, text)
                if answer is not None:
                    turn_id = pending["turn_id"]
                    return self._invoke(
                        Command(resume=answer), self._config(shop, turn_id), context, text, source
                    )
                notice = messages.QUESTION_DROPPED
        # A new turn: clear the thread so no value of an earlier turn leaks into this one,
        # and the checkpoint tables only ever hold the current turn.
        self.checkpointer.delete_thread(str(shop.id))
        turn_id = str(uuid.uuid4())
        state: TurnState = {
            "shop_id": str(shop.id),
            "shop_language": shop.preferred_language.value,
            "roster": load_roster(db),
            "turn_id": turn_id,
            "input_text": text,
            "source": source,
            "now_iso": self.clock().isoformat(),
            "entries": [],
            "not_found": [],
            "saved": [],
            "reversal": None,
            "created": [],
            "new_customer": None,
            "taken_by": None,
            "clarified": False,
            "cards": [],
        }
        reply = self._invoke(state, self._config(shop, turn_id), context, text, source)
        if notice is not None:
            prefix = messages.message(notice, shop.preferred_language)
            reply = reply.model_copy(update={"reply_text": f"{prefix} {reply.reply_text}"})
        return reply

    def _invoke(
        self,
        graph_input: TurnState | Command[Any],
        config: RunnableConfig,
        context: TurnContext,
        text: str,
        source: TurnSource,
    ) -> TurnReply:
        db, shop = context.db, context.shop
        language = shop.preferred_language
        turn_id = str(config.get("metadata", {}).get("turn_id"))
        try:
            result: dict[str, Any] = self.graph.invoke(graph_input, config, context=context)
        except Exception as exc:
            db.rollback()
            logger.warning("turn failed and was rolled back: %s", type(exc).__name__)
            self.checkpointer.delete_thread(str(shop.id))
            return self._reply(turn_id, text, source, language, "error", messages.SAVE_FAILED)

        self._local.intent = result.get("intent")
        interrupts = result.get("__interrupt__") or []
        if interrupts:
            db.rollback()  # nothing was written; keep the session clean
            question: Pending = interrupts[0].value
            return TurnReply(
                turn_id=uuid.UUID(question["turn_id"]),
                input_text=text,
                source=source,
                reply_text=question["question"],
                reply_language=language,
                status="clarify",
                cards=[clarification_card(question["kind"], question["options"])],
            )

        outcome = result.get("outcome")
        if outcome in WRITES:
            try:
                db.commit()
            except SQLAlchemyError as exc:
                db.rollback()
                logger.warning("turn commit failed, rolled back: %s", type(exc).__name__)
                return self._reply(turn_id, text, source, language, "error", messages.SAVE_FAILED)
            self._local.committed = True
        else:
            db.rollback()
        status: TurnStatus = "error" if outcome in ERROR_OUTCOMES else "ok"
        return TurnReply.model_validate(
            {
                "turn_id": result["turn_id"],
                "input_text": text,
                "source": source,
                "reply_text": result["reply_text"],
                "reply_language": language,
                "status": status,
                "cards": result.get("cards", []),
            }
        )

    @staticmethod
    def _reply(
        turn_id: str,
        text: str,
        source: TurnSource,
        language: Language,
        status: TurnStatus,
        code: str,
    ) -> TurnReply:
        return TurnReply(
            turn_id=uuid.UUID(turn_id),
            input_text=text,
            source=source,
            reply_text=messages.message(code, language),
            reply_language=language,
            status=status,
        )


# --------------------------------------------------------------- process-wide engine

_engine: TurnEngine | None = None
_engine_guard = threading.Lock()


def get_turn_engine() -> TurnEngine:
    """The api's engine. Built lazily with the in-memory saver unless ``configure_turn_engine``
    installed one at startup (the Postgres saver, see ``app.main``)."""
    global _engine
    with _engine_guard:
        if _engine is None:
            _engine = TurnEngine(InMemorySaver())
        return _engine


def configure_turn_engine(engine: TurnEngine | None) -> None:
    """Install ``engine`` (startup, tests), or ``None`` to rebuild lazily on next use."""
    global _engine
    with _engine_guard:
        _engine = engine
