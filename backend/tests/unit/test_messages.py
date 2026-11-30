"""The message catalogue: complete in all four languages, in the right script, format-safe."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app import messages
from app.models import Language

CODES = [
    messages.STUB_REPLY,
    messages.TEXT_EMPTY,
    messages.TEXT_TOO_LONG,
    messages.STT_UNAVAILABLE,
    messages.STT_FAILED,
    messages.TRANSCRIPT_EMPTY,
    messages.AUDIO_TOO_LARGE,
    messages.AUDIO_EMPTY,
    messages.AUDIO_UNSUPPORTED_TYPE,
    messages.REQUEST_HEADER_MISSING,
    messages.MIC_DISABLED,
    messages.MIC_PERMISSION_DENIED,
    messages.MIC_UNSUPPORTED,
    messages.NETWORK_ERROR,
    # Turn replies (feature 03)
    messages.SAVED_UDHAAR,
    messages.SAVED_PAYMENT,
    messages.BALANCE_DUE,
    messages.BALANCE_ADVANCE,
    messages.BALANCE_CLEAR,
    messages.PROMISE_NOTED,
    messages.PROMISE_NO_DATE,
    messages.ASK_DATE,
    messages.ASK_AMOUNT,
    messages.ASK_AMOUNT_CONFIRM,
    messages.ASK_DIRECTION,
    messages.ASK_CUSTOMER,
    messages.ASK_CORRECT_AMOUNT,
    messages.CUSTOMER_NOT_FOUND,
    messages.NO_CUSTOMER,
    messages.NOT_YET,
    messages.UNKNOWN_REPLY,
    messages.AI_UNAVAILABLE,
    messages.UNDONE,
    messages.CORRECTED,
    messages.NOTHING_TO_UNDO,
    messages.CORRECT_SAME,
    messages.INVALID_AMOUNT,
    messages.CANCELLED,
    messages.NO_PENDING,
    messages.SAVE_FAILED,
    messages.QUESTION_DROPPED,
    messages.QUESTION_EXPIRED,
    messages.KIND_UDHAAR,
    messages.KIND_PAYMENT,
    messages.INTENT_QUERY_BALANCE,
    messages.INTENT_QUERY_LIST,
    messages.INTENT_DAILY_SUMMARY,
    messages.INTENT_SEND_REMINDER,
    messages.INTENT_SET_LIMIT,
    messages.INTENT_ADD_CUSTOMER,
    # Customer resolution and new customers (feature 04)
    messages.ASK_CUSTOMER_CONFIRM,
    messages.ASK_NEW_CUSTOMER,
    messages.ASK_CUSTOMER_NUMBER,
    messages.ASK_DUPLICATE_CUSTOMER,
    messages.CUSTOMER_CREATED,
    messages.CUSTOMER_NUMBER_LATER,
    messages.CUSTOMER_NUMBER_SAVED,
    messages.ADD_CUSTOMER_NO_NAME,
    messages.NUMBER_TAKEN,
    messages.OPTION_LAST_ITEM,
    messages.OPTION_BALANCE_DUE,
    messages.OPTION_BALANCE_ADVANCE,
    messages.OPTION_BALANCE_CLEAR,
    # Queries and the daily summary (feature 07)
    messages.QUERY_BALANCE_DUE,
    messages.QUERY_BALANCE_ADVANCE,
    messages.QUERY_BALANCE_CLEAR,
    messages.QUERY_NEXT_PROMISE,
    messages.QUERY_OVERDUE,
    messages.QUERY_CUSTOMER_NOT_FOUND,
    messages.QUERY_NO_CUSTOMER,
    messages.LIST_TOP_OWED,
    messages.LIST_OVERDUE,
    messages.LIST_RECENT_PAID,
    messages.ROW_DAYS_LATE,
    messages.EMPTY_TOP_OWED,
    messages.EMPTY_OVERDUE,
    messages.EMPTY_RECENT_PAID,
    messages.SUMMARY_TODAY,
    messages.SUMMARY_QUIET,
    messages.SUMMARY_NET_UP,
    messages.SUMMARY_NET_DOWN,
    messages.SUMMARY_NET_ZERO,
    messages.SUMMARY_TOTALS,
    messages.SUMMARY_CREDIT,
    # WhatsApp messages to customers (feature 08)
    messages.WA_CONFIRM_UDHAAR,
    messages.WA_CONFIRM_PAYMENT,
    messages.WA_BALANCE_DUE,
    messages.WA_BALANCE_ADVANCE,
    messages.WA_BALANCE_CLEAR,
    messages.WA_REPLY_HINT,
    messages.WA_CORRECTION_UNDONE,
    messages.WA_CORRECTION_REPLACED,
    messages.WA_BALANCE_REPLY,
    messages.WA_DISPUTE_ACK,
    messages.WA_DEFAULT_REPLY,
]
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
GUJARATI = re.compile(r"[઀-૿]")


def test_the_catalogue_has_exactly_the_documented_codes() -> None:
    assert set(messages.CATALOGUE) == set(CODES)


@pytest.mark.parametrize("code", CODES)
def test_every_code_exists_in_all_four_languages(code: str) -> None:
    assert set(messages.CATALOGUE[code]) == set(Language)
    for text in messages.CATALOGUE[code].values():
        assert text.strip()


@pytest.mark.parametrize("code", CODES)
def test_scripts_follow_the_language(code: str) -> None:
    entry = messages.CATALOGUE[code]
    assert DEVANAGARI.search(entry[Language.HINDI])
    assert DEVANAGARI.search(entry[Language.MARATHI])
    assert GUJARATI.search(entry[Language.GUJARATI])
    assert not DEVANAGARI.search(entry[Language.HINGLISH])
    assert not GUJARATI.search(entry[Language.HINGLISH])


def test_turn_templates_use_only_their_documented_fields() -> None:
    fields = {
        "name": "N",
        "amount": "A",
        "balance": "B",
        "phrase": "P",
        "options": "O",
        "date": "D",
    }
    fields |= {"names": "N", "action": "X", "step": "07", "kind": "K", "old": "O", "new": "W"}
    fields |= {"option": "O", "existing": "E", "item": "I", "number": "+91******3210"}
    fields |= {"rows": "R", "given": "G", "returned": "T", "net": "C", "outstanding": "U"}
    fields |= {"credit": "K", "days": "3", "shop": "S"}
    for code in CODES:
        for language in Language:
            assert messages.message(code, language, text="t", **fields)


def test_user_text_with_braces_cannot_break_formatting() -> None:
    nasty = "{0} {text} {__class__} {"
    for language in Language:
        assert nasty in messages.message(messages.STUB_REPLY, language, text=nasty)


def test_unreviewed_status_is_stated_in_the_module() -> None:
    assert "UNREVIEWED" in (messages.__doc__ or "")


WEB_MIRROR = Path(__file__).resolve().parents[2] / "web" / "lib" / "messages.json"
# The messages the web app shows by itself, in the browser. Everything else arrives from the API.
WEB_CODES = [
    messages.TEXT_EMPTY,
    messages.MIC_DISABLED,
    messages.MIC_PERMISSION_DENIED,
    messages.MIC_UNSUPPORTED,
    messages.NETWORK_ERROR,
]


def test_the_web_mirror_matches_the_catalogue_exactly() -> None:
    mirror = json.loads(WEB_MIRROR.read_text(encoding="utf-8"))
    assert set(mirror) == set(WEB_CODES)
    for code in WEB_CODES:
        assert mirror[code] == {lang.value: messages.message(code, lang) for lang in Language}


def test_every_code_has_the_same_placeholders_in_all_four_languages() -> None:
    """A translation that drops or renames a ``{field}`` would raise KeyError (or print a
    hole) at send time, so every language must use exactly the fields the Hinglish one does."""
    field = re.compile(r"\{(\w*)\}")
    for code, by_language in messages.CATALOGUE.items():
        assert set(by_language) == set(Language), code
        expected = set(field.findall(by_language[Language.HINGLISH]))
        for language in Language:
            assert set(field.findall(by_language[language])) == expected, (code, language)
