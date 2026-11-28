"""Logging setup, phone masking, secret redaction and the startup banner.

Rules (AGENTS.md section 3): never log secrets or full phone numbers.
"""

from __future__ import annotations

import logging
import sys

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.config import Settings
from app.modes import IntegrationModes

REDACTED = "***"


def mask_phone(phone: str | None) -> str:
    """Mask every digit except the last 4; non-digits (``+``, ``whatsapp:``) are kept.

    Numbers with 4 or fewer digits are masked completely, since showing "the last 4"
    would show the whole number.
    """
    if not phone:
        return ""
    total = sum(ch.isdigit() for ch in phone)
    keep_from = total - 4 if total > 4 else total
    out: list[str] = []
    seen = 0
    for ch in phone:
        if ch.isdigit():
            out.append(ch if seen >= keep_from else "*")
            seen += 1
        else:
            out.append(ch)
    return "".join(out)


def mask_email(email: str | None) -> str:
    """``ramesh@domain.com`` -> ``r***@d***.com``: first letters and the TLD only."""
    if not email:
        return ""
    local, sep, domain = email.strip().partition("@")
    if not sep or not local or not domain:
        return REDACTED
    head, dot, tld = domain.rpartition(".")
    domain_masked = f"{domain[0]}{REDACTED}.{tld}" if dot and head else f"{domain[0]}{REDACTED}"
    return f"{local[0]}{REDACTED}@{domain_masked}"


class RedactSecretsFilter(logging.Filter):
    """Replaces any configured secret value appearing in a log record with ``***``."""

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        # Longest first so a secret that contains another is fully redacted.
        self._secrets = sorted({s for s in secrets if s}, key=len, reverse=True)

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._secrets:
            return True
        message = record.getMessage()
        redacted = message
        for secret in self._secrets:
            redacted = redacted.replace(secret, REDACTED)
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


def configure_logging(settings: Settings) -> None:
    """Root logger to stdout, with secret redaction on the handler."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactSecretsFilter(settings.secret_values()))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(settings.log_level.upper())


def safe_database_target(database_url: str) -> str:
    """``host:port/db`` without credentials, for logs."""
    try:
        url = make_url(database_url)
    except ArgumentError:
        return "<unparseable DATABASE_URL>"
    if url.drivername.startswith("sqlite"):
        return f"sqlite:{url.database or ':memory:'}"
    return f"{url.host or '?'}:{url.port or 5432}/{url.database or '?'}"


DEV_KEY_WARNING = (
    "APP_SECRET is the dev default; it keys the login-session token hashes, so set your "
    "own outside local demos."
)


def startup_banner_lines(service: str, settings: Settings, modes: IntegrationModes) -> list[str]:
    forced = "forced by MOCK_MODE=true" if modes.forced_mock else "auto-detected from env"
    lines = [
        f"Voice Khata {service} starting. Integration modes ({forced}):",
    ]
    for name, state in modes.items():
        detail = ""
        if state.forced_mock:
            detail = " (MOCK_MODE=true)"
        elif state.missing_env:
            detail = f" (missing {', '.join(state.missing_env)})"
        lines.append(f"  {name:<10} {state.mode.value.upper()}{detail}")
    lines.append(f"  database   {safe_database_target(settings.database_url)}")
    return lines


def log_startup_banner(service: str, settings: Settings, modes: IntegrationModes) -> None:
    logger = logging.getLogger("voicekhata.startup")
    for line in startup_banner_lines(service, settings, modes):
        logger.info(line)
    if settings.uses_dev_app_secret:
        logger.warning(DEV_KEY_WARNING)
