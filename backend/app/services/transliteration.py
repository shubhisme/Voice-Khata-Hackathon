"""Transliteration and fuzzy name matching for feature 04.

Handles Roman (Hinglish), Devanagari (Hindi/Marathi) and Gujarati scripts. Maps names to a
canonical form for matching: lowercase, NFC, nukta removed, honorifics stripped, transliterated
to Roman, and fuzzy distance measured with Levenshtein.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Final

# Honorifics to strip (after lowercasing and before transliteration).
# "ji", "jee", "sahab", "bhai" (Roman), जी/साहब/भाई (Devanagari), જી/સાહેબ/ભાઈ (Gujarati),
# and "uncle" / "aunty" / "bhaiya" / "didi" / "kaka" (Marathi).
HONORIFICS: Final = frozenset(
    {
        "ji",
        "jee",
        "sahab",
        "saheb",
        "saahab",
        "bhai",
        "uncle",
        "aunty",
        "auntie",
        "bhaiya",
        "bhaiyya",
        "didi",
        "kaka",
        "काका",  # Marathi kaka
        "जी",
        "साहब",
        "साहेब",
        "भाई",
        "भैया",
        "दीदी",
        "અંકલ",  # Gujarati uncle
        "આંટી",  # aunty
        "જી",
        "સાહેબ",
        "ભાઈ",
        "દીદી",
    }
)

# Devanagari consonants to Roman (without diacritics).
# Covers Hindi and Marathi. Shared forms only; dialect differences (e.g., Marathi ळ) handled below.
_DEVANAGARI_CONSONANTS: Final = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "ng",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "ny",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
    "ळ": "l",  # Marathi retroflex l
    "क़": "q",  # nukta forms
    "ख़": "kh",
    "ग़": "gh",
    "ज़": "z",
    "ड़": "r",
    "ढ़": "rh",
    "फ़": "f",
    "य़": "y",
}
_DEVANAGARI_VOWELS: Final = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ii",
    "उ": "u",
    "ऊ": "uu",
    "ऋ": "ri",
    "ॠ": "rii",
    "ऌ": "li",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऑ": "o",  # used for English borrowings
}
_DEVANAGARI_MATRAS: Final = {
    "\u093e": "aa",  # ा
    "\u093f": "i",  # ि
    "\u0940": "ii",  # ी
    "\u0941": "u",  # ु
    "\u0942": "uu",  # ू
    "\u0943": "ri",  # ृ
    "\u0944": "rii",  # ॄ
    "\u0962": "li",  # ॢ
    "\u0947": "e",  # े
    "\u0948": "ai",  # ै
    "\u094b": "o",  # ो
    "\u094c": "au",  # ौ
    "\u0949": "o",  # ॉ
}

# Gujarati consonants to Roman.
_GUJARATI_CONSONANTS: Final = {
    "ક": "k",
    "ખ": "kh",
    "ગ": "g",
    "ઘ": "gh",
    "ઙ": "ng",
    "ચ": "ch",
    "છ": "chh",
    "જ": "j",
    "ઝ": "jh",
    "ઞ": "ny",
    "ટ": "t",
    "ઠ": "th",
    "ડ": "d",
    "ઢ": "dh",
    "ણ": "n",
    "ત": "t",
    "થ": "th",
    "દ": "d",
    "ધ": "dh",
    "ન": "n",
    "પ": "p",
    "ફ": "ph",
    "બ": "b",
    "ભ": "bh",
    "મ": "m",
    "ય": "y",
    "ર": "r",
    "લ": "l",
    "વ": "v",
    "શ": "sh",
    "ષ": "sh",
    "સ": "s",
    "હ": "h",
    "ળ": "l",
}
_GUJARATI_VOWELS: Final = {
    "અ": "a",
    "આ": "aa",
    "ઇ": "i",
    "ઈ": "ii",
    "ઉ": "u",
    "ઊ": "uu",
    "ઋ": "ri",
    "ઍ": "e",
    "એ": "e",
    "ઐ": "ai",
    "ઑ": "o",
    "ઓ": "o",
    "ઔ": "au",
}
_GUJARATI_MATRAS: Final = {
    "\u0abe": "aa",  # ા
    "\u0abf": "i",  # િ
    "\u0ac0": "ii",  # ી
    "\u0ac1": "u",  # ુ
    "\u0ac2": "uu",  # ૂ
    "\u0ac3": "ri",  # ૃ
    "\u0ac5": "e",  # ૅ
    "\u0ac7": "e",  # ે
    "\u0ac8": "ai",  # ૈ
    "\u0ac9": "o",  # ૉ
    "\u0acb": "o",  # ો
    "\u0acc": "au",  # ૌ
}

# Nukta forms to base forms (Devanagari and Gujarati).
_NUKTA_FORMS: Final = {
    "\u0958": "\u0915",  # क़ -> क
    "\u0959": "\u0916",  # ख़ -> ख
    "\u095a": "\u0917",  # ग़ -> ग
    "\u095b": "\u091c",  # ज़ -> ज
    "\u095c": "\u0921",  # ड़ -> ड
    "\u095d": "\u0922",  # ढ़ -> ढ
    "\u095e": "\u092b",  # फ़ -> फ
    "\u095f": "\u092f",  # य़ -> य
}

_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def remove_nukta(text: str) -> str:
    """Remove nukta diacritics (Devanagari and Gujarati) for fuzzy matching."""
    out = text
    for composed, base in _NUKTA_FORMS.items():
        out = out.replace(composed, base)
    # Also remove the combining nukta (U+093C Devanagari, U+0ABC Gujarati).
    return out.replace("\u093c", "").replace("\u0abc", "")


def normalize_text(text: str) -> str:
    """NFC, lowercase, no nukta, chandrabindu -> anusvara. Used before transliteration."""
    out = unicodedata.normalize("NFC", text).lower()
    out = remove_nukta(out)
    # Chandrabindu (ँ, ઁ) -> anusvara (ं, ં) for consistency.
    out = out.replace("\u0901", "\u0902").replace("\u0a81", "\u0a82")
    return out


def strip_honorifics(text: str) -> str:
    """Remove honorifics from a name: "Sharma ji" -> "Sharma", "शर्मा जी" -> "शर्मा"."""
    words = _WORD_RE.findall(text)
    filtered = [w for w in words if normalize_text(w) not in HONORIFICS]
    return " ".join(filtered) if filtered else text


def transliterate_devanagari(text: str) -> str:
    """Devanagari to Roman (without diacritics). Covers Hindi and Marathi."""
    result: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        # Standalone vowels.
        if ch in _DEVANAGARI_VOWELS:
            result.append(_DEVANAGARI_VOWELS[ch])
            i += 1
            continue
        # Consonants.
        if ch in _DEVANAGARI_CONSONANTS:
            result.append(_DEVANAGARI_CONSONANTS[ch])
            # Check for a following matra (vowel sign).
            if i + 1 < len(text) and text[i + 1] in _DEVANAGARI_MATRAS:
                result.append(_DEVANAGARI_MATRAS[text[i + 1]])
                i += 2
            elif i + 1 < len(text) and text[i + 1] == "\u094d":
                # Virama (halant): silent vowel, skip the virama and the inherent 'a'.
                i += 2
            else:
                # Inherent 'a' after a consonant with no matra.
                result.append("a")
                i += 1
            continue
        # Anusvara (ं) and visarga (ः).
        if ch == "\u0902":
            result.append("n")
            i += 1
            continue
        if ch == "\u0903":
            result.append("h")
            i += 1
            continue
        # Non-Devanagari (spaces, punctuation, digits, Roman): pass through.
        result.append(ch)
        i += 1
    return "".join(result)


def transliterate_gujarati(text: str) -> str:
    """Gujarati to Roman (without diacritics)."""
    result: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in _GUJARATI_VOWELS:
            result.append(_GUJARATI_VOWELS[ch])
            i += 1
            continue
        if ch in _GUJARATI_CONSONANTS:
            result.append(_GUJARATI_CONSONANTS[ch])
            if i + 1 < len(text) and text[i + 1] in _GUJARATI_MATRAS:
                result.append(_GUJARATI_MATRAS[text[i + 1]])
                i += 2
            elif i + 1 < len(text) and text[i + 1] == "\u0acd":
                # Virama (halant).
                i += 2
            else:
                result.append("a")
                i += 1
            continue
        if ch == "\u0a82":  # anusvara (ં)
            result.append("n")
            i += 1
            continue
        if ch == "\u0a83":  # visarga (ઃ)
            result.append("h")
            i += 1
            continue
        result.append(ch)
        i += 1
    return "".join(result)


def canonical_form(name: str) -> str:
    """The form used for fuzzy matching: normalized, honorifics stripped, transliterated, 
    lowercase Roman letters and spaces only.
    
    "Sharma ji" -> "sharma"
    "शर्मा जी" -> "sharma"
    "શર્મા જી" -> "sharma"
    """
    normalized = normalize_text(name)
    without_honorifics = strip_honorifics(normalized)
    # Detect script and transliterate.
    if any("\u0900" <= ch <= "\u097f" for ch in without_honorifics):
        # Devanagari range.
        transliterated = transliterate_devanagari(without_honorifics)
    elif any("\u0a80" <= ch <= "\u0aff" for ch in without_honorifics):
        # Gujarati range.
        transliterated = transliterate_gujarati(without_honorifics)
    else:
        # Already Roman or mixed.
        transliterated = without_honorifics
    # Keep only Roman letters and spaces, collapse whitespace.
    words = [w for w in _WORD_RE.findall(transliterated) if w.isascii()]
    return " ".join(words).lower()


def fuzzy_distance(a: str, b: str) -> float:
    """Similarity ratio in [0, 1]. 1.0 = identical, 0.0 = nothing in common.
    
    Uses SequenceMatcher (Ratcliff/Obershelp), which is fast and handles typos well.
    """
    return SequenceMatcher(None, a, b).ratio()


def is_confident_match(ratio: float) -> bool:
    """True if the similarity ratio is high enough to auto-match without asking."""
    # Threshold: 0.85 or higher is a confident match. This catches most typos and
    # transliteration variations while avoiding false positives.
    return ratio >= 0.85


def name_words(canonical: str) -> set[str]:
    """The set of words in a canonical name, for single-word matching."""
    return set(canonical.split())
