"""Read the public tunnel URL from the ngrok agent's local API.

``GET {NGROK_API_URL}/api/tunnels`` returns ``{"tunnels": [{"public_url": ...}, ...]}``
(https://ngrok.com/docs/agent/api). Any failure yields ``None``; this never raises.
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

NGROK_TIMEOUT = httpx.Timeout(1.5)
NGROK_ATTEMPTS = 2  # first try + one retry


def pick_public_url(payload: object) -> str | None:
    """Prefer an https tunnel; else the first tunnel with a string ``public_url``."""
    if not isinstance(payload, dict):
        return None
    tunnels = payload.get("tunnels")
    if not isinstance(tunnels, list):
        return None
    urls: list[str] = []
    for tunnel in tunnels:
        url = tunnel.get("public_url") if isinstance(tunnel, dict) else None
        if isinstance(url, str) and url:
            urls.append(url)
    for url in urls:
        if url.startswith("https://"):
            return url.rstrip("/")
    return urls[0].rstrip("/") if urls else None


async def fetch_ngrok_public_url(
    api_url: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> str | None:
    endpoint = api_url.rstrip("/") + "/api/tunnels"
    for attempt in range(1, NGROK_ATTEMPTS + 1):
        try:
            async with httpx.AsyncClient(timeout=NGROK_TIMEOUT, transport=transport) as client:
                response = await client.get(endpoint)
                response.raise_for_status()
                return pick_public_url(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            logger.debug("ngrok API attempt %d failed: %s", attempt, type(exc).__name__)
    return None


def fetch_ngrok_public_url_sync(
    api_url: str, *, transport: httpx.BaseTransport | None = None
) -> str | None:
    """The same lookup for sync code (the WhatsApp outbox picks its StatusCallback URL)."""
    endpoint = api_url.rstrip("/") + "/api/tunnels"
    for attempt in range(1, NGROK_ATTEMPTS + 1):
        try:
            with httpx.Client(timeout=NGROK_TIMEOUT, transport=transport) as client:
                response = client.get(endpoint)
                response.raise_for_status()
                return pick_public_url(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            logger.debug("ngrok API attempt %d failed: %s", attempt, type(exc).__name__)
    return None
