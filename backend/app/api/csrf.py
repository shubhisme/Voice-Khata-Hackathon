"""CSRF defence, part 2 of 2 (part 1 is the ``SameSite=Lax`` cookie).

State-changing ``/api/*`` requests must be ``Content-Type: application/json``. An HTML form
on another site can only send form, multipart or text bodies, and a cross-site ``fetch``
with a JSON body needs a CORS preflight that this API never grants. Anything else is 415.

Applies by path prefix, so every future ``/api`` route is covered automatically. Routes
outside ``/api`` (the Twilio webhook, feature 08, which posts form data) are not affected.
A future ``/api`` route that must accept another type has to be added to
``NON_JSON_ALLOWED`` with its own CSRF reasoning.

``POST /api/turn/audio`` (feature 02, the mic) is the one exception today: its body is raw
audio. It is exempt from the JSON rule here and instead requires a custom header,
``X-VK-Request: 1``, which the route checks itself (after authentication, so an anonymous
caller still gets 401). Why that is enough:
- A cross-site HTML form cannot set a custom header, and its content type is limited to
  form, multipart or text, none of which the route accepts (only ``audio/*``).
- A cross-site ``fetch`` that sets ``X-VK-Request`` or an ``audio/*`` type triggers a CORS
  preflight, and this API never answers one (no CORS middleware).
- The session cookie is already ``SameSite=Lax``, so it is not sent on cross-site POSTs.
The browser only talks to the web origin, which proxies ``/api/*`` (same origin).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Exact paths exempt from the JSON-only rule. Each needs its own CSRF defence (see above).
NON_JSON_ALLOWED: frozenset[str] = frozenset({"/api/turn/audio"})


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
