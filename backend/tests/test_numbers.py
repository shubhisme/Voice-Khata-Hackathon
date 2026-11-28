"""Number words and digit scripts (SPEC.md section 5.4), all in integer paise."""

from __future__ import annotations

import pytest

from app.services.numbers import (
    find_amounts,
    format_inr,
    match_key,
    parse_amount,
    rupees_to_paise,
    tokenize,
)

# Every row of the SPEC.md section 5.4 table, every spelling in it.
SECTION_5_4 = [
    ("sau", 100),
    ("सौ", 100),
    ("शे", 100),
    ("સો", 100),
    ("dedh sau", 150),
    ("डेढ़ सौ", 150),
    ("दीडशे", 150),
    ("દોઢસો", 150),
    ("dhai sau", 250),
    ("ढाई सौ", 250),
    ("अडीचशे", 250),
    ("અઢીસો", 250),
    ("sawa sau", 125),
    ("सवा सौ", 125),
    ("paune do sau", 175),
    ("पौने दो सौ", 175),
    ("hazaar", 1000),
    ("हज़ार", 1000),
    ("हजार", 1000),
    ("હજાર", 1000),
    ("dedh hazaar", 1500),
    ("डेढ़ हज़ार", 1500),
    ("dhai hazaar", 2500),
    ("ढाई हज़ार", 2500),
]


@pytest.mark.parametrize(("spoken", "rupees"), SECTION_5_4)
def test_every_row_of_section_5_4(spoken: str, rupees: int) -> None:
    assert parse_amount(spoken) == rupees * 100
    assert parse_amount(f"Sharma ji ke {spoken} udhaar") == rupees * 100


@pytest.mark.parametrize(
    ("spoken", "rupees"),
    [("dedh sau", 150), ("dhai hazaar", 2500), ("दीडशे", 150), ("દોઢસો", 150)],
)
def test_the_acceptance_examples(spoken: str, rupees: int) -> None:
    assert parse_amount(spoken) == rupees * 100


def test_nukta_both_ways() -> None:
    decomposed = "डेढ़ हज़ार"  # nukta as a combining mark
    precomposed = "डेढ़ हज़ार"  # ढ़ and ज़ precomposed
    assert parse_amount(decomposed) == parse_amount(precomposed) == 150_000


@pytest.mark.parametrize(
    ("text", "paise"),
    [
        ("४५०", 45_000),  # Devanagari digits
        ("૪૫૦", 45_000),  # Gujarati digits
        ("शर्मा जी के ४५० उधार", 45_000),
        ("₹450", 45_000),
        ("₹ 450", 45_000),
        ("rs 450", 45_000),
        ("Rs. 450", 45_000),
        ("450 rs", 45_000),
        ("450 rupaye", 45_000),
        ("450 rupees", 45_000),
        ("450 रुपये", 45_000),
        ("450 રૂપિયા", 45_000),
        ("2k", 200_000),
        ("2K", 200_000),
        ("2.5k", 250_000),
        ("2 k", 200_000),
        ("1,500", 150_000),
        ("1,50,000", 15_000_000),
        ("150,000", 15_000_000),
        ("450.50", 45_050),
        ("do sau", 20_000),
        ("teen sau pachas", 35_000),
        ("2 hazaar 500", 250_000),
        ("do hazaar paanch sau", 250_000),
        ("saadhe teen sau", 35_000),
        ("pachas rupaye", 5_000),
        ("दोनशे", 20_000),
        ("બસો", 20_000),
        ("शंभर", 10_000),
        ("dhai rupaye", 250),
    ],
)
def test_digit_scripts_markers_and_compounds(text: str, paise: int) -> None:
    assert parse_amount(text) == paise


@pytest.mark.parametrize(
    "text",
    [
        "do",  # "give", not two
        "ek",  # a count word alone is not an amount
        "dhai",  # nor a fraction alone
        "sawa",
        "k",
        "Sharma ji k",  # Hinglish "k" for "ke" is not a thousand
        "",
        "kal denge",
    ],
)
def test_words_that_are_not_amounts(text: str) -> None:
    assert parse_amount(text) is None


def test_two_different_amounts_are_not_one_amount() -> None:
    assert parse_amount("450 ya 540") is None
    assert find_amounts("Sharma ji 450, Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh") == [
        45_000,
        20_000,
        8_000,
    ]


def test_k_after_hinglish_ke_does_not_inflate_the_next_number() -> None:
    assert find_amounts("Sharma ji k 450") == [45_000]


def test_output_is_always_int_paise() -> None:
    for text, _ in SECTION_5_4:
        value = parse_amount(text)
        assert isinstance(value, int)


def test_tokens_point_back_into_the_original_text() -> None:
    text = "शर्मा  जी ₹४५०, कल"
    for token in tokenize(text):
        assert text[token.start : token.end] == token.text


def test_match_key_folds_case_nukta_and_chandrabindu() -> None:
    assert match_key("Sharma") == "sharma"
    assert match_key("ज़्यादा") == match_key("ज्यादा")
    assert match_key("पाँच") == match_key("पांच")


@pytest.mark.parametrize(
    ("value", "paise"),
    [("450", 45_000), ("450.5", 45_050), ("0", None), ("-5", None), ("abc", None), ("NaN", None)],
)
def test_rupees_to_paise(value: str, paise: int | None) -> None:
    assert rupees_to_paise(value) == paise


@pytest.mark.parametrize(
    ("paise", "text"),
    [
        (0, "₹0"),
        (45_000, "₹450"),
        (45_050, "₹450.50"),
        (150_000, "₹1,500"),
        (10_000_000, "₹1,00,000"),
        (1_234_567_800, "₹1,23,45,678"),
        (-50_000, "-₹500"),
    ],
)
def test_format_inr_uses_indian_grouping(paise: int, text: str) -> None:
    assert format_inr(paise) == text
