"""Does the shop's next message answer the pending question? Pure code, both modes.

``parse_answer(pending, text)`` returns the resume value for ``Command(resume=...)``, or
None when the message is something else (then the pending question is abandoned and the
message is handled as a new turn). Only short messages count as answers; anything that
names a customer, or is longer than a few words, is a new turn.

Accepted answers, by question:

* amount / correct_amount: one amount ("450", "dedh sau", "₹450");
* amount_mismatch: one amount, or "haan" for the amount the parser read;
* direction: "udhaar" or "jama" / "wapas" / "payment" (and their scripts);
* customer: the option number ("1", "pehle wale", "doosre"), the area ("Station Road
  wale"), or a word that only one option has: a name word ("Rakesh"), an area word
  ("Station wale") or its last item ("doodh wale"). With one option ("did you mean ...?"),
  "haan" picks it and "nahi" means nobody listed (the graph then offers a new customer);
* new_customer / duplicate_customer: "haan" creates, "nahi" drops the turn;
* customer_number: a phone number, or "bina number" / "baad mein" to create without one;
* date: a date phrase code can resolve ("kal", "agle somvar", "उद्या"), or "pata nahi" /
  "skip" / "माहीत नाही" / "ખબર નથી" to save the entry with no date;
* any question: "nahi" / "cancel" / "rehne do" alone cancels the pending turn.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final

from app.mock import rules
from app.nodes.clarify import Answer, Option, Pending
from app.services.dates import resolve_promise, today_ist
from app.services.numbers import ascii_digits, find_amount_runs, match_key, tokenize
from app.services.resolve import word_keys

MAX_ANSWER_WORDS: Final = 5

FILLER: Final = rules.ANSWER_FILLER
CANCEL: Final = rules._keys(
    "nahi", "nahin", "nai", "na", "cancel", "rehne", "rahne", "do", "chhodo", "chodo", "mat",
    "nako", "नहीं", "नही", "रहने", "दो", "छोड़ो", "छोडो", "नाही", "नको", "राहू", "दे", "ના",
    "રહેવા", "દો", "નહીં",
)  # fmt: skip
CANCEL_CORE: Final = rules._keys(
    "nahi", "nahin", "nai", "na", "cancel", "rehne", "rahne", "chhodo", "chodo", "nako",
    "नहीं", "नही", "रहने", "छोड़ो", "नाही", "नको", "ના", "રહેવા", "નહીં",
)  # fmt: skip
ORDINALS: Final[dict[str, int]] = {
    **{
        k: 0
        for k in rules._keys(
            "pehla",
            "pehle",
            "pehli",
            "pahla",
            "pahle",
            "first",
            "पहला",
            "पहले",
            "पहली",
            "पहिला",
            "पहिले",
            "पहिल्या",
            "પહેલા",
            "પહેલો",
            "પહેલું",
            "પહેલી",
        )
    },
    **{
        k: 1
        for k in rules._keys(
            "doosra",
            "doosre",
            "doosri",
            "dusra",
            "dusre",
            "dusri",
            "second",
            "दूसरा",
            "दूसरे",
            "दूसरी",
            "दुसरा",
            "दुसरे",
            "दुसऱ्या",
            "બીજા",
            "બીજો",
            "બીજું",
            "બીજી",
        )
    },
    **{
        k: 2
        for k in rules._keys(
            "teesra",
            "teesre",
            "tisra",
            "tisre",
            "third",
            "तीसरा",
            "तीसरे",
            "तिसरा",
            "तिसरे",
            "ત્રીજા",
            "ત્રીજો",
        )
    },
}
PAYMENT_ANSWER: Final = rules.STRONG_PAYMENT | rules._keys("mile", "mila", "मिले", "मिळाले", "મળ્યા")
NO: Final = rules.NEGATION | rules._keys("no", "नको", "nako")
# "bina number", "baad mein", "नंबरशिवाय", "નંબર વગર": create the customer without a number.
SKIP_CORE: Final = rules._keys(
    "bina", "baad", "later", "skip", "बिना", "बाद", "नंतर", "शिवाय", "नंबरशिवाय", "વગર", "પછી",
)  # fmt: skip
NUMBER_FILLER: Final = rules.NUMBER_WORDS | rules._keys("mein", "me", "में", "hai", "है", "आहे", "છે")


def _words(text: str) -> list[str]:
    return [t.key for t in tokenize(text) if t.kind == "word"]


def is_cancel(text: str) -> bool:
    words = _words(text)
    return (
        0 < len(words) <= MAX_ANSWER_WORDS
        and all(w in CANCEL for w in words)
        and any(w in CANCEL_CORE for w in words)
        and not find_amount_runs(tokenize(text))
    )


def _option_words(option: Option) -> set[str]:
    """Words that can pick this option: name, area and last item, as match keys and as
    phonetic keys (so "राकेश" picks "Rakesh Sharma"). Digits are left out ("3" alone is an
    option number, not "Gali No. 3")."""
    texts = [option["name"], option["area"] or "", option.get("last_item") or ""]
    out: set[str] = set()
    for text in texts:
        out |= {t.key for t in tokenize(text) if t.kind == "word"}
        out |= set(word_keys(text))
    return out


def _choose(options: list[Option], text: str) -> str | None:
    tokens = tokenize(text)
    words = [t.key for t in tokens if t.kind == "word"]
    numbers = [t for t in tokens if t.kind == "num"]
    picks: set[int] = set()
    if len(numbers) == 1 and not words:  # "1", "2": the option number
        value = numbers[0].value
        if value is not None and value == value.to_integral_value():
            picks.add(int(value) - 1)
    picks |= {ORDINALS[w] for w in words if w in ORDINALS}
    content = {w for w in words if w not in FILLER and w not in ORDINALS}
    if content:
        with_numbers = content | {t.key for t in numbers}  # "Gali No. 3"
        for n, option in enumerate(options):
            area = {match_key(p) for p in (option["area"] or "").split()}
            if area and area <= with_numbers:
                picks.add(n)
        if not picks:
            spoken = content | set(word_keys(" ".join(content)))
            word_sets = [_option_words(o) for o in options]
            for n, own in enumerate(word_sets):
                unique = own - set().union(*(s for m, s in enumerate(word_sets) if m != n))
                if spoken & unique:
                    picks.add(n)
    valid = {p for p in picks if 0 <= p < len(options)}
    if len(valid) != 1:
        return None
    return options[valid.pop()]["customer_id"]


ENTRY_CUES: Final = rules.UDHAAR_WORDS | rules.STRONG_PAYMENT | rules.GIVE_VERBS | rules.TAKE_VERBS


def _is_new_entry(options: list[Option], text: str) -> bool:
    """A "which one?" answer never carries an amount or an udhaar/payment word. Only a lone
    option number ("2") or a number that is part of an option's area ("Gali No. 3") may
    appear, so a new entry naming one of the options is not mistaken for picking it."""
    tokens = tokenize(text)
    if any(t.kind == "word" and t.key in ENTRY_CUES for t in tokens):
        return True
    if all(t.kind != "word" for t in tokens):
        return False  # "1", "2": the option number
    area_numbers = {t.key for o in options for t in tokenize(o["area"] or "") if t.kind == "num"}
    return any(t.kind == "num" and t.key not in area_numbers for t in tokens) or any(
        t.kind == "rupee" for t in tokens
    )


def _all_in(words: list[str], vocabulary: frozenset[str]) -> bool:
    return bool(words) and all(w in vocabulary for w in words)


def spoken_number(text: str) -> str | None:
    """The phone-number digits in an answer ("98765 43210", "+91 98765-43210"), or None."""
    found = rules.NUMBER_RUN.search(text)
    if found:
        return ascii_digits(found.group(0))
    # A short or broken number is still the answer: the node validates it and asks again.
    digits = "".join(t.key for t in tokenize(text) if t.kind == "num")
    return digits or None


def _number_answer(text: str, words: list[str]) -> Answer | None:
    if is_cancel(text) or _all_in(words, NO):
        return Answer(type="cancel")
    digits = spoken_number(text)
    if digits is not None and all(w in NUMBER_FILLER for w in words):
        return Answer(type="number", number=digits)
    skips = any(w in SKIP_CORE for w in words)
    if digits is None and skips and all(w in SKIP_CORE | NUMBER_FILLER for w in words):
        return Answer(type="skip")
    return None


SKIP_DATE: Final = frozenset(
    tuple(match_key(w) for w in phrase.split())
    for phrase in (
        "pata nahi", "pata nahin", "pta nahi", "skip", "पता नहीं", "माहीत नाही", "माहित नाही",
        "ખબર નથી", "khabar nahi", "maloom nahi", "maahit nahi", "pata nahi hai",
    )
)  # fmt: skip


def _date_answer(pending: Pending, text: str, words: list[str]) -> Answer | None:
    """ "pata nahi" skips; a phrase code can read ("kal", "agle somvar") answers. A message
    with an amount or an udhaar/payment word is a new entry, never a date."""
    if tuple(words) in SKIP_DATE:
        return Answer(type="skip")
    if is_cancel(text):
        return Answer(type="cancel")
    tokens = tokenize(text)
    if find_amount_runs(tokens) or {*words} & (rules.UDHAAR_WORDS | rules.STRONG_PAYMENT):
        return None
    if rules.find_anchors(text, tokens, []):
        return None  # names a customer: a new entry
    asked = datetime.fromisoformat(pending["asked_at"])
    if resolve_promise(text, today=today_ist(asked)).kind == "resolved":
        return Answer(type="date", phrase=text)
    return None


def parse_answer(pending: Pending, text: str) -> Answer | None:
    words = _words(text)
    kind = pending["kind"]
    if len(words) > MAX_ANSWER_WORDS:
        return None
    if kind == "date":
        return _date_answer(pending, text, words)
    if kind in ("new_customer", "duplicate_customer"):
        if _all_in(words, rules.YES) and not find_amount_runs(tokenize(text)):
            return Answer(type="yes")
        if is_cancel(text) or _all_in(words, NO):
            return Answer(type="cancel")
        return None
    if kind == "customer_number":
        return _number_answer(text, words)
    if kind == "customer" and _is_new_entry(pending["options"], text):
        return None  # "Verma ji ke 100 udhaar" is a new message, never a pick
    if kind == "customer" and len(pending["options"]) == 1:
        if _all_in(words, rules.YES) and not find_amount_runs(tokenize(text)):
            return Answer(type="choice", customer_id=pending["options"][0]["customer_id"])
        if _all_in(words, NO):
            return Answer(type="no")
    if kind != "customer" and rules.find_anchors(text, tokenize(text), []):
        return None  # names a customer: a new entry, not an answer
    if kind in ("amount", "correct_amount", "amount_mismatch"):
        amount = rules.bare_amount(text)
        if amount is not None:
            return Answer(type="amount", amount_paise=amount)
        if (
            kind == "amount_mismatch"
            and pending["suggested_paise"] is not None
            and words
            and all(w in rules.YES for w in words)
        ):
            return Answer(type="yes")
    if is_cancel(text):
        return Answer(type="cancel")
    if kind == "direction" and not find_amount_runs(tokenize(text)):
        keys = set(words)
        pays, owes = bool(keys & PAYMENT_ANSWER), bool(keys & rules.UDHAAR_WORDS)
        if pays != owes:
            return Answer(type="direction", direction="payment" if pays else "udhaar")
    if kind == "customer":
        chosen = _choose(pending["options"], text)
        if chosen is not None:
            return Answer(type="choice", customer_id=chosen)
    return None
