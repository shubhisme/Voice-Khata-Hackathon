"""Derive the externally reachable base URL (used for UPI pay links and webhooks)."""

from __future__ import annotations

from typing import Literal

LOCALHOST_BASE_URL = "http://localhost:8000"
TWILIO_WHATSAPP_WEBHOOK_PATH = "/webhooks/twilio/whatsapp"

PublicUrlSource = Literal["env", "ngrok", "localhost"]


def resolve_public_base_url(
    env_value: str | None, ngrok_url: str | None
) -> tuple[str, PublicUrlSource]:
    """``PUBLIC_BASE_URL`` if set, else the ngrok URL, else ``http://localhost:8000``."""
    if env_value:
        return env_value.rstrip("/"), "env"
    if ngrok_url:
        return ngrok_url.rstrip("/"), "ngrok"
    return LOCALHOST_BASE_URL, "localhost"


# Feature 08: Twilio's delivery-status callback (signature-validated like the inbound route).
TWILIO_STATUS_WEBHOOK_PATH = "/webhooks/twilio/status"
