"""Database engine and session factory (SQLAlchemy 2 + psycopg v3)."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 3


def build_engine(database_url: str, *, pooled: bool = True) -> Engine:
    """``pooled=False`` (NullPool) suits one-shot processes such as migrations.

    ``hide_parameters``: SQL errors and engine logs never include bound values (emails,
    password hashes, session-token hashes).
    """
    connect_args: dict[str, Any] = {}
    if database_url.startswith("postgresql"):
        connect_args["connect_timeout"] = CONNECT_TIMEOUT_SECONDS
    if not pooled:
        return create_engine(
            database_url, poolclass=NullPool, connect_args=connect_args, hide_parameters=True
        )
    return create_engine(
        database_url, pool_pre_ping=True, connect_args=connect_args, hide_parameters=True
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Lazily built so importing the app never opens a connection."""
    return build_engine(get_settings().database_url)


@lru_cache(maxsize=1)
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def check_database(engine: Engine | None = None) -> bool:
    """True when the DB answers ``SELECT 1``. Logs only the error type, never the URL."""
    try:
        with (engine or get_engine()).connect() as conn:
            conn.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("database check failed: %s", type(exc).__name__)
        return False
    return True
