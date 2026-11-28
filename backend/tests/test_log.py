from __future__ import annotations

import logging
from collections.abc import Callable

import pytest

from app.config import Settings
from app.log import (
    RedactSecretsFilter,
    log_startup_banner,
    mask_email,
    mask_phone,
    safe_database_target,
    startup_banner_lines,
)
from app.modes import detect_modes


@pytest.mark.parametrize(
    ("raw", "masked"),
    [
        ("+919876543210", "+********3210"),
        ("whatsapp:+919876543210", "whatsapp:+********3210"),
        ("98765 43210", "***** *3210"),
        ("12345", "*2345"),
        ("1234", "****"),
        ("12", "**"),
        ("", ""),
        (None, ""),
    ],
)
def test_mask_phone(raw: str | None, masked: str) -> None:
    assert mask_phone(raw) == masked


def test_mask_phone_never_reveals_more_than_four_digits() -> None:
    out = mask_phone("+91 98765-43210")
    assert sum(ch.isdigit() for ch in out) == 4
    assert out.endswith("3210")


def _record(msg: str, *args: object) -> logging.LogRecord:
    return logging.LogRecord("t", logging.INFO, __file__, 1, msg, args, None)


def test_redact_filter_masks_secrets_in_message_and_args() -> None:
    flt = RedactSecretsFilter(["gsk_abc123", "tw-secret"])
    rec = _record("key=%s token=%s", "gsk_abc123", "tw-secret")
    assert flt.filter(rec)
    assert rec.getMessage() == "key=*** token=***"


def test_redact_filter_leaves_clean_messages_untouched() -> None:
    rec = _record("hello %s", "world")
    RedactSecretsFilter(["secret"]).filter(rec)
    assert rec.getMessage() == "hello world"
    assert rec.args == ("world",)


def test_banner_lists_modes_and_never_secrets(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(
        groq_api_key="gsk_supersecret",
        groq_llm_model="m",
        twilio_auth_token="twilio-secret",
        app_secret="app-secret-value",
        database_url="postgresql://user:dbpass@db:5432/voicekhata",
    )
    text = "\n".join(startup_banner_lines("api", s, detect_modes(s)))
    assert "llm        REAL" in text
    assert "stt        MOCK (missing GROQ_STT_MODEL)" in text
    assert "whatsapp   MOCK" in text
    assert "db:5432/voicekhata" in text
    for secret in ("gsk_supersecret", "twilio-secret", "app-secret-value", "dbpass", "user"):
        assert secret not in text


def test_banner_mentions_forced_mock(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(mock_mode="true")
    text = "\n".join(startup_banner_lines("worker", s, detect_modes(s)))
    assert "forced by MOCK_MODE=true" in text


def test_dev_app_secret_logs_exactly_one_warning(
    make_settings: Callable[..., Settings], caplog: pytest.LogCaptureFixture
) -> None:
    s = make_settings()
    caplog.set_level(logging.INFO)
    log_startup_banner("api", s, detect_modes(s))
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "APP_SECRET is the dev default" in warnings[0].getMessage()


def test_custom_app_secret_logs_no_warning(
    make_settings: Callable[..., Settings], caplog: pytest.LogCaptureFixture
) -> None:
    s = make_settings(app_secret="a-real-secret-value")
    caplog.set_level(logging.INFO)
    log_startup_banner("api", s, detect_modes(s))
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize(
    ("raw", "masked"),
    [
        ("ramesh@domain.com", "r***@d***.com"),
        ("sharma@demo.voicekhata.test", "s***@d***.test"),
        (" a@b.co.in ", "a***@b***.in"),
        ("a@localhost", "a***@l***"),
        ("not-an-email", "***"),
        ("@x.com", "***"),
        ("", ""),
        (None, ""),
    ],
)
def test_mask_email(raw: str | None, masked: str) -> None:
    assert mask_email(raw) == masked


def test_safe_database_target() -> None:
    assert safe_database_target("postgresql+psycopg://u:p@h:5433/d") == "h:5433/d"
    assert safe_database_target("sqlite:///x.db") == "sqlite:x.db"
    assert safe_database_target("not a url") == "<unparseable DATABASE_URL>"
