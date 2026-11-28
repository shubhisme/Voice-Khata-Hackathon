from __future__ import annotations

import pytest

from app.validation import (
    clean_name,
    normalize_email,
    normalize_upi_id,
    normalize_whatsapp_number,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Ramesh@Example.COM ", "ramesh@example.com"),
        ("sharma@demo.voicekhata.test", "sharma@demo.voicekhata.test"),
        ("a.b+tag@mail.co.in", "a.b+tag@mail.co.in"),
    ],
)
def test_normalize_email_ok(raw: str, expected: str) -> None:
    assert normalize_email(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "plain",
        "a@b",
        "a@@b.com",
        "@b.com",
        "a@.com",
        "a@b.c",
        "a..b@c.com",
        ".a@b.com",
        "a b@c.com",
        "a@-b.com",
        "a@b-.com",
        "a@b.c0m",
        "x" * 65 + "@b.com",
    ],
)
def test_normalize_email_rejects(raw: str) -> None:
    with pytest.raises(ValueError, match="invalid email"):
        normalize_email(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ramesh.sharma@okaxis", "ramesh.sharma@okaxis"),
        ("  9876543210@ybl ", "9876543210@ybl"),
        ("a_b-c@paytm", "a_b-c@paytm"),
        ("", None),
        ("   ", None),
        (None, None),
    ],
)
def test_normalize_upi_ok(raw: str | None, expected: str | None) -> None:
    assert normalize_upi_id(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "ramesh",
        "ramesh@",
        "@okaxis",
        "a@okaxis",
        "ra mesh@okaxis",
        "r@m@okaxis",
        "ab@1bank",
        "ab@ok.axis",
        "https://pay.example/ab@ok",
    ],
)
def test_normalize_upi_rejects(raw: str) -> None:
    with pytest.raises(ValueError, match="UPI"):
        normalize_upi_id(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+919876543210", "+919876543210"),
        ("+91 98765-43210", "+919876543210"),
        ("whatsapp:+919876543210", "+919876543210"),
        ("+1 (415) 523-8886", "+14155238886"),
        ("", None),
        (None, None),
    ],
)
def test_normalize_whatsapp_ok(raw: str | None, expected: str | None) -> None:
    assert normalize_whatsapp_number(raw) == expected


@pytest.mark.parametrize(
    "raw", ["9876543210", "+0919876543210", "+91abc", "+1234567", "+1234567890123456"]
)
def test_normalize_whatsapp_rejects(raw: str) -> None:
    with pytest.raises(ValueError, match="international format"):
        normalize_whatsapp_number(raw)


def test_clean_name() -> None:
    assert clean_name("  Sharma   ji ") == "Sharma ji"
    assert clean_name("शर्मा जी") == "शर्मा जी"
    with pytest.raises(ValueError, match="empty"):
        clean_name("  ")
    with pytest.raises(ValueError, match="at most"):
        clean_name("x" * 101)
