"""Number words and digit scripts to integer paise (SPEC.md section 5.4). Pure code, no LLM.

The parser runs on every utterance. In mock mode it is the only source of amounts; in real
mode it checks every amount the LLM reports (``app.nodes.extract_entries``). It never does
arithmetic on behalf of the user beyond reading one spoken number: "dedh sau" is 150,
"dhai hazaar" is 2500, "2k" is 2000.

Covered, in Roman (Hinglish), Devanagari (Hindi and Marathi forms) and Gujarati:

* multipliers: sau / सौ / शे / शंभर / સો (100), hazaar / हज़ार / हजार / હજાર (1000),
  lakh / लाख / લાખ (1,00,000), and a ``k`` suffix or token (2k = 2000);
* fractions: dedh / डेढ़ / दीड / દોઢ (1.5), dhai / ढाई / अडीच / અઢી (2.5), and the
  modifiers sawa / सवा (+¼), paune / पौने (minus ¼), saadhe / साढ़े / साडे / સાડા (+½);
* compounds written as one word: दीडशे, अडीचशे, दोनशे, દોઢસો, અઢીસો, બસો ...;
* counts (ek, do, teen ... / एक, दो ... / एक, दोन ... / એક, બે ...): only together with a
  multiplier or a money marker, because "do" is also "give";
* Devanagari and Gujarati digits, Indian and western digit grouping (1,50,000 / 150,000),
  up to two decimals, and the money markers ₹, rs, rupaye, rupees (and their scripts).

Matching uses a per-token key (lowercase, NFC, nukta removed, chandrabindu as anusvara), so
the original text is never changed: spans point back into it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Final, Literal

TokenKind = Literal["num", "word", "punct", "rupee"]

_INDIC_DIGITS: Final = {
    **{chr(0x0966 + i): str(i) for i in range(10)},  # Devanagari digits
    **{chr(0x0AE6 + i): str(i) for i in range(10)},  # Gujarati digits
}
_DIGIT = r"[0-9\u0966-\u096f\u0ae6-\u0aef]"
# Letters plus the Indic vowel signs and viramas (which ``\w`` does not cover), and the
# zero-width (non-)joiners used inside Indic words. Digits and the danda are excluded.
_LETTER = r"(?:[^\W\d_]|[\u0900-\u0963\u0970-\u097f\u0a80-\u0ae5\u0af0-\u0aff\u200c\u200d])"
_NUM = (
    rf"{_DIGIT}{{1,3}}(?:,{_DIGIT}{{2}})*,{_DIGIT}{{3}}(?!{_DIGIT})"  # 1,50,000
    rf"|{_DIGIT}{{1,3}}(?:,{_DIGIT}{{3}})+(?!{_DIGIT})"  # 150,000
    rf"|{_DIGIT}+(?:\.{_DIGIT}{{1,2}})?"  # 450 / 450.50
)
_TOKEN_RE: Final = re.compile(
    rf"(?P<num>{_NUM})(?P<k>[kK](?!{_LETTER}))?"
    rf"|(?P<word>{_LETTER}+(?:\.(?=\s|$))?)"
    r"|(?P<rupee>₹)"
    r"|(?P<punct>[,;:!?।॥\n]|\.(?!\d))",
)

_NUKTA_FORMS: Final = {
    "\u0958": "\u0915",  # क़ -> क
    "\u0959": "\u0916",
    "\u095a": "\u0917",
    "\u095b": "\u091c",  # ज़ -> ज
    "\u095c": "\u0921",
    "\u095d": "\u0922",  # ढ़ -> ढ
    "\u095e": "\u092b",
    "\u095f": "\u092f",
}


def match_key(word: str) -> str:
    """The form used for matching only: NFC, lowercase, no nukta, chandrabindu -> anusvara."""
    out = unicodedata.normalize("NFC", word).lower()
    for composed, base in _NUKTA_FORMS.items():
        out = out.replace(composed, base)
    out = out.replace("\u093c", "").replace("\u0abc", "")  # combining nukta (Devanagari, Gujarati)
    out = out.replace("\u0901", "\u0902").replace("\u0a81", "\u0a82")  # chandrabindu
    return out.rstrip(".")


def ascii_digits(text: str) -> str:
    return "".join(_INDIC_DIGITS.get(ch, ch) for ch in text)


@dataclass(frozen=True, slots=True)
class Token:
    kind: TokenKind
    text: str  # exactly as in the input
    key: str  # match_key(text) for words; ASCII digits for numbers
    start: int  # character offsets into the original text
    end: int
    value: Decimal | None = None  # numbers only
    k_suffix: bool = False  # "2k"


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    for m in _TOKEN_RE.finditer(text):
        if m.group("num") is not None:
            digits = ascii_digits(m.group("num")).replace(",", "")
            tokens.append(
                Token(
                    "num",
                    m.group(0),
                    digits,
                    m.start(),
                    m.end(),
                    value=Decimal(digits),
                    k_suffix=m.group("k") is not None,
                )
            )
        elif m.group("word") is not None:
            tokens.append(Token("word", m.group(0), match_key(m.group(0)), m.start(), m.end()))
        elif m.group("rupee") is not None:
            tokens.append(Token("rupee", m.group(0), "₹", m.start(), m.end()))
        else:
            tokens.append(Token("punct", m.group(0), m.group(0), m.start(), m.end()))
    return tokens


# ------------------------------------------------------------------------ vocabulary

MULTIPLIERS: Final[dict[str, int]] = {
    "sau": 100,
    "sou": 100,
    "सौ": 100,
    "शे": 100,
    "शंभर": 100,
    "સો": 100,
    "hazaar": 1000,
    "hazar": 1000,
    "hajar": 1000,
    "hajaar": 1000,
    "hazaar.": 1000,
    "हजार": 1000,
    "હજાર": 1000,
    "lakh": 100_000,
    "lac": 100_000,
    "लाख": 100_000,
    "લાખ": 100_000,
    "k": 1000,
}
# The multiplier spellings that can end a compound word (दीडशे, દોઢસો, दोनशे).
_COMPOUND_SUFFIXES: Final = ("शे", "सौ", "હજાર", "हजार", "સો")

FRACTIONS: Final[dict[str, Decimal]] = {
    "dedh": Decimal("1.5"),
    "derh": Decimal("1.5"),
    "deadh": Decimal("1.5"),
    "डेढ": Decimal("1.5"),
    "दीड": Decimal("1.5"),
    "દોઢ": Decimal("1.5"),
    "dhai": Decimal("2.5"),
    "dhaai": Decimal("2.5"),
    "adhai": Decimal("2.5"),
    "adhaai": Decimal("2.5"),
    "ढाई": Decimal("2.5"),
    "अडीच": Decimal("2.5"),
    "અઢી": Decimal("2.5"),
}
MODIFIERS: Final[dict[str, Decimal]] = {
    "sawa": Decimal("0.25"),
    "sava": Decimal("0.25"),
    "सवा": Decimal("0.25"),
    "સવા": Decimal("0.25"),
    "paune": Decimal("-0.25"),
    "pone": Decimal("-0.25"),
    "pauney": Decimal("-0.25"),
    "पौने": Decimal("-0.25"),
    "पावणे": Decimal("-0.25"),
    "પોણા": Decimal("-0.25"),
    "saadhe": Decimal("0.5"),
    "sadhe": Decimal("0.5"),
    "साढे": Decimal("0.5"),
    "साडे": Decimal("0.5"),
    "સાડા": Decimal("0.5"),
}
COUNTS: Final[dict[str, int]] = {
    # Roman
    "ek": 1,
    "do": 2,
    "teen": 3,
    "tin": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "panch": 5,
    "chhe": 6,
    "chhah": 6,
    "chah": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "bees": 20,
    "pachees": 25,
    "pachchis": 25,
    "tees": 30,
    "chalis": 40,
    "chaalis": 40,
    "chalees": 40,
    "pachas": 50,
    "pachaas": 50,
    "saath": 60,
    "sattar": 70,
    "assi": 80,
    "nabbe": 90,
    # Hindi
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पांच": 5,
    "छह": 6,
    "छः": 6,
    "सात": 7,
    "आठ": 8,
    "नौ": 9,
    "दस": 10,
    "बीस": 20,
    "पच्चीस": 25,
    "तीस": 30,
    "चालीस": 40,
    "पचास": 50,
    "साठ": 60,
    "सत्तर": 70,
    "अस्सी": 80,
    "नब्बे": 90,
    # Marathi (एक, तीन, चार, सात, आठ, तीस, साठ, सत्तर are shared with Hindi)
    "दोन": 2,
    "पाच": 5,
    "सहा": 6,
    "नऊ": 9,
    "दहा": 10,
    "वीस": 20,
    "पंचवीस": 25,
    "चाळीस": 40,
    "पन्नास": 50,
    "ऐंशी": 80,
    "नव्वद": 90,
    # Gujarati
    "એક": 1,
    "બે": 2,
    "બ": 2,  # only inside the compound બસો (200)
    "ત્રણ": 3,
    "ચાર": 4,
    "પાંચ": 5,
    "છ": 6,
    "સાત": 7,
    "આઠ": 8,
    "નવ": 9,
    "દસ": 10,
    "વીસ": 20,
    "પચીસ": 25,
    "ત્રીસ": 30,
    "ચાલીસ": 40,
    "પચાસ": 50,
    "સાઠ": 60,
    "સિત્તેર": 70,
    "એંસી": 80,
    "નેવું": 90,
}
_MONEY_WORDS: Final = frozenset({"rs", "rs.", "inr", "rupaye", "rupees", "rupee", "रु", "રૂ"})
_MONEY_PREFIXES: Final = ("rupay", "rupai", "rupee", "rupiy", "rupya", "रुपय", "रुपए", "રૂપિય")


def is_money_marker(token: Token) -> bool:
    if token.kind == "rupee":
        return True
    return token.kind == "word" and (
        token.key in _MONEY_WORDS or token.key.startswith(_MONEY_PREFIXES)
    )


def _compound(key: str) -> tuple[Decimal, int] | None:
    """``दीडशे`` -> (1.5, 100); ``बसो`` -> (2, 100). None if ``key`` is not a compound."""
    for suffix in _COMPOUND_SUFFIXES:
        if key.endswith(suffix) and len(key) > len(suffix):
            prefix = key[: -len(suffix)]
            if prefix in FRACTIONS:
                return FRACTIONS[prefix], MULTIPLIERS[suffix]
            if prefix in COUNTS:
                return Decimal(COUNTS[prefix]), MULTIPLIERS[suffix]
    return None


def _numberish(token: Token) -> bool:
    if token.kind == "num":
        return True
    if token.kind != "word":
        return False
    key = token.key
    return (
        key in MULTIPLIERS
        or key in FRACTIONS
        or key in MODIFIERS
        or key in COUNTS
        or _compound(key) is not None
    )


# ----------------------------------------------------------------------------- runs


@dataclass(frozen=True, slots=True)
class AmountRun:
    """One spoken amount: tokens ``start``..``end`` (exclusive) of the token list."""

    paise: int
    start: int
    end: int
    money_marked: bool  # a ₹/rs/rupaye marker right before or after


def _evaluate(tokens: list[Token]) -> tuple[Decimal, bool] | None:
    """``(rupees, words_only)`` for one run of number-ish tokens, or None if it is not a
    number. ``words_only`` means no digit and no multiplier ("do", "dhai"): such a run is an
    amount only next to a money marker."""
    total = Decimal(0)
    pending: Decimal | None = None
    base_fraction: Decimal | None = None
    modifier: Decimal | None = None
    last_multiplier: int | None = None
    has_digit_or_multiplier = False
    for token in tokens:
        if token.kind == "num":
            if pending is not None or base_fraction is not None:
                return None
            pending = token.value
            has_digit_or_multiplier = True
            if token.k_suffix:
                assert pending is not None  # noqa: S101 - set just above
                total += pending * 1000
                pending = None
                last_multiplier = 1000
            continue
        key = token.key
        compound = _compound(key)
        if compound is not None:
            if pending is not None or base_fraction is not None or modifier is not None:
                return None
            value, mult = compound
            if last_multiplier is not None and mult >= last_multiplier:
                return None
            total += value * mult
            last_multiplier = mult
            has_digit_or_multiplier = True
            continue
        if key in FRACTIONS:
            if pending is not None or base_fraction is not None or modifier is not None:
                return None
            base_fraction = FRACTIONS[key]
            continue
        if key in MODIFIERS:
            if pending is not None or base_fraction is not None or modifier is not None:
                return None
            modifier = MODIFIERS[key]
            continue
        if key in COUNTS:
            if pending is not None or base_fraction is not None:
                return None
            pending = Decimal(COUNTS[key])
            continue
        if key in MULTIPLIERS:
            mult = MULTIPLIERS[key]
            if key == "k" and (pending is None or token is tokens[0]):
                return None  # "k" scales a number ("2 k"); alone it is Hinglish for "ke"
            if last_multiplier is not None and mult >= last_multiplier:
                return None
            base = base_fraction if base_fraction is not None else pending
            if base is None:
                base = Decimal(1)
            if modifier is not None:
                base += modifier
            if base <= 0:
                return None
            total += base * mult
            pending = base_fraction = modifier = None
            last_multiplier = mult
            has_digit_or_multiplier = True
            continue
        return None
    if modifier is not None:
        return None  # "sawa" with nothing to scale
    if base_fraction is not None:
        if pending is not None:
            return None
        total += base_fraction
    if pending is not None:
        total += pending
    if total <= 0:
        return None
    return total, not has_digit_or_multiplier


def _to_paise(rupees: Decimal) -> int | None:
    try:
        paise = rupees * 100
    except InvalidOperation:  # pragma: no cover - Decimal of parsed digits
        return None
    if paise != paise.to_integral_value() or paise <= 0:
        return None
    return int(paise)


def _split_runs(tokens: list[Token]) -> list[tuple[int, int]]:
    """Maximal stretches of number-ish tokens, split where two plain numbers touch."""
    spans: list[tuple[int, int]] = []
    i = 0
    while i < len(tokens):
        if not _numberish(tokens[i]):
            i += 1
            continue
        j = i + 1
        while j < len(tokens) and _numberish(tokens[j]):
            j += 1
        spans.extend(_greedy_parts(tokens, i, j))
        i = j
    return spans


def _greedy_parts(tokens: list[Token], start: int, end: int) -> list[tuple[int, int]]:
    """Split ``tokens[start:end]`` into the longest prefixes that evaluate (left to right)."""
    parts: list[tuple[int, int]] = []
    i = start
    while i < end:
        best = None
        for j in range(end, i, -1):
            if _evaluate(tokens[i:j]) is not None:
                best = j
                break
        if best is None:
            i += 1
            continue
        parts.append((i, best))
        i = best
    return parts


def find_amount_runs(tokens: list[Token]) -> list[AmountRun]:
    """Every spoken amount in ``tokens``, in order. A run of count words alone ("do") is an
    amount only next to a money marker ("do sau" or "pachas rupaye" are; "do" is not)."""
    runs: list[AmountRun] = []
    for start, end in _split_runs(tokens):
        evaluated = _evaluate(tokens[start:end])
        if evaluated is None:
            continue
        value, words_only = evaluated
        before = tokens[start - 1] if start > 0 else None
        after = tokens[end] if end < len(tokens) else None
        marked = bool(before and is_money_marker(before)) or bool(after and is_money_marker(after))
        if words_only and not marked:
            continue
        paise = _to_paise(value)
        if paise is None:
            continue
        runs.append(AmountRun(paise=paise, start=start, end=end, money_marked=marked))
    return runs


def find_amounts(text: str) -> list[int]:
    """Every amount in ``text``, in paise, in order."""
    return [run.paise for run in find_amount_runs(tokenize(text))]


def parse_amount(text: str) -> int | None:
    """The one amount in ``text`` in paise; None if there is none or more than one distinct."""
    amounts = set(find_amounts(text))
    if len(amounts) != 1:
        return None
    return amounts.pop()


def rupees_to_paise(value: str) -> int | None:
    """A decimal rupee string ("450", "450.5") in paise; None if not a positive amount."""
    try:
        rupees = Decimal(ascii_digits(value.strip()).replace(",", ""))
    except InvalidOperation:
        return None
    if not rupees.is_finite():
        return None
    return _to_paise(rupees)


def format_inr(paise: int) -> str:
    """Indian digit grouping: 12345600 -> "₹1,23,456"; 45050 -> "₹450.50"; -500 -> "-₹5"."""
    sign = "-" if paise < 0 else ""
    rupees, rest = divmod(abs(paise), 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        pairs: list[str] = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        digits = ",".join([*pairs, tail])
    fraction = f".{rest:02d}" if rest else ""
    return f"{sign}₹{digits}{fraction}"
