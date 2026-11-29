"""Loading and filling the versioned prompt files in this folder (see README.md)."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent
END_MARKER = "MESSAGE>>>"
CUSTOMER_END_MARKER = "CUSTOMER_REPLY>>>"
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


@cache
def load(name: str) -> str:
    """The text of ``<name>.md``, for example ``load("extract_v1")``."""
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **values: str) -> str:
    """``load(name)`` with every ``{{key}}`` replaced, in one pass (a value that itself
    contains ``{{...}}`` is left alone). The keys must match the placeholders exactly."""
    template = load(name)
    wanted = set(_PLACEHOLDER.findall(template))
    if wanted != set(values):
        raise KeyError(f"prompt {name} needs {sorted(wanted)}, got {sorted(values)}")
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def user_message(text: str) -> str:
    """The shopkeeper's text as a delimited data block. The end marker inside the text is
    broken up so the text cannot close the block early. The stored text is never changed."""
    return render("user_message_v1", message=text.replace(END_MARKER, "MESSAGE> > >"))


def customer_message(text: str) -> str:
    """A customer's WhatsApp reply as a delimited data block (feature 08), with the end marker
    broken up the same way so the reply cannot close the block early."""
    safe = text.replace(CUSTOMER_END_MARKER, "CUSTOMER_REPLY> > >")
    return render("customer_message_v1", message=safe)
