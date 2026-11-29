"""Classify a customer's WhatsApp reply into exactly four labels (SPEC.md section 6.8):
``confirm``, ``dispute``, ``balance_query`` or ``other``.

Rules first, in this order: dispute, balance query, confirm. A dispute wins over a confirm
("ok nahi, galat hai"). A confirm needs the **whole** reply to be confirm words (plus a few
fillers such as "ji", "hai"), so "OK but mark 500 paid" is not a confirm.

Only when no rule matches, and only in real mode, the LLM picks one of the four labels
(``customer_reply_v1`` prompt, the text in a delimited data block). Anything it cannot place,
and any LLM failure, is ``other``. A label can never write to the ledger: the most it does is
set a verified or disputed flag (``app.services.inbound``).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from app import prompts
from app.services.llm import StructuredLlm, call_structured

logger = logging.getLogger("voicekhata.reply_classifier")

Label = Literal["confirm", "dispute", "balance_query", "other"]
LABELS: Final[tuple[Label, ...]] = ("confirm", "dispute", "balance_query", "other")

# Letters, combining marks (matras) and digits stay; everything else, including the danda
# (U+0964, U+0965), separates words.
_WORD = re.compile("[\\w\u0900-\u0963\u0966-\u097f\u0a80-\u0aff]+")

CONFIRM_WORDS: Final = frozenset(
    {
        # Hinglish / English
        "ok", "okay", "okk", "okey", "k", "haan", "han", "haa", "ha", "haanji", "hanji",
        "yes", "sahi", "theek", "thik", "barobar", "barabar", "done", "confirm",
        "confirmed", "correct",
        # Hindi
        "ठीक", "हाँ", "हां", "हा", "सही", "ओके",
        # Marathi
        "बरोबर", "होय", "हो",
        # Gujarati
        "બરાબર", "હા", "ઓકે", "સાચું", "ઠીક",
        # Emoji confirmations (kept as their own token below)
        "👍", "✅",
    }
)  # fmt: skip
FILLER_WORDS: Final = frozenset(
    {"ji", "jee", "hai", "he", "h", "sir", "bhai", "है", "जी", "आहे", "छे", "છે", "જી"}
)
# Substrings that mean "this entry is wrong". Matched on the normalised text.
DISPUTE_PHRASES: Final = (
    "galat",
    "ghalat",
    "nahi liya",
    "nahin liya",
    "nai liya",
    "wrong",
    "गलत",
    "ग़लत",
    "नहीं लिया",
    "नही लिया",
    "चूक",
    "चुकीच",
    "ખોટું",
    "ખોટુ",
    "નથી લીધું",
)
QUESTION_WORDS: Final = frozenset(
    {"kitna", "kitne", "kitni", "kitna?", "कितना", "कितने", "किती", "કેટલું", "કેટલા", "how"}
)
BALANCE_WORDS: Final = frozenset(
    {"baaki", "baki", "bakaya", "balance", "udhaar", "udhar", "बाकी", "उधार", "બાકી", "ઉધાર"}
)
LEDGER_WORDS: Final = frozenset({"hisaab", "hisab", "हिसाब", "हिशेब", "હિસાબ"})
_EMOJI = ("👍", "✅")


def normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold().replace("\u093c", "")  # nukta


def words(text: str) -> list[str]:
    norm = normalise(text)
    found = _WORD.findall(norm)
    found.extend(e for e in _EMOJI if e in norm)
    return found


def classify_by_rules(text: str) -> Label | None:
    """The rule label, or None when no rule matches."""
    norm = normalise(text)
    tokens = words(text)
    if not tokens:
        return None
    joined = " ".join(_WORD.findall(norm))
    if any(normalise(phrase) in joined for phrase in DISPUTE_PHRASES):
        return "dispute"
    token_set = set(tokens)
    if token_set & LEDGER_WORDS or (token_set & QUESTION_WORDS and token_set & BALANCE_WORDS):
        return "balance_query"
    if token_set & CONFIRM_WORDS and token_set <= CONFIRM_WORDS | FILLER_WORDS:
        return "confirm"
    return None


class ReplyLabel(BaseModel):
    """What ``customer_reply_v1`` asks for: exactly one of the four labels, nothing else."""

    model_config = ConfigDict(extra="ignore")

    label: Label


def classify(text: str, llm: StructuredLlm | None) -> Label:
    """Rules, then (real mode only) the LLM restricted to the four labels, then ``other``."""
    by_rules = classify_by_rules(text)
    if by_rules is not None:
        return by_rules
    if llm is None:
        return "other"
    answer = call_structured(
        llm,
        ReplyLabel,
        prompts.load("customer_reply_v1"),
        prompts.customer_message(text),
        purpose="customer_reply",
    )
    if answer is None:
        return "other"
    logger.info("customer reply labelled by the LLM: %s", answer.label)
    return answer.label
