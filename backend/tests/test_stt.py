"""The STT client: Groq request shape, retry rules, language hints, Indic routing, logging."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.models import Language
from app.services import stt
from app.services.stt import SttError, transcribe

KEY = "gsk_test_SECRET_do_not_log_0123456789"
INDIC = "https://indic.example.test"
AUDIO = b"RIFF-secret-audio-bytes"


def make(**env: str) -> Settings:
    return Settings(**{k.lower(): v for k, v in env.items()})  # type: ignore[arg-type]


def groq_settings(**extra: str) -> Settings:
    return make(GROQ_API_KEY=KEY, GROQ_STT_MODEL="whisper-from-env", **extra)


class Recorder:
    """A MockTransport that logs requests and answers by host."""

    def __init__(
        self,
        groq: Callable[[httpx.Request], httpx.Response] | None = None,
        indic: Callable[[httpx.Request], httpx.Response] | None = None,
    ) -> None:
        self.requests: list[httpx.Request] = []
        self._groq = groq
        self._indic = indic
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        handler = self._indic if request.url.host == "indic.example.test" else self._groq
        if handler is None:
            raise AssertionError(f"unexpected call to {request.url}")
        return handler(request)

    def hosts(self) -> list[str]:
        return [r.url.host for r in self.requests]


def ok(text: str) -> Callable[[httpx.Request], httpx.Response]:
    return lambda _r: httpx.Response(200, json={"text": text})


def form_field(request: httpx.Request, name: str) -> str | None:
    """Read one plain field out of a multipart body."""
    body = request.read().decode("utf-8", "replace")
    marker = f'name="{name}"'
    if marker not in body:
        return None
    part = body.split(marker, 1)[1]
    return part.split("\r\n\r\n", 1)[1].split("\r\n", 1)[0]


# ------------------------------------------------------------------------------- groq


def test_success_posts_to_groqs_transcription_endpoint_with_bearer_auth() -> None:
    rec = Recorder(groq=ok(" namaste "))
    result = transcribe(
        groq_settings(), AUDIO, "audio/webm;codecs=opus", Language.HINDI, transport=rec.transport
    )
    assert result == stt.Transcript(text="namaste", provider="groq")  # whisper's space is dropped
    (request,) = rec.requests
    assert str(request.url) == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert request.method == "POST"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert b'filename="audio.webm"' in request.read()
    assert b"audio/webm" in request.read()


def test_the_model_comes_from_the_environment() -> None:
    rec = Recorder(groq=ok("x"))
    settings = make(GROQ_API_KEY=KEY, GROQ_STT_MODEL="some-other-model-id")
    transcribe(settings, AUDIO, "audio/wav", Language.HINDI, transport=rec.transport)
    assert form_field(rec.requests[0], "model") == "some-other-model-id"


def test_no_model_id_is_hardcoded_in_the_app() -> None:
    root = Path(stt.__file__).resolve().parents[1]
    offenders = [
        str(path.relative_to(root))
        for path in root.rglob("*.py")
        if "whisper-" in path.read_text(encoding="utf-8").lower()
    ]
    assert offenders == []


@pytest.mark.parametrize(
    ("language", "hint"),
    [
        (Language.HINDI, "hi"),
        (Language.MARATHI, "mr"),
        (Language.GUJARATI, "gu"),
        (Language.HINGLISH, None),
    ],
)
def test_language_hint_is_mapped_per_shop_language(language: Language, hint: str | None) -> None:
    rec = Recorder(groq=ok("x"))
    transcribe(groq_settings(), AUDIO, "audio/webm", language, transport=rec.transport)
    assert form_field(rec.requests[0], "language") == hint


@pytest.mark.parametrize(
    ("content_type", "extension"),
    [
        ("audio/webm", "webm"),
        ("audio/ogg", "ogg"),
        ("audio/mp4", "mp4"),
        ("audio/mpeg", "mp3"),
        ("audio/wav", "wav"),
    ],
)
def test_the_file_name_extension_follows_the_content_type(
    content_type: str, extension: str
) -> None:
    rec = Recorder(groq=ok("x"))
    transcribe(groq_settings(), AUDIO, content_type, Language.HINDI, transport=rec.transport)
    assert f'filename="audio.{extension}"'.encode() in rec.requests[0].read()


def test_a_timeout_is_retried_once_and_then_succeeds() -> None:
    attempts: list[int] = []

    def handler(_r: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(200, json={"text": "ab"})

    rec = Recorder(groq=handler)
    result = transcribe(
        groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport
    )
    assert result.text == "ab"
    assert len(attempts) == 2


def test_a_5xx_is_retried_once() -> None:
    answers = iter([httpx.Response(503), httpx.Response(200, json={"text": "ok"})])
    rec = Recorder(groq=lambda _r: next(answers))
    result = transcribe(
        groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport
    )
    assert result.text == "ok"
    assert len(rec.requests) == 2


def test_two_timeouts_fail_with_a_timeout_reason() -> None:
    def handler(_r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("down")

    rec = Recorder(groq=handler)
    with pytest.raises(SttError) as caught:
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert caught.value.reason == "timeout"
    assert len(rec.requests) == 2  # one retry, no more


def test_two_5xx_fail_after_exactly_two_attempts() -> None:
    rec = Recorder(groq=lambda _r: httpx.Response(502))
    with pytest.raises(SttError) as caught:
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert caught.value.reason == "upstream_5xx"
    assert len(rec.requests) == 2


@pytest.mark.parametrize("code", [400, 401, 413, 422, 429])
def test_a_4xx_is_not_retried(code: int) -> None:
    rec = Recorder(groq=lambda _r: httpx.Response(code, json={"error": "no"}))
    with pytest.raises(SttError) as caught:
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert caught.value.reason == "upstream_4xx"
    assert len(rec.requests) == 1


def test_a_network_error_is_retried_and_reported() -> None:
    def handler(_r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    rec = Recorder(groq=handler)
    with pytest.raises(SttError) as caught:
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert caught.value.reason == "network"
    assert len(rec.requests) == 2


@pytest.mark.parametrize("body", ["not json", "[]", '{"nope": 1}', '{"text": 5}'])
def test_a_malformed_answer_is_a_bad_response(body: str) -> None:
    rec = Recorder(groq=lambda _r: httpx.Response(200, content=body))
    with pytest.raises(SttError) as caught:
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert caught.value.reason == "bad_response"


def test_the_timeout_is_15_seconds() -> None:
    assert stt.TIMEOUT_SECONDS == 15.0


def test_unconfigured_groq_makes_no_call() -> None:
    rec = Recorder()
    with pytest.raises(SttError) as caught:
        transcribe(make(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert caught.value.reason == "not_configured"
    assert rec.requests == []


def test_mock_mode_forces_no_call_even_with_keys() -> None:
    rec = Recorder()
    settings = groq_settings(MOCK_MODE="true")
    with pytest.raises(SttError):
        transcribe(settings, AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    assert rec.requests == []


# ------------------------------------------------------------------------------ indic


@pytest.mark.parametrize("language", [Language.MARATHI, Language.GUJARATI])
def test_indic_is_tried_first_for_marathi_and_gujarati(language: Language) -> None:
    rec = Recorder(indic=ok("from indic"))
    result = transcribe(
        groq_settings(INDIC_STT_URL=INDIC), AUDIO, "audio/webm", language, transport=rec.transport
    )
    assert result == stt.Transcript(text="from indic", provider="indic")
    assert rec.hosts() == ["indic.example.test"]  # Groq was never needed
    request = rec.requests[0]
    assert str(request.url) == f"{INDIC}/transcribe"
    assert form_field(request, "language") == stt.LANGUAGE_HINTS[language]
    assert b'name="file"' in request.read()
    assert "authorization" not in request.headers  # the Groq key must not go to the tunnel


def test_a_trailing_slash_on_the_indic_url_is_fine() -> None:
    rec = Recorder(indic=ok("x"))
    transcribe(
        groq_settings(INDIC_STT_URL=INDIC + "/"),
        AUDIO,
        "audio/webm",
        Language.MARATHI,
        transport=rec.transport,
    )
    assert str(rec.requests[0].url) == f"{INDIC}/transcribe"


@pytest.mark.parametrize("language", [Language.HINDI, Language.HINGLISH])
def test_indic_is_skipped_for_hindi_and_hinglish(language: Language) -> None:
    rec = Recorder(groq=ok("from groq"))
    result = transcribe(
        groq_settings(INDIC_STT_URL=INDIC), AUDIO, "audio/webm", language, transport=rec.transport
    )
    assert result.provider == "groq"
    assert rec.hosts() == ["api.groq.com"]


@pytest.mark.parametrize(
    "indic_failure",
    [
        lambda _r: httpx.Response(500),
        lambda _r: httpx.Response(404),
        lambda _r: httpx.Response(200, json={"text": "  "}),
        lambda _r: httpx.Response(200, content="garbage"),
        lambda _r: (_ for _ in ()).throw(httpx.ConnectTimeout("tunnel down")),
        lambda _r: (_ for _ in ()).throw(httpx.ConnectError("tunnel gone")),
    ],
)
def test_an_indic_failure_falls_back_to_groq(
    indic_failure: Callable[[httpx.Request], httpx.Response],
) -> None:
    rec = Recorder(groq=ok("rescued"), indic=indic_failure)
    result = transcribe(
        groq_settings(INDIC_STT_URL=INDIC),
        AUDIO,
        "audio/webm",
        Language.MARATHI,
        transport=rec.transport,
    )
    assert result == stt.Transcript(text="rescued", provider="groq")
    assert rec.hosts() == ["indic.example.test", "api.groq.com"]  # Indic once, never retried


def test_indic_failure_with_groq_also_down_raises() -> None:
    rec = Recorder(groq=lambda _r: httpx.Response(401), indic=lambda _r: httpx.Response(500))
    with pytest.raises(SttError) as caught:
        transcribe(
            groq_settings(INDIC_STT_URL=INDIC),
            AUDIO,
            "audio/webm",
            Language.GUJARATI,
            transport=rec.transport,
        )
    assert caught.value.reason == "upstream_4xx"


@pytest.mark.parametrize("language", list(Language))
def test_indic_is_never_called_when_the_url_is_unset(language: Language) -> None:
    rec = Recorder(groq=ok("x"))
    transcribe(groq_settings(), AUDIO, "audio/webm", language, transport=rec.transport)
    assert rec.hosts() == ["api.groq.com"]


def test_indic_is_not_called_in_forced_mock_mode() -> None:
    rec = Recorder()
    with pytest.raises(SttError):
        transcribe(
            groq_settings(INDIC_STT_URL=INDIC, MOCK_MODE="true"),
            AUDIO,
            "audio/webm",
            Language.MARATHI,
            transport=rec.transport,
        )
    assert rec.requests == []


# ---------------------------------------------------------------------------- logging


def test_logs_carry_provider_size_outcome_and_length_but_never_content(
    caplog: pytest.LogCaptureFixture,
) -> None:
    transcript = "Sharma ji ke 450 udhaar kal denge"
    rec = Recorder(groq=ok(transcript))
    with caplog.at_level(logging.DEBUG):
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "provider=groq" in logged
    assert "outcome=ok" in logged
    assert f"audio_bytes={len(AUDIO)}" in logged
    assert f"transcript_chars={len(transcript)}" in logged
    assert "duration_ms=" in logged
    assert transcript not in logged
    assert "Sharma" not in logged
    assert "secret-audio-bytes" not in logged
    assert KEY not in logged


def test_failures_log_only_the_reason_code(caplog: pytest.LogCaptureFixture) -> None:
    rec = Recorder(
        groq=lambda _r: httpx.Response(401, json={"error": {"message": f"bad key {KEY}"}})
    )
    with caplog.at_level(logging.DEBUG), pytest.raises(SttError):
        transcribe(groq_settings(), AUDIO, "audio/webm", Language.HINDI, transport=rec.transport)
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "outcome=upstream_4xx" in logged
    assert KEY not in logged
    assert "bad key" not in logged


def test_the_indic_url_and_audio_are_not_logged_by_us(caplog: pytest.LogCaptureFixture) -> None:
    rec = Recorder(indic=ok("hello there"))
    with caplog.at_level(logging.DEBUG):
        transcribe(
            groq_settings(INDIC_STT_URL=INDIC),
            AUDIO,
            "audio/webm",
            Language.MARATHI,
            transport=rec.transport,
        )
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "provider=indic" in logged
    assert "hello there" not in logged
    assert "secret-audio-bytes" not in logged
    assert KEY not in logged


def test_content_type_helpers() -> None:
    assert stt.base_content_type("Audio/WebM; codecs=opus") == "audio/webm"
    assert stt.base_content_type(None) == ""
    assert stt.is_accepted_audio_type("audio/ogg;codecs=opus")
    assert not stt.is_accepted_audio_type("audio/flac")
    assert not stt.is_accepted_audio_type(None)
