"""Liveness/readiness probe used by the Docker healthcheck."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.db import check_database

router = APIRouter()

DbCheck = Callable[[], bool]


def get_db_check() -> DbCheck:
    """Dependency so tests can swap the real DB check."""
    return check_database


@router.get("/healthz")
def healthz(db_check: Annotated[DbCheck, Depends(get_db_check)]) -> JSONResponse:
    if db_check():
        return JSONResponse({"status": "ok", "db": "ok"}, status_code=200)
    return JSONResponse({"status": "unhealthy", "db": "unreachable"}, status_code=503)
