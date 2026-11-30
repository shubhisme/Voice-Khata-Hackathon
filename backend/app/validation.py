"""Input normalisation and format checks shared by request models. No I/O."""

from __future__ import annotations

import re

MAX_EMAIL_LENGTH = 254
# Deliberately simple: one @, a non-empty local part, a dotted domain of LDH labels.
# Not the email-validator package, because that rejects reserved TLDs such as ``.test``,
# which the demo logins use on purpose.
_EMAIL_LOCAL = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}$")
_DOMAIN_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_TLD = re.compile(r"^[a-z]{2,63}$")

# UPI virtual payment address: handle@psp, e.g. ramesh.sharma@okaxis.
_UPI_VPA = re.compile(r"^[a-zA-Z0-9._-]{2,256}@[a-zA-Z][a-zA-Z0-9]{1,63}$")
# E.164: + then 8 to 15 digits, no leading zero.
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")
_PHONE_SEPARATORS = re.compile(r"[\s().-]")


def normalize_email(raw: str) -> str:
    """Trim and lowercase; raise ``ValueError`` if it does not look like an address."""
    email = raw.strip().lower()
    if len(email) > MAX_EMAIL_LENGTH or email.count("@") != 1:
        raise ValueError("invalid email address")
    local, domain = email.split("@")
    labels = domain.split(".")
    if (
        not _EMAIL_LOCAL.match(local)
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or len(labels) < 2
        or not all(_DOMAIN_LABEL.match(label) for label in labels)
        or not _TLD.match(labels[-1])
    ):
        raise ValueError("invalid email address")
    return email


def normalize_upi_id(raw: str | None) -> str | None:
    """Trim; blank means "no UPI ID". Raise ``ValueError`` unless it is ``handle@psp``."""
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if not _UPI_VPA.match(value):
        raise ValueError("UPI ID must look like name@bank, for example ramesh@okaxis")
    return value


def normalize_whatsapp_number(raw: str | None) -> str | None:
    """Strip spaces, dashes, dots and brackets; blank means none. Must then be E.164."""
    if raw is None:
        return None
    value = _PHONE_SEPARATORS.sub("", raw.strip())
    if value.lower().startswith("whatsapp:"):
        value = value[len("whatsapp:") :]
    if not value:
        return None
    if not _E164.match(value):
        raise ValueError("WhatsApp number must be in international format, e.g. +919876543210")
    return value


_INDIAN_MOBILE = re.compile(r"^(?:\+?91|0)?([6-9]\d{9})$")


def spoken_whatsapp_number(raw: str) -> str:
    """A number as a shopkeeper says it (ASCII digits): E.164 with a ``+``, or an Indian
    mobile number of 10 digits starting 6-9, optionally after 0, 91 or +91, which gets
    ``+91``. Raise ``ValueError`` otherwise."""
    value = _PHONE_SEPARATORS.sub("", raw.strip())
    indian = _INDIAN_MOBILE.match(value)
    if indian:
        return "+91" + indian.group(1)
    if value.startswith("+"):
        try:
            normalized = normalize_whatsapp_number(value)
        except ValueError:
            normalized = None
        if normalized is not None:
            return normalized
    raise ValueError("not a WhatsApp number")


def clean_name(raw: str, *, max_length: int = 100) -> str:
    """Trim and collapse internal whitespace; must be non-empty."""
    value = " ".join(raw.split())
    if not value:
        raise ValueError("must not be empty")
    if len(value) > max_length:
        raise ValueError(f"must be at most {max_length} characters")
    return value


MAX_AREA_LENGTH = 60


def normalize_area(raw: str | None) -> str | None:
    """Trim and collapse whitespace; blank means "no area". At most 60 characters."""
    if raw is None:
        return None
    value = " ".join(raw.split())
    if not value:
        return None
    if len(value) > MAX_AREA_LENGTH:
        raise ValueError(f"must be at most {MAX_AREA_LENGTH} characters")
    return value
