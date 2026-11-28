"""FastAPI application entry point: ``uvicorn app.main:app``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health, status
from app.config import get_settings
from app.log import configure_logging, log_startup_banner
from app.modes import detect_modes


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    log_startup_banner("api", settings, detect_modes(settings))
    yield


def create_app() -> FastAPI:
    configure_logging(get_settings())
    app = FastAPI(title="Voice Khata API", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(status.router)
    return app


app = create_app()
