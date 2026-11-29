"""The add_customer reading in code: rules extraction and the spoken number (feature 04)."""

from __future__ import annotations

import pytest

from app.mock import rules
from app.nodes.add_customer import check_number
from app.validation import spoken_whatsapp_number


@pytest.mark.parametrize(
    ("text", "name", "area", "number"),
    [
        ("naya customer Ramesh jodo", "Ramesh", None, None),
        (
            "Naya customer Ramesh Yadav, Station Road, number 98765 43210",
            "Ramesh Yadav",
            "Station Road",
            "98765 43210",
        ),
        ("new customer add karo: Suresh, Gali No. 3", "Suresh", "Gali No. 3", None),
        ("Naya customer Ramesh Yadav Station Road", "Ramesh Yadav", "Station Road", None),
        ("Ramesh Yadav ko naya customer banao", "Ramesh Yadav", None, None),
        ("Naya customer Ramesh ji, number 12345", "Ramesh ji", None, "12345"),
        ("नया ग्राहक रमेश यादव जोड़ो, स्टेशन रोड", "रमेश यादव", "स्टेशन रोड", None),
        ("नवीन ग्राहक रमेश यादव, स्टेशन रोड, नंबर 9876543210", "रमेश यादव", "स्टेशन रोड", "9876543210"),
        ("નવો ગ્રાહક રમેશ યાદવ, સ્ટેશન રોડ, નંબર ૯૮૭૬૫૪૩૨૧૦", "રમેશ યાદવ", "સ્ટેશન રોડ", "૯૮૭૬૫૪૩૨૧૦"),
        ("naya customer", None, None, None),
    ],
)
def test_extract_new_customer(
    text: str, name: str | None, area: str | None, number: str | None
) -> None:
    parsed = rules.extract_new_customer(text)
    assert (parsed.name, parsed.area, parsed.number_text) == (name, area, number)


@pytest.mark.parametrize(
    "text",
    [
        "naya customer Ramesh jodo",
        "Naya customer Ramesh Yadav, Station Road, number 98765 43210",
        "नवीन ग्राहक रमेश यादव, स्टेशन रोड",
        "નવો ગ્રાહક રમેશ યાદવ",
        "नया ग्राहक रमेश जोड़ो",
    ],
)
def test_add_customer_is_classified(text: str) -> None:
    assert rules.classify(text, ["Rakesh Sharma"]) == "add_customer"


@pytest.mark.parametrize(
    ("raw", "e164"),
    [
        ("9876543210", "+919876543210"),
        ("98765 43210", "+919876543210"),
        ("09876543210", "+919876543210"),
        ("919876543210", "+919876543210"),
        ("+91 98765-43210", "+919876543210"),
        ("+15550100001", "+15550100001"),
    ],
)
def test_spoken_whatsapp_number(raw: str, e164: str) -> None:
    assert spoken_whatsapp_number(raw) == e164


@pytest.mark.parametrize("raw", ["12345", "5876543210", "98765", "+0123", "", "abc"])
def test_invalid_spoken_numbers(raw: str) -> None:
    with pytest.raises(ValueError, match="not a WhatsApp number"):
        spoken_whatsapp_number(raw)


def test_check_number_uses_the_codes_reading_and_distrusts_a_disagreeing_llm() -> None:
    assert check_number(None) == (None, False)
    assert check_number("98765 43210") == ("+919876543210", False)
    assert check_number("१२३") == (None, True)
    assert check_number("98765 43210", "98765 43210") == ("+919876543210", False)
    assert check_number("98765 43210", "98765 43211") == (None, True)  # LLM disagrees: ask
    assert check_number(None, "98765 43210") == (None, True)  # LLM number not in the text
