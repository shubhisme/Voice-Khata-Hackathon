"""The LangGraph checkpointer that holds a paused turn between two messages.

The app uses the LangGraph Postgres saver on the same database as everything else
(``DATABASE_URL``, with the SQLAlchemy ``+psycopg`` driver suffix removed, since psycopg
wants a plain libpq URL). ``setup()`` creates its tables once at api start. Tests and any
non-Postgres URL use the in-memory saver.

UNVERIFIED: the Postgres saver has never run here (no Docker or Postgres on the dev
machine). If it cannot start, the api logs a warning and falls back to the in-memory saver,
so the app still boots; clarifications then live only as long as the api process.
"""

from __future__ import annotations

import logging
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING, Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

if TYPE_CHECKING:
    from psycopg_pool import ConnectionPool

logger = logging.getLogger("voicekhata.checkpointer")


def libpq_url(database_url: str) -> str | None:
    """``postgresql+psycopg://...`` -> ``postgresql://...``; None for a non-Postgres URL."""
    for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if database_url.startswith(prefix):
            return "postgresql://" + database_url[len(prefix) :]
    return None


class OpenCheckpointer(AbstractContextManager["OpenCheckpointer"]):
    """A checkpointer plus whatever must be closed at shutdown (the connection pool)."""

    def __init__(
        self, saver: BaseCheckpointSaver[Any], pool: ConnectionPool[Any] | None = None
    ) -> None:
        self.saver = saver
        self._pool = pool

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()

    def __exit__(self, *exc: object) -> None:
        self.close()


def open_checkpointer(database_url: str) -> OpenCheckpointer:
    """The Postgres saver (tables set up) for a Postgres URL, else the in-memory saver."""
    url = libpq_url(database_url)
    if url is None:
        return OpenCheckpointer(InMemorySaver())
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool: ConnectionPool[Any] | None = None
    try:
        pool = ConnectionPool(
            url,
            min_size=1,
            max_size=4,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        )
        pool.open(wait=True, timeout=10)
        saver = PostgresSaver(pool)
        saver.setup()
    except Exception as exc:
        logger.warning(
            "postgres checkpointer unavailable (%s); clarifications use process memory",
            type(exc).__name__,
        )
        return OpenCheckpointer(InMemorySaver())
    logger.info("postgres checkpointer ready")
    return OpenCheckpointer(saver, pool)
