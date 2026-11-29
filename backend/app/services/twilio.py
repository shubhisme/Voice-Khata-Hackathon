"""Twilio over plain httpx (no SDK, no new dependency): send one WhatsApp message, and check
``X-Twilio-Signature``. No database here; ``app.services.whatsapp`` owns the outbox.

Checked against Twilio's public docs on 2026-11-29 (see FEATURES/08 Deviations):

* Send: ``POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Messages.json``,
  HTTP basic auth (Account SID, auth token), form fields ``From``, ``To``, ``Body`` and
  ``StatusCallback``. WhatsApp addresses are ``whatsapp:+<E.164>``. The answer carries the
  Message SID in ``sid``; an error answer carries ``code`` and ``message``.
* Signature: HMAC-SHA1, keyed with the auth token, over the full URL Twilio called followed by
  every POST parameter sorted by name, each name immediately followed by its value, then
  base64. Test vector: the official twilio-python SDK's request-validator test.
* Error codes named here: 63015 (sandbox recipient has not joined, or the 3-day sandbox
  session expired), 63016 (outside the 24-hour window: free-form text is refused),
  21211 (invalid ``To`` number), 63003 (channel could not find the ``To`` address).

Timeout 10 s; one retry on a timeout, a network error or a 5xx; a 4xx is final. Logs carry the
outcome and reason code only: never the body, the number or a credential.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, Literal
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.config import Settings

logger = logging.getLogger("voicekhata.twilio")

TWILIO_API_BASE: Final = "https://api.twilio.com/2010-04-01"
SEND_TIMEOUT: Final = httpx.Timeout(10.0)
SEND_ATTEMPTS: Final = 2  # one call plus one retry

# Error codes we name in reasons (checked in Twilio's error dictionary on 2026-11-29).
ERROR_SLUGS: Final[dict[str, str]] = {
    "63015": "sandbox_not_joined",
    "63016": "outside_24h_window",
    "21211": "invalid_number",
    "63003": "channel_address_not_found",
}

_LONG_DIGITS = re.compile(r"\+?\d[\d\s-]{4,}\d")

SendOutcome = Literal["sent", "undeliverable", "failed"]


@dataclass(frozen=True, slots=True)
class SendResult:
    outcome: SendOutcome
    sid: str | None = None
    reason: str | None = None


def whatsapp_address(number: str) -> str:
    """``+9198...`` or ``whatsapp:+9198...`` -> ``whatsapp:+9198...``."""
    value = number.strip()
    return value if value.lower().startswith("whatsapp:") else f"whatsapp:{value}"


def _scrub(text: str) -> str:
    """Twilio error messages can quote the number; keep no long digit run in a reason."""
    return _LONG_DIGITS.sub("***", text)


def error_reason(code: object, message: object = None) -> str:
    """``"63016 outside_24h_window"``, or the code and Twilio's message (digits scrubbed)."""
    code_text = str(code).strip() if code not in (None, "") else "unknown"
    slug = ERROR_SLUGS.get(code_text)
    if slug:
        return f"{code_text} {slug}"
    detail = _scrub(str(message))[:150] if isinstance(message, str) and message else ""
    return f"{code_text} {detail}".strip()[:200]


def reason_code(reason: str | None) -> str:
    """The first word of a reason (the code or slug), safe for a log line."""
    return reason.split(" ", 1)[0] if reason else ""


def _error_body(response: httpx.Response) -> tuple[object, object]:
    try:
        payload = response.json()
    except ValueError:
        return response.status_code, None
    if not isinstance(payload, dict):
        return response.status_code, None
    return payload.get("code") or response.status_code, payload.get("message")


def send_whatsapp(
    settings: Settings,
    to_number: str,
    body: str,
    *,
    status_callback: str | None,
    transport: httpx.BaseTransport | None = None,
) -> SendResult:
    """Send one message. Never raises: every failure is a ``SendResult``."""
    sid = settings.twilio_account_sid
    token = settings.twilio_auth_token
    sender = settings.twilio_whatsapp_from
    if not sid or token is None or not sender:
        return SendResult("failed", reason="twilio_not_configured")
    data = {"From": whatsapp_address(sender), "To": whatsapp_address(to_number), "Body": body}
    if status_callback:
        data["StatusCallback"] = status_callback
    url = f"{TWILIO_API_BASE}/Accounts/{sid}/Messages.json"
    last = SendResult("failed", reason="not_attempted")
    for attempt in range(1, SEND_ATTEMPTS + 1):
        try:
            with httpx.Client(timeout=SEND_TIMEOUT, transport=transport) as client:
                response = client.post(url, data=data, auth=(sid, token.get_secret_value()))
        except httpx.TimeoutException:
            last = SendResult("failed", reason="timeout")
            logger.warning("twilio send attempt %d: timeout", attempt)
            continue
        except httpx.HTTPError as exc:
            last = SendResult("failed", reason="network")
            logger.warning("twilio send attempt %d: %s", attempt, type(exc).__name__)
            continue
        if response.status_code >= 500:
            last = SendResult("failed", reason=f"http_{response.status_code}")
            logger.warning("twilio send attempt %d: http %d", attempt, response.status_code)
            continue
        if response.status_code >= 400:
            code, message = _error_body(response)
            return SendResult("undeliverable", reason=error_reason(code, message))
        return _accepted(response)
    return last


def _accepted(response: httpx.Response) -> SendResult:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        return SendResult("sent", reason="no_sid_in_response")
    message_sid = payload.get("sid")
    message_sid = message_sid if isinstance(message_sid, str) and message_sid else None
    if payload.get("status") in ("failed", "undelivered"):
        reason = error_reason(payload.get("error_code"), payload.get("error_message"))
        return SendResult("undeliverable", sid=message_sid, reason=reason)
    return SendResult("sent", sid=message_sid)


# ----------------------------------------------------------------------- signature


def compute_signature(auth_token: str, url: str, params: Iterable[tuple[str, str]]) -> str:
    """Twilio's ``X-Twilio-Signature`` for a form-encoded POST to ``url``."""
    data = url + "".join(name + value for name, value in sorted(params))
    digest = hmac.new(auth_token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def url_variants(url: str) -> list[str]:
    """The URL as given, plus the same URL with its default port added or removed. Twilio's
    own validators accept both, because a proxy may or may not show the port."""
    parts = urlsplit(url)
    default = {"https": 443, "http": 80}.get(parts.scheme)
    variants = [url]
    if default is None or not parts.hostname:
        return variants
    if parts.port is None:
        variants.append(urlunsplit(parts._replace(netloc=f"{parts.netloc}:{default}")))
    elif parts.port == default:
        netloc = parts.netloc.rsplit(":", 1)[0]
        variants.append(urlunsplit(parts._replace(netloc=netloc)))
    return variants


def validate_signature(
    auth_token: str, url: str, params: Iterable[tuple[str, str]], signature: str | None
) -> bool:
    if not signature:
        return False
    pairs = list(params)
    return any(
        hmac.compare_digest(compute_signature(auth_token, candidate, pairs), signature)
        for candidate in url_variants(url)
    )


# ------------------------------------------------------------------ status callback


CallbackStatus = Literal["sent", "delivered", "undeliverable"]


def map_callback_status(message_status: str) -> CallbackStatus | None:
    """Twilio's ``MessageStatus`` -> our status, or None for a state that changes nothing
    (queued, accepted, sending, scheduled ...)."""
    value = message_status.strip().lower()
    if value == "sent":
        return "sent"
    if value in ("delivered", "read"):
        return "delivered"
    if value in ("undelivered", "failed", "canceled"):
        return "undeliverable"
    return None
