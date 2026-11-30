"""Customer name resolution (feature 04). Pure functions: no DB, no LLM, no network.

``resolve(spoken, roster, aliases)`` maps a spoken name to **one** customer of the shop, to a
short list of candidates ("which one?"), or to nobody. It never guesses: a false "which
one?" is cheap, while an entry attached to the wrong customer is a dispute (SPEC.md 6.3).
The caller passes only the current shop's roster and aliases (loaded through the
shop-scoped session), so resolution can never see another shop's customers.

Pipeline, for the spoken name and for every roster name alike:

1. ``normalize_name``: NFC, lowercase, punctuation and nukta removed (``numbers.match_key``),
   honorifics dropped as separate words or glued on ("Sharmaji", "शर्माजी", "હિરેનભાઈ"),
   and the case/possessive endings that extraction leaves on names (ke, ka, ki, ko, ne;
   Marathi -चे -ची -च्या -ना -नी -ला -कडे; Gujarati -ના -ને -એ -નું). Comparison only:
   stored names and ``raw_text`` are never changed.
2. ``transliterate``: Devanagari and Gujarati to loose Roman, with a hand-written table and
   Hindi-style schwa deletion. Gujarati is mapped onto Devanagari by the fixed Unicode
   block offset (0x180), so both scripts share one table.
3. ``phonetic_key``: one loose Roman key per word (long vowels collapsed, w→v, z→j, ph→f,
   aspirates and sh→s merged, doubled letters collapsed, closed-syllable e→a). The
   trailing schwa is dropped by step 2, where it is visible (राम -> ram); a written Roman
   final "a" is usually a long ā (Sharma = शर्मा) and is kept. "Sharma ji", "Sharmaji",
   "शर्मा जी" and "Sharma uncle" all become ``"sarma"``; वर्मा and Verma both ``"varma"``.
4. Scoring (``difflib.SequenceMatcher`` ratio between word keys) and the matching order
   below. The thresholds are constants with their reasons next to them.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import permutations
from typing import Final, Literal

from app.services.numbers import match_key, tokenize

# ------------------------------------------------------------------------ thresholds
#
# Scores are SequenceMatcher ratios (2 * matches / total length) between phonetic word keys,
# so 1.0 means the keys are equal. Keys are short (3-8 letters), which makes the steps
# coarse; the values below were checked against every seeded name (tests/test_resolve.py).

# One dropped letter in a 5-letter key ("srma" for "sarma", i.e. "Shrma") scores 0.889 and
# one in a 4-letter key 0.857: still the customer. One substituted letter in a 5-letter key
# ("sunil" vs "sunit") scores 0.8 and must NOT be a silent match: as likely another person.
MATCH_MIN: Final = 0.85
# Below this the names are different ("Sunil" vs "Anil" = 0.67, "Mohit" vs "Mehta" = 0.67,
# "Chavan" vs "Chauhan" = 0.73). From here up a customer is worth asking about.
CANDIDATE_MIN: Final = 0.75
# A fuzzy match must beat the runner-up by this much, otherwise both are listed. 0.1 is one
# letter's worth of difference on a typical 5-6 letter key.
MATCH_MARGIN: Final = 0.1
# A fuzzy fit where one key is the other plus an ending ("Amit" vs "Amita" = 0.89, "Ram" vs
# "Rama") is as likely another person as a typo: capped here, still worth asking about,
# never a silent match.
UNSURE_CAP: Final = 0.8
# Different first letters ("Prakash" vs "Rakesh" = 0.91, "Sharma" vs "Verma" = 0.8, "Jadhav"
# vs "Yadav") are different names: typos and transliteration keep the first sound (the key
# already merges w/v, z/j, sh/s). Capped below CANDIDATE_MIN, so never even a candidate.
DIFFERENT_INITIAL_CAP: Final = 0.7
# "Which one?" lists at most this many customers.
MAX_CANDIDATES: Final = 3

Kind = Literal["match", "ambiguous", "unknown"]
Rule = Literal["alias", "exact_name", "exact_word", "fuzzy"]
EXACT_RULES: Final[frozenset[str]] = frozenset({"alias", "exact_name", "exact_word"})


@dataclass(frozen=True, slots=True)
class RosterCustomer:
    id: str
    name: str
    area: str | None = None


@dataclass(frozen=True, slots=True)
class AliasRow:
    id: str
    customer_id: str
    alias_key: str


@dataclass(frozen=True, slots=True)
class Candidate:
    customer_id: str
    name: str
    score: float
    rule: Rule


@dataclass(frozen=True, slots=True)
class Resolution:
    kind: Kind
    normalized_key: str  # the spoken name's key; "" if nothing name-like was left
    customer_id: str | None = None  # set only for kind == "match"
    candidates: tuple[Candidate, ...] = field(default_factory=tuple)

    @property
    def rule(self) -> Rule | None:
        return self.candidates[0].rule if self.kind == "match" and self.candidates else None


# ---------------------------------------------------------------- normalisation lists

# Honorifics, as separate words (all scripts) and glued onto a Roman or Indic name.
ROMAN_HONORIFICS: Final = frozenset(
    {
        "ji", "jee", "sahab", "saheb", "sahib", "bhai", "bhau", "uncle", "aunty", "auntie",
        "kaka", "kaki", "tai", "didi", "bhabhi", "seth", "sethji", "ben", "behen", "behenji",
        "mausi", "bhaiya", "bhaiyya", "chacha", "chachi", "mama", "mami", "dada",
    }
)  # fmt: skip
# Only these are stripped when glued onto a Roman name ("Sharmaji", "Hirenbhai"), and only
# when at least MIN_STEM letters remain ("Viji" stays "viji").
ROMAN_GLUED: Final = (
    "sahab", "saheb", "bhabhi", "uncle", "aunty", "behen", "mausi", "didi", "kaka", "kaki",
    "bhai", "bhau", "seth", "jee", "tai", "ben", "ji",
)  # fmt: skip
DEVANAGARI_HONORIFICS: Final = frozenset(
    match_key(w)
    for w in (
        "जी", "साहब", "साहेब", "भाई", "भाऊ", "काका", "काकी", "ताई", "दीदी", "अंकल", "आंटी",
        "शेठ", "सेठ", "भैया", "भाभी", "मामा", "मामी", "चाचा", "चाची", "दादा", "मावशी",
    )
)  # fmt: skip
GUJARATI_HONORIFICS: Final = frozenset(
    match_key(w) for w in ("જી", "ભાઈ", "બેન", "બહેન", "કાકા", "કાકી", "શેઠ", "સાહેબ", "ભાભી", "મામા")
)
INDIC_HONORIFICS: Final = DEVANAGARI_HONORIFICS | GUJARATI_HONORIFICS
# Glued Indic honorifics, longest first ("शर्माजी", "હિરેનભાઈ", "सुनंदाताई").
INDIC_GLUED: Final = tuple(sorted(INDIC_HONORIFICS, key=len, reverse=True))

# Case and possessive words written separately after a name.
CASE_WORDS: Final = frozenset(
    match_key(w)
    for w in (
        "ke", "ka", "ki", "ko", "ne", "se", "के", "का", "की", "को", "ने", "से",
        "यांचे", "यांची", "यांच्या", "यांना", "यांनी", "यांकडे", "यांचा", "या",
        "ના", "ને", "નું", "એ", "ની", "નો",
    )
)  # fmt: skip
# Endings glued onto a name or an honorific (Marathi, then Gujarati). "Safe" ones are
# stripped from any word. "Risky" ones are also how real names end (मीना, कमला, રચના), so
# they are stripped only from an honorific ("काकांना", "જીના") or after the plural-respect
# anusvara ("शर्मांना").
SAFE_SUFFIXES: Final = ("च्या", "कडे", "चे", "ची", "चा", "નું", "ને", "એ")
RISKY_SUFFIXES: Final = ("ना", "नी", "ला", "ના", "ની", "નો")
INDIC_SUFFIXES: Final = tuple(sorted({*SAFE_SUFFIXES, *RISKY_SUFFIXES}, key=len, reverse=True))
ANUSVARA: Final = ("ं", "ં")
_NASAL_SIGNS: Final = frozenset({"ँ", "ं", "ઁ", "ં"})
MIN_STEM: Final = 3  # Roman letters left after removing a glued honorific
MIN_INDIC_STEM: Final = 2  # Indic characters left (a consonant and a vowel sign)

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_GUJARATI = re.compile(r"[઀-૿]")


# ---------------------------------------------------------------------- normalise


@dataclass(frozen=True, slots=True)
class _Word:
    text: str  # as written (NFC), suffixes and glued honorifics removed
    key: str  # match_key(text)


def _strip_indic_suffix(text: str, key: str) -> tuple[str, str, bool]:
    """Remove one case ending. Returns (text, key, stripped)."""
    for suffix in INDIC_SUFFIXES:
        if not key.endswith(suffix) or len(key) <= len(suffix):
            continue
        stem_key = key[: -len(suffix)]
        stem_text = text[: -len(suffix)] if text.endswith(suffix) else text
        respect = stem_key.endswith(ANUSVARA)
        bare_key = stem_key[:-1] if respect else stem_key
        bare_text = stem_text[:-1] if respect and stem_text[-1:] in _NASAL_SIGNS else stem_text
        honorific = bare_key in INDIC_HONORIFICS or bare_key.endswith(INDIC_GLUED)
        if not (suffix in SAFE_SUFFIXES or respect or honorific):
            continue
        if honorific or len(bare_key) >= MIN_INDIC_STEM:
            return bare_text, bare_key, True
    return text, key, False


def _strip_glued(text: str, key: str) -> tuple[str, str]:
    """ "sharmaji" -> "sharma", "शर्माजी" -> "शर्मा", "હિરેનભાઈ" -> "હિરેન"."""
    if key.isascii():
        for honorific in ROMAN_GLUED:
            if key.endswith(honorific) and len(key) - len(honorific) >= MIN_STEM:
                cut = len(honorific)
                return text[:-cut], key[:-cut]
        return text, key
    for honorific in INDIC_GLUED:
        if key.endswith(honorific) and len(key) - len(honorific) >= MIN_INDIC_STEM:
            stem_key = key[: -len(honorific)]
            stem_text = text[: -len(honorific)] if text.endswith(honorific) else text
            return stem_text, stem_key
    return text, key


def _clean_word(text: str) -> _Word | None:
    """One word without its honorific and case ending, or None when nothing is left."""
    key = match_key(text)
    if key in ROMAN_HONORIFICS or key in INDIC_HONORIFICS or key in CASE_WORDS:
        return None
    if not key.isascii():
        text, key, _ = _strip_indic_suffix(text, key)
        if key in INDIC_HONORIFICS:
            return None
    text, key = _strip_glued(text, key)
    if not key.isascii() and key in INDIC_HONORIFICS:
        return None
    return _Word(text=text, key=key) if key else None


def _clean_words(name: str) -> list[_Word]:
    text = unicodedata.normalize("NFC", name)
    words: list[_Word] = []
    for token in tokenize(text):
        if token.kind != "word":
            continue
        word = _clean_word(token.text.rstrip("."))
        if word is not None:
            words.append(word)
    return words


def normalize_name(name: str) -> list[str]:
    """The name's words for comparison: lowercase, no nukta, no honorific or case ending,
    still in their own script. ``"शर्मा काकांचे"`` -> ``["शर्मा"]``."""
    return [w.key for w in _clean_words(name)]


def display_name(spoken: str) -> str:
    """The name a new customer gets: honorifics and case endings removed, every word kept in
    its own script, Roman words capitalised. ``"ramesh ji"`` -> ``"Ramesh"``."""
    parts = [
        w.text[:1].upper() + w.text[1:].lower() if w.key.isascii() else w.text
        for w in _clean_words(spoken)
    ]
    return " ".join(parts)


# -------------------------------------------------------------------- transliterate

_CONSONANTS: Final[dict[str, str]] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j",
    "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t",
    "थ": "th", "द": "d", "ध": "dh", "न": "n", "ऩ": "n", "प": "p", "फ": "ph", "ब": "b",
    "भ": "bh", "म": "m", "य": "y", "र": "r", "ऱ": "r", "ल": "l", "ळ": "l", "ऴ": "l",
    "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}  # fmt: skip
_VOWELS: Final[dict[str, str]] = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri", "ॠ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e", "ऎ": "e", "ऑ": "o", "ऒ": "o",
}  # fmt: skip
_MATRAS: Final[dict[str, str]] = {
    "ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri", "ॄ": "ri", "े": "e",
    "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॆ": "e", "ॉ": "o", "ॊ": "o",
}  # fmt: skip
_VIRAMA: Final = "\u094d"  # virama
_NASAL: Final = frozenset({"\u0902", "\u0901"})  # anusvara, chandrabindu
_VISARGA: Final = "\u0903"  # visarga
_LABIALS: Final = frozenset({"p", "ph", "b", "bh", "m"})
_GUJARATI_OFFSET: Final = 0x180  # Gujarati mirrors the Devanagari block


@dataclass
class _Unit:
    """One syllable: a consonant cluster (maybe empty) and its vowel."""

    cons: list[str]
    vowel: str | None  # None after a virama
    inherent: bool  # the vowel is the inherent schwa (no vowel sign written)
    nasal: bool = False
    visarga: bool = False
    open_cluster: bool = False  # ended with a virama: the next consonant joins the cluster


def _to_devanagari(ch: str) -> str:
    code = ord(ch)
    if 0x0A80 <= code <= 0x0AFF:
        return chr(code - _GUJARATI_OFFSET)
    return ch


def _units(text: str) -> list[_Unit]:
    units: list[_Unit] = []
    for raw in text:
        ch = _to_devanagari(raw)
        last = units[-1] if units else None
        if ch in _CONSONANTS:
            if last is not None and last.open_cluster:
                last.cons.append(_CONSONANTS[ch])
                last.vowel, last.inherent, last.open_cluster = "a", True, False
            else:
                units.append(_Unit(cons=[_CONSONANTS[ch]], vowel="a", inherent=True))
        elif ch in _MATRAS and last is not None:
            last.vowel, last.inherent, last.open_cluster = _MATRAS[ch], False, False
        elif ch == _VIRAMA and last is not None and last.cons:
            last.vowel, last.inherent, last.open_cluster = None, False, True
        elif ch in _VOWELS:
            units.append(_Unit(cons=[], vowel=_VOWELS[ch], inherent=False))
        elif ch in _NASAL and last is not None:
            last.nasal = True
        elif ch == _VISARGA and last is not None:
            last.visarga = True
        # Anything else (nukta, ZWJ, avagraha) carries no sound we compare on.
    return units


def _schwa_deleted(units: list[_Unit]) -> list[bool]:
    """Hindi-style schwa deletion, right to left: a word-final schwa after a single
    consonant (राम -> ram), and a medial one between a vowel and a single consonant plus
    vowel (कमला -> kamla, कुलकर्णी -> kulkarni), never two in a row (मोहन -> mohan)."""
    n = len(units)
    deleted = [False] * n
    for i in reversed(range(n)):
        unit = units[i]
        if not unit.inherent or not unit.cons or unit.nasal or unit.visarga:
            continue
        if i == n - 1:
            deleted[i] = n >= 2 and len(unit.cons) == 1
            continue
        if i == 0 or deleted[i + 1] or len(unit.cons) != 1:
            continue
        nxt = units[i + 1]
        if len(nxt.cons) == 1 and nxt.vowel is not None:
            deleted[i] = True
    return deleted


def _romanize_indic(text: str) -> str:
    units = _units(text)
    deleted = _schwa_deleted(units)
    out: list[str] = []
    for i, unit in enumerate(units):
        out.append("".join(unit.cons))
        if unit.vowel is not None and not deleted[i]:
            out.append(unit.vowel)
        if unit.nasal:
            nxt = units[i + 1] if i + 1 < len(units) else None
            first = nxt.cons[0] if nxt is not None and nxt.cons else None
            if first in _LABIALS:
                out.append("m")
            elif first == "h" and i + 1 == len(units) - 1:
                out.append("ng")  # सिंह -> singh
            else:
                out.append("n")
        if unit.visarga:
            out.append("h")
    return "".join(out)


def transliterate(word: str) -> str:
    """Loose lowercase Roman for one word in any of the three scripts. Deterministic."""
    key = match_key(word)
    if key.isascii():
        return key
    out: list[str] = []
    run: list[str] = []
    for ch in key:
        if _DEVANAGARI.match(ch) or _GUJARATI.match(ch):
            run.append(ch)
            continue
        if run:
            out.append(_romanize_indic("".join(run)))
            run = []
        out.append(ch)
    if run:
        out.append(_romanize_indic("".join(run)))
    return "".join(out)


# ---------------------------------------------------------------------- phonetic key

_KEY_STEPS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"[^a-z]"), ""),
    (re.compile(r"ph"), "f"),
    (re.compile(r"ck"), "k"),
    (re.compile(r"q"), "k"),
    (re.compile(r"x"), "ks"),
    (re.compile(r"w"), "v"),
    (re.compile(r"z"), "j"),
    (re.compile(r"ee"), "i"),
    (re.compile(r"oo"), "u"),
    (re.compile(r"ey$"), "e"),
    # Aspirates and sh: kh/gh/ch/jh/th/dh/bh -> k g c j t d b; sh -> s (sh and s are close).
    (re.compile(r"([kgcjtdbps])h"), r"\1"),
    # A closed-syllable e is often a written schwa in Roman Indian names: Verma = वर्मा.
    (re.compile(r"e(?=[^aeiou](?:[^aeiou]|$))"), "a"),
    (re.compile(r"(.)\1+"), r"\1"),  # doubled letters, including aa ii uu
)


def phonetic_key(roman: str) -> str:
    """The loose key two spellings of one name share: ``"Sharma"``, ``"sharmaa"`` -> ``"sarma"``."""
    key = roman.lower()
    for pattern, replacement in _KEY_STEPS:
        key = pattern.sub(replacement, key)
    return key


def word_keys(name: str) -> list[str]:
    """Phonetic keys of the name's words (honorifics and case endings removed)."""
    return [k for k in (phonetic_key(transliterate(w)) for w in normalize_name(name)) if k]


def name_key(name: str) -> str:
    """The normalised key of a whole name: what aliases are stored under."""
    return " ".join(word_keys(name))


def _roster_keys(name: str) -> list[str]:
    keys = word_keys(name)
    if keys:
        return keys
    # A roster name made only of honorific-like words ("Seth"): compare it as written.
    words = [t.key for t in tokenize(name) if t.kind == "word"]
    return [k for k in (phonetic_key(transliterate(w)) for w in words) if k]


# ------------------------------------------------------------------------- scoring


def similarity(a: str, b: str) -> float:
    """SequenceMatcher ratio of two keys, rounded so scores compare stably."""
    if a == b:
        return 1.0
    return round(SequenceMatcher(None, a, b, autojunk=False).ratio(), 3)


def fit(spoken: str, roster: str) -> float:
    """``similarity``, capped for a different first letter (``DIFFERENT_INITIAL_CAP``) or a
    different ending only (``UNSURE_CAP``)."""
    score = similarity(spoken, roster)
    if score == 1.0:
        return score
    if spoken[:1] != roster[:1]:
        return min(score, DIFFERENT_INITIAL_CAP)
    if spoken.startswith(roster) or roster.startswith(spoken):
        return min(score, UNSURE_CAP)
    return score


def _score(spoken: list[str], customer: list[str]) -> tuple[float, Rule]:
    """How well the spoken words fit one customer's name words.

    One spoken word: its best fit among the customer's words. Several: every spoken word
    must fit a different word of the name, and the weakest fit is the score (so "Sunil
    Verma" never fits "Anil Verma" through the shared surname alone)."""
    if not spoken or not customer or len(spoken) > len(customer):
        return 0.0, "fuzzy"
    if len(spoken) == 1:
        best = max(fit(spoken[0], c) for c in customer)
        return best, ("exact_word" if best == 1.0 else "fuzzy")
    best = 0.0
    for chosen in permutations(customer, len(spoken)):
        weakest = min(fit(s, c) for s, c in zip(spoken, chosen, strict=True))
        best = max(best, weakest)
    return best, ("exact_name" if best == 1.0 else "fuzzy")


def resolve(spoken: str, roster: list[RosterCustomer], aliases: list[AliasRow]) -> Resolution:
    """Who ``spoken`` means, among ``roster`` (one shop's customers) and its ``aliases``.

    Matching order:

    1. an alias with exactly this key: ``match``;
    2. exactly one customer whose full name, first name or surname has this key: ``match``
       (several: ``ambiguous``, all of them);
    3. a fuzzy/phonetic score of at least ``MATCH_MIN`` that beats the runner-up by at
       least ``MATCH_MARGIN``: ``match``;
    4. otherwise every customer scoring at least ``CANDIDATE_MIN`` and within the margin of
       the best (top 3): ``ambiguous``. One weak candidate is ``ambiguous`` too: the caller
       asks "did you mean ...?" rather than guessing;
    5. nobody at ``CANDIDATE_MIN``: ``unknown``. Never a best guess.
    """
    words = word_keys(spoken)
    key = " ".join(words)
    if not words:
        return Resolution(kind="unknown", normalized_key="")
    by_id = {c.id: c for c in roster}

    for alias in aliases:
        if alias.alias_key == key and alias.customer_id in by_id:
            customer = by_id[alias.customer_id]
            return Resolution(
                kind="match",
                normalized_key=key,
                customer_id=customer.id,
                candidates=(Candidate(customer.id, customer.name, 1.0, "alias"),),
            )

    scored: list[Candidate] = []
    for customer in roster:
        score, rule = _score(words, _roster_keys(customer.name))
        if score >= CANDIDATE_MIN:
            scored.append(Candidate(customer.id, customer.name, score, rule))
    scored.sort(key=lambda c: (-c.score, c.name.lower(), c.customer_id))
    if not scored:
        return Resolution(kind="unknown", normalized_key=key)

    exact = [c for c in scored if c.rule in EXACT_RULES]
    if len(exact) == 1:
        return Resolution("match", key, exact[0].customer_id, (exact[0],))
    if len(exact) > 1:
        return Resolution("ambiguous", key, None, tuple(exact[:MAX_CANDIDATES]))

    best = scored[0]
    runner_up = scored[1].score if len(scored) > 1 else 0.0
    if best.score >= MATCH_MIN and best.score - runner_up >= MATCH_MARGIN:
        return Resolution("match", key, best.customer_id, (best,))
    near = [c for c in scored if c.score >= best.score - MATCH_MARGIN]
    return Resolution("ambiguous", key, None, tuple(near[:MAX_CANDIDATES]))


def shares_name_word(customer_id: str, roster: list[RosterCustomer]) -> bool:
    """True when another customer of the shop has a name word with the same key ("Rakesh
    Sharma" and "Sunita Sharma"). Then replies and cards show the area as well."""
    own = next((c for c in roster if c.id == customer_id), None)
    if own is None:
        return False
    mine = set(_roster_keys(own.name))
    return any(mine & set(_roster_keys(other.name)) for other in roster if other.id != customer_id)
