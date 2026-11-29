"""Transliteration and fuzzy matching tests for feature 04."""

from __future__ import annotations

import pytest

from app.services.transliteration import (
    canonical_form,
    fuzzy_distance,
    is_confident_match,
    name_words,
    remove_nukta,
    strip_honorifics,
    transliterate_devanagari,
    transliterate_gujarati,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # Roman honorific stripping.
        ("Sharma ji", "Sharma"),
        ("Sharma jee", "Sharma"),
        ("Sharma sahab", "Sharma"),
        ("Sharma saheb", "Sharma"),
        ("Sharma bhai", "Sharma"),
        ("Sharma uncle", "Sharma"),
        ("Sharma aunty", "Sharma"),
        ("Sharma bhaiya", "Sharma"),
        ("Sharma didi", "Sharma"),
        # Devanagari honorifics.
        ("शर्मा जी", "शर्मा"),
        ("शर्मा साहब", "शर्मा"),
        ("शर्मा भाई", "शर्मा"),
        # Gujarati honorifics.
        ("શર્મા જી", "શર્મા"),
        ("શર્મા સાહેબ", "શર્મા"),
        ("પટેલ ભાઈ", "પટેલ"),
        # Multiple honorifics.
        ("Sharma ji sahab", "Sharma"),
        # No honorific.
        ("Rakesh Sharma", "Rakesh Sharma"),
        # Only honorific (edge case: returns original).
        ("ji", "ji"),
    ],
)
def test_strip_honorifics(name: str, expected: str) -> None:
    assert strip_honorifics(name) == expected


@pytest.mark.parametrize(
    ("devanagari", "roman"),
    [
        # Basic consonants with inherent 'a'.
        ("शर्मा", "sharma"),
        ("वर्मा", "varma"),
        ("गुप्ता", "gupta"),
        # Vowel signs (matras).
        ("रामजी", "ramajii"),
        ("सुनीता", "suniitaa"),
        ("मोहन", "mohana"),
        # Virama (halant) suppresses inherent 'a'.
        ("स्वर", "svara"),
        ("प्रकाश", "prakasha"),
        # Anusvara and visarga.
        ("अंबर", "anbara"),
        ("दुःख", "duhkha"),
        # Nukta forms (क़ -> q, ज़ -> z).
        ("फ़रीद", "fariida"),
        ("नाज़िम", "naajima"),
        # Mixed.
        ("राकेश शर्मा", "raakesha sharma"),
    ],
)
def test_transliterate_devanagari(devanagari: str, roman: str) -> None:
    assert transliterate_devanagari(devanagari) == roman


@pytest.mark.parametrize(
    ("gujarati", "roman"),
    [
        # Basic consonants.
        ("શર્મા", "sharma"),
        ("પટેલ", "patela"),
        ("દેસાઈ", "desaai"),
        # Vowel signs.
        ("રાજેશ", "rajesha"),
        ("સુનીતા", "suniitaa"),
        # Virama.
        ("સ્વર", "svara"),
        # Anusvara.
        ("અંબર", "anbara"),
        # Mixed.
        ("રાકેશ શર્મા", "raakesha sharma"),
    ],
)
def test_transliterate_gujarati(gujarati: str, roman: str) -> None:
    assert transliterate_gujarati(gujarati) == roman


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # Roman: lowercase, stripped honorifics.
        ("Sharma ji", "sharma"),
        ("Rakesh Sharma", "rakesh sharma"),
        ("VERMA UNCLE", "verma"),
        # Devanagari: transliterated.
        ("शर्मा जी", "sharma"),
        ("राकेश शर्मा", "raakesha sharma"),
        ("वर्मा साहब", "varma"),
        # Gujarati: transliterated.
        ("શર્મા જી", "sharma"),
        ("પટેલ ભાઈ", "patela"),
        # Mixed scripts (edge case: each detected separately).
        ("Sharma शर्मा", "sharma sharma"),
        # Already canonical.
        ("sharma", "sharma"),
    ],
)
def test_canonical_form(name: str, expected: str) -> None:
    assert canonical_form(name) == expected


def test_transliteration_equivalence() -> None:
    """The same name in different scripts produces the same canonical form."""
    assert canonical_form("Sharma ji") == canonical_form("शर्मा जी") == canonical_form("શર્મા જી")
    assert canonical_form("Verma uncle") == canonical_form("वर्मा साहब")
    assert canonical_form("Patel bhai") == canonical_form("પટેલ ભાઈ")


def test_nukta_removal() -> None:
    """Nukta forms are normalized to base forms."""
    assert remove_nukta("क़") == "क"
    assert remove_nukta("ज़") == "ज"
    assert remove_nukta("फ़रीद") == "फरीद"


@pytest.mark.parametrize(
    ("a", "b", "min_ratio"),
    [
        # Exact matches.
        ("sharma", "sharma", 1.0),
        # Typos.
        ("sharma", "sharme", 0.9),
        ("verma", "verna", 0.8),
        # Transliteration variations.
        ("raakesh", "rakesh", 0.8),
        ("suneeta", "sunita", 0.8),
        # Different names.
        ("sharma", "gupta", 0.0),
        ("verma", "patel", 0.0),
    ],
)
def test_fuzzy_distance(a: str, b: str, min_ratio: float) -> None:
    ratio = fuzzy_distance(a, b)
    if min_ratio == 1.0:
        assert ratio == 1.0
    else:
        assert ratio >= min_ratio


@pytest.mark.parametrize(
    ("ratio", "confident"),
    [
        (1.0, True),
        (0.95, True),
        (0.85, True),
        (0.84, False),
        (0.7, False),
        (0.5, False),
    ],
)
def test_is_confident_match(ratio: float, confident: bool) -> None:
    assert is_confident_match(ratio) == confident


def test_name_words() -> None:
    assert name_words("rakesh sharma") == {"rakesh", "sharma"}
    assert name_words("verma") == {"verma"}
    assert name_words("anil kumar verma") == {"anil", "kumar", "verma"}
