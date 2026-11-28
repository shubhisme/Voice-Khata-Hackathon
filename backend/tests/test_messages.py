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
