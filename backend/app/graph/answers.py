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
  wale"), or a name word that only one option has ("Rakesh");
* any question: "nahi" / "cancel" / "rehne do" alone cancels the pending turn.
"""

from __future__ import annotations

from typing import Final

from app.mock import rules
from app.nodes.clarify import Answer, Option, Pending
from app.services.numbers import find_amount_runs, match_key, tokenize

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
    content |= {t.key for t in numbers}  # "Gali No. 3"
    if content:
        for n, option in enumerate(options):
            area = {match_key(p) for p in (option["area"] or "").split()}
            if area and area <= content:
                picks.add(n)
        if not picks:
            name_sets = [{match_key(p) for p in o["name"].split()} for o in options]
            for n, names in enumerate(name_sets):
                unique = names - set().union(*(s for m, s in enumerate(name_sets) if m != n))
                if content & unique:
                    picks.add(n)
    valid = {p for p in picks if 0 <= p < len(options)}
    if len(valid) != 1:
        return None
    return options[valid.pop()]["customer_id"]


def parse_answer(pending: Pending, text: str) -> Answer | None:
    words = _words(text)
    kind = pending["kind"]
    if len(words) > MAX_ANSWER_WORDS:
        return None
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
