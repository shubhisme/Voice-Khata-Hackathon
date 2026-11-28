"""CSRF defence, part 2 of 2 (part 1 is the ``SameSite=Lax`` cookie).

State-changing ``/api/*`` requests must be ``Content-Type: application/json``. An HTML form
on another site can only send form, multipart or text bodies, and a cross-site ``fetch``
with a JSON body needs a CORS preflight that this API never grants. Anything else is 415.

Applies by path prefix, so every future ``/api`` route is covered automatically. Routes
outside ``/api`` (the Twilio webhook, feature 08, which posts form data) are not affected.
A future ``/api`` route that must accept another type (e.g. audio upload, feature 02)
has to be added to ``NON_JSON_ALLOWED`` with its own CSRF reasoning.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
NON_JSON_ALLOWED: frozenset[str] = frozenset()


def is_json_content_type(value: str | None) -> bool:
    if not value:
        return False
    return value.split(";")[0].strip().lower() == "application/json"


async def require_json_for_writes(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    path = request.url.path
    if (
        request.method in STATE_CHANGING_METHODS
        and (path == "/api" or path.startswith("/api/"))
        and path not in NON_JSON_ALLOWED
        and not is_json_content_type(request.headers.get("content-type"))
    ):
        return JSONResponse(
            {"detail": "state-changing requests must be Content-Type: application/json"},
            status_code=415,
        )
    return await call_next(request)
