"""FastAPI application entry point: ``uvicorn app.main:app``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import (
    auth,
    customers,
    dashboard,
    entries,
    health,
    pay,
    phone,
    reminders,
    shop,
    status,
    turn,
    turns,
    webhooks,
)
from app.api.csrf import require_json_for_writes
from app.config import get_settings
from app.graph.checkpointer import open_checkpointer
from app.graph.engine import TurnEngine, configure_turn_engine
from app.log import configure_logging, log_startup_banner
from app.modes import detect_modes

# Routes reachable without a session cookie. Everything else must return 401 without one;
# tests/test_route_auth.py walks app.routes to enforce this for every future route too.
# The two Twilio webhooks (feature 08) have no cookie by nature: they answer 403 unless the
# X-Twilio-Signature is valid (app.api.webhooks).
PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/healthz"),
        ("GET", "/api/status"),
        ("POST", "/api/auth/signup"),
        ("POST", "/api/auth/login"),
        ("GET", "/api/pay/{shop_id}/{customer_id}/{amount_paise}/{signature}"),
        ("POST", "/webhooks/twilio/whatsapp"),
        ("POST", "/webhooks/twilio/status"),
    }
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    log_startup_banner("api", settings, detect_modes(settings))
    # Feature 03: the turn graph's checkpointer (Postgres saver, setup() once; falls back to
    # process memory with a warning if it cannot start).
    checkpoints = open_checkpointer(settings.database_url)
    configure_turn_engine(TurnEngine(checkpoints.saver))
    try:
        yield
    finally:
        configure_turn_engine(None)
        checkpoints.close()


def create_app() -> FastAPI:
    configure_logging(get_settings())
    # Interactive docs and the OpenAPI schema are off: they would be unauthenticated routes.
    app = FastAPI(
        title="Voice Khata API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.middleware("http")(require_json_for_writes)
    app.add_exception_handler(turn.TurnApiError, turn.turn_error_handler)
    app.include_router(health.router)
    app.include_router(status.router)
    app.include_router(auth.router)
    app.include_router(shop.router)
    app.include_router(customers.router)
    app.include_router(entries.router)
    app.include_router(turn.router)
    app.include_router(pay.router)
    app.include_router(phone.router)
    app.include_router(webhooks.router)
    app.include_router(dashboard.router)
    app.include_router(reminders.router)
    app.include_router(turns.router)
    return app


app = create_app()
