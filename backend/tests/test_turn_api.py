"""POST /api/turn and POST /api/turn/audio: pass-through, validation, CSRF, STT modes."""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from helpers import signup
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from utterances import UTTERANCES

from app import messages
from app.api import turn as turn_api
from app.api.turn import MAX_AUDIO_BYTES, MAX_TEXT_CHARS, get_stt_transport
from app.config import Settings, get_settings
from app.graph.turn import TurnReply, run_turn
from app.main import app
from app.models import Entry, Language, Shop
from app.tenancy import unscoped_session

HEADERS = {"X-VK-Request": "1"}
WEBM = {**HEADERS, "Content-Type": "audio/webm;codecs=opus"}
GROQ_KEY = "gsk_test_SECRET_do_not_log_0123456789"


class Spy:
    """Replaces ``run_turn`` in the API module and records what it was handed."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, db: Session, shop: Shop, text: str, *, source: str) -> TurnReply:
        self.calls.append((text, source))
        return original_run_turn(db, shop, text, source=source)  # type: ignore[arg-type]


original_run_turn = run_turn


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> Spy:
    s = Spy()
    monkeypatch.setattr(turn_api, "run_turn", s)
    return s


def set_settings(**env: str) -> Settings:
    settings = Settings(**{k.lower(): v for k, v in env.items()})  # type: ignore[arg-type]
    app.dependency_overrides[get_settings] = lambda: settings
    return settings


def groq_env() -> Settings:
    return set_settings(GROQ_API_KEY=GROQ_KEY, GROQ_STT_MODEL="whisper-test-model")


def transport_returning(
    handler: Callable[[httpx.Request], httpx.Response],
) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    app.dependency_overrides[get_stt_transport] = lambda: httpx.MockTransport(wrapped)
    return seen


def never_called(_request: httpx.Request) -> httpx.Response:
    raise AssertionError("no network call was expected")


def entry_count(factory: sessionmaker[Session]) -> int:
    with unscoped_session(factory) as db:
        return db.scalar(select(func.count()).select_from(Entry)) or 0


def login(client: TestClient, language: str = "hinglish") -> dict[str, Any]:
    return signup(client, preferred_language=language)


# ------------------------------------------------------------------------------- text


@pytest.mark.parametrize(("intent", "language", "text"), UTTERANCES)
def test_every_spec_utterance_reaches_run_turn_byte_identical(
    client: TestClient, spy: Spy, intent: str, language: str, text: str
) -> None:
    login(client)
    response = client.post("/api/turn", json={"text": text})
    assert response.status_code == 200, response.text
    assert spy.calls == [(text, "text")]
    assert spy.calls[0][0].encode() == text.encode()
    body = response.json()
    assert body["input_text"] == text
    assert body["source"] == "text"


def test_the_fixture_covers_all_four_columns_of_section_5_2() -> None:
    assert len(UTTERANCES) == 36
    assert {lang for _, lang, _ in UTTERANCES} == {"hinglish", "hindi", "marathi", "gujarati"}


def test_nothing_is_normalised_trimmed_or_recased(client: TestClient, spy: Spy) -> None:
    login(client)
    nfd = unicodedata.normalize("NFD", "ऩ क़ é Café")
    assert nfd != unicodedata.normalize("NFC", nfd)  # the case really is decomposed
    samples = [
        nfd,
        "  leading and trailing  ",
        "Line one\nLine two\t\ttabbed",
        "MiXeD CaSe ₹450 😀 ‍ zero-width joiner",
        'quotes " and {braces} and {0}',
    ]
    for text in samples:
        response = client.post("/api/turn", json={"text": text})
        assert response.status_code == 200
        assert response.json()["input_text"] == text
    assert [call[0] for call in spy.calls] == samples


@pytest.mark.parametrize("language", [lang.value for lang in Language])
def test_stub_reply_is_in_the_shops_language_and_labelled_stub(
    client: TestClient, language: str
) -> None:
    login(client, language)
    response = client.post("/api/turn", json={"text": "Sharma ji ke 450 udhaar"})
    body = response.json()
    assert body["status"] == "stub"
    assert body["reply_language"] == language
    assert body["cards"] == []
    assert body["reply_text"] == messages.message(
        messages.STUB_REPLY, Language(language), text="Sharma ji ke 450 udhaar"
    )
    assert "Sharma ji ke 450 udhaar" in body["reply_text"]
    assert body["turn_id"]


def test_hinglish_stub_matches_the_documented_example(client: TestClient) -> None:
    login(client, "hinglish")
    body = client.post("/api/turn", json={"text": "hello"}).json()
    assert body["reply_text"] == ('Mil gaya: "hello". Isko samajhne wala hissa abhi ban raha hai.')


def test_stub_writes_nothing(client: TestClient, db_factory: sessionmaker[Session]) -> None:
    login(client)
    before = entry_count(db_factory)
    for text in ("Sharma ji ke 450 udhaar", "Aaj ka hisaab batao", "शर्मा जी के 450 उधार"):
        assert client.post("/api/turn", json={"text": text}).status_code == 200
    assert entry_count(db_factory) == before


@pytest.mark.parametrize("text", ["", " ", "   \n\t  ", "\u00a0\u2003"])
@pytest.mark.parametrize("language", [lang.value for lang in Language])
def test_empty_or_blank_text_is_422_text_empty_in_the_shops_language(
    client: TestClient, spy: Spy, text: str, language: str
) -> None:
    login(client, language)
    response = client.post("/api/turn", json={"text": text})
    assert response.status_code == 422
    assert response.json() == {
        "error_code": "text_empty",
        "message": messages.message(messages.TEXT_EMPTY, Language(language)),
    }
    assert spy.calls == []


def test_500_characters_pass_and_501_are_rejected(client: TestClient, spy: Spy) -> None:
    login(client, "gujarati")
    assert client.post("/api/turn", json={"text": "અ" * MAX_TEXT_CHARS}).status_code == 200
    response = client.post("/api/turn", json={"text": "અ" * (MAX_TEXT_CHARS + 1)})
    assert response.status_code == 422
    assert response.json() == {
        "error_code": "text_too_long",
        "message": messages.message(messages.TEXT_TOO_LONG, Language.GUJARATI),
    }
    assert len(spy.calls) == 1


def test_length_counts_characters_not_bytes(client: TestClient, spy: Spy) -> None:
    login(client)
    text = "शर्मा " * 80  # 480 characters, about 1,400 UTF-8 bytes
    assert len(text) <= MAX_TEXT_CHARS < len(text.encode())
    assert client.post("/api/turn", json={"text": text}).status_code == 200


def test_missing_or_non_string_text_is_a_plain_422(client: TestClient) -> None:
    login(client)
    assert client.post("/api/turn", json={}).status_code == 422
    assert client.post("/api/turn", json={"text": 450}).status_code == 422


def test_turn_routes_are_unauthenticated_401(client: TestClient) -> None:
    assert client.post("/api/turn", json={"text": "hi"}).status_code == 401
    assert client.post("/api/turn/audio", content=b"x", headers=WEBM).status_code == 401


def test_a_client_sent_shop_id_is_ignored(client: TestClient, spy: Spy) -> None:
    login(client, "marathi")
    response = client.post("/api/turn", json={"text": "hi", "shop_id": "not-mine"})
    assert response.status_code == 200
    assert response.json()["reply_language"] == "marathi"


# -------------------------------------------------------------------------------- csrf


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded"])
def test_json_routes_still_reject_non_json_with_415(client: TestClient, content_type: str) -> None:
    login(client)
    response = client.post(
        "/api/turn", content='{"text": "hi"}', headers={"Content-Type": content_type}
    )
    assert response.status_code == 415
    response = client.post("/api/shop", content="x", headers={"Content-Type": content_type})
    assert response.status_code == 415


def test_only_the_audio_route_is_exempt_from_the_json_rule() -> None:
    from app.api.csrf import NON_JSON_ALLOWED

    assert frozenset({"/api/turn/audio"}) == NON_JSON_ALLOWED


def test_audio_route_without_the_custom_header_is_403(client: TestClient) -> None:
    login(client, "hindi")
    groq_env()
    transport_returning(never_called)
    response = client.post(
        "/api/turn/audio", content=b"audio", headers={"Content-Type": "audio/webm"}
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "request_header_missing"
    # The wrong header value does not count either.
    response = client.post(
        "/api/turn/audio",
        content=b"audio",
        headers={"Content-Type": "audio/webm", "X-VK-Request": "0"},
    )
    assert response.status_code == 403


def test_a_form_style_post_to_audio_cannot_get_through(client: TestClient) -> None:
    """The shape of a cross-site HTML form: form content type, cookie, no custom header."""
    login(client)
    groq_env()
    transport_returning(never_called)
    form = client.post("/api/turn/audio", data={"x": "y"})
    assert form.status_code == 403
    # Even with the header, a non-audio type is refused.
    assert client.post("/api/turn/audio", data={"x": "y"}, headers=HEADERS).status_code == 415


# ------------------------------------------------------------------------------- audio


def test_audio_wrong_content_type_is_415(client: TestClient) -> None:
    login(client)
    groq_env()
    transport_returning(never_called)
    for bad in ("application/json", "text/plain", "video/webm", "audio/flac", ""):
        response = client.post(
            "/api/turn/audio", content=b"audio", headers={**HEADERS, "Content-Type": bad}
        )
        assert response.status_code == 415, bad
        assert response.json()["error_code"] == "audio_unsupported_type"


@pytest.mark.parametrize(
    "content_type",
    [
        "audio/webm",
        "audio/webm;codecs=opus",
        "audio/ogg; codecs=opus",
        "audio/mp4",
        "audio/mpeg",
        "audio/wav",
        "AUDIO/WEBM",
    ],
)
def test_every_accepted_type_gets_through_to_stt(client: TestClient, content_type: str) -> None:
    login(client)
    groq_env()
    seen = transport_returning(lambda _r: httpx.Response(200, json={"text": "namaste"}))
    response = client.post(
        "/api/turn/audio", content=b"audio", headers={**HEADERS, "Content-Type": content_type}
    )
    assert response.status_code == 200, response.text
    assert len(seen) == 1


def test_audio_over_2mb_is_413_and_exactly_2mb_is_accepted(client: TestClient) -> None:
    login(client, "marathi")
    groq_env()
    seen = transport_returning(lambda _r: httpx.Response(200, json={"text": "ok"}))
    big = client.post("/api/turn/audio", content=b"a" * (MAX_AUDIO_BYTES + 1), headers=WEBM)
    assert big.status_code == 413
    assert big.json() == {
        "error_code": "audio_too_large",
        "message": messages.message(messages.AUDIO_TOO_LARGE, Language.MARATHI),
    }
    assert seen == []
    assert (
        client.post("/api/turn/audio", content=b"a" * MAX_AUDIO_BYTES, headers=WEBM).status_code
        == 200
    )


def test_audio_over_2mb_without_content_length_is_413(client: TestClient) -> None:
    login(client)
    groq_env()
    seen = transport_returning(never_called)

    def chunks() -> Any:
        for _ in range(3):
            yield b"a" * (MAX_AUDIO_BYTES // 2)  # chunked: no Content-Length header

    response = client.post("/api/turn/audio", content=chunks(), headers=WEBM)
    assert response.status_code == 413
    assert seen == []


def test_empty_audio_is_422(client: TestClient) -> None:
    login(client)
    groq_env()
    transport_returning(never_called)
    response = client.post("/api/turn/audio", content=b"", headers=WEBM)
    assert response.status_code == 422
    assert response.json()["error_code"] == "audio_empty"


@pytest.mark.parametrize("language", [lang.value for lang in Language])
def test_stt_in_mock_mode_is_409_with_no_network_call(client: TestClient, language: str) -> None:
    login(client, language)
    # Keys are present but MOCK_MODE forces mock; the second case has no keys at all.
    for settings in (
        set_settings(GROQ_API_KEY=GROQ_KEY, GROQ_STT_MODEL="m", MOCK_MODE="true"),
        set_settings(),
    ):
        assert settings.mock_mode is True or settings.groq_api_key is None
        seen = transport_returning(never_called)
        response = client.post("/api/turn/audio", content=b"audio", headers=WEBM)
        assert response.status_code == 409
        assert response.json() == {
            "error_code": "stt_unavailable",
            "message": messages.message(messages.STT_UNAVAILABLE, Language(language)),
        }
        assert seen == []


def test_mock_mode_never_returns_a_transcript(client: TestClient, spy: Spy) -> None:
    login(client)
    set_settings()
    response = client.post("/api/turn/audio", content=b"audio", headers=WEBM)
    assert response.status_code == 409
    assert "transcript" not in response.json()
    assert spy.calls == []


def test_audio_success_transcribes_then_runs_the_turn_as_voice(
    client: TestClient, spy: Spy, db_factory: sessionmaker[Session]
) -> None:
    login(client, "hindi")
    groq_env()
    spoken = "शर्मा जी के 450 उधार, कल देंगे"
    seen = transport_returning(lambda _r: httpx.Response(200, json={"text": f" {spoken}"}))
    before = entry_count(db_factory)
    response = client.post("/api/turn/audio", content=b"fake-webm-bytes", headers=WEBM)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["transcript"] == spoken
    assert body["reply"]["input_text"] == spoken
    assert body["reply"]["source"] == "voice"
    assert body["reply"]["status"] == "stub"
    assert spy.calls == [(spoken, "voice")]
    assert len(seen) == 1
    assert entry_count(db_factory) == before


def test_stt_failure_is_a_friendly_error_in_the_shops_language(
    client: TestClient, spy: Spy
) -> None:
    login(client, "gujarati")
    groq_env()
    transport_returning(lambda _r: httpx.Response(500))
    response = client.post("/api/turn/audio", content=b"audio", headers=WEBM)
    assert response.status_code == 502
    assert response.json() == {
        "error_code": "stt_failed",
        "message": messages.message(messages.STT_FAILED, Language.GUJARATI),
    }
    assert spy.calls == []


def test_silent_recording_gives_transcript_empty(client: TestClient, spy: Spy) -> None:
    login(client)
    groq_env()
    transport_returning(lambda _r: httpx.Response(200, json={"text": "  "}))
    response = client.post("/api/turn/audio", content=b"audio", headers=WEBM)
    assert response.status_code == 422
    assert response.json()["error_code"] == "transcript_empty"
    assert spy.calls == []


def test_a_transcript_over_500_characters_is_text_too_long(client: TestClient, spy: Spy) -> None:
    login(client)
    groq_env()
    transport_returning(lambda _r: httpx.Response(200, json={"text": "a" * 501}))
    response = client.post("/api/turn/audio", content=b"audio", headers=WEBM)
    assert response.status_code == 422
    assert response.json()["error_code"] == "text_too_long"
    assert spy.calls == []


def test_audio_turn_never_logs_the_transcript_audio_or_key(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    login(client)
    groq_env()
    transcript = "Sharma ji ke 450 udhaar kal denge"
    audio = b"RIFFsecret-audio-bytes-" * 20
    transport_returning(lambda _r: httpx.Response(200, json={"text": transcript}))
    with caplog.at_level(logging.DEBUG):
        assert client.post("/api/turn/audio", content=audio, headers=WEBM).status_code == 200
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "stt provider=groq outcome=ok" in logged
    assert transcript not in logged
    assert "Sharma" not in logged
    assert "secret-audio-bytes" not in logged
    assert GROQ_KEY not in logged
