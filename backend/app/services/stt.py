"""Speech-to-text: Groq's OpenAI-compatible transcription endpoint, plus an optional Indic
fallback of our own.

Groq (checked against console.groq.com/docs/speech-to-text on 2026-11-28, see
FEATURES/02-input-and-stt.md "Deviations"):
``POST https://api.groq.com/openai/v1/audio/transcriptions``, ``Authorization: Bearer <key>``,
multipart fields ``file`` and ``model`` (plus optional ``language``, ``response_format``,
``temperature``); the JSON answer carries ``text``. The model comes from ``GROQ_STT_MODEL``.

Indic fallback (UNVERIFIED: no endpoint exists to test against; the contract is ours):
``POST {INDIC_STT_URL}/transcribe``, multipart ``file`` and ``language`` (``mr`` or ``gu``),
answer ``{"text": "..."}``. Tried first only for Marathi and Gujarati shops, never retried;
any failure falls through to Groq.

Timeout 15 s per call. Groq gets one retry on a timeout, a network error or a 5xx, and none
on a 4xx. Every failure becomes an ``SttError`` with a short reason code.

Logging: provider, duration, byte size, outcome code and transcript length only. Never the
audio, the transcript, or the API key.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Final

import httpx

from app.config import Settings
from app.models import Language
from app.modes import detect_modes

logger = logging.getLogger("voicekhata.stt")

GROQ_TRANSCRIPTIONS_URL: Final = "https://api.groq.com/openai/v1/audio/transcriptions"
TIMEOUT_SECONDS: Final = 15.0
GROQ_ATTEMPTS: Final = 2  # the first try plus one retry

# Accepted upload types, mapped to the file extension Groq uses to detect the format.
AUDIO_EXTENSIONS: Final[dict[str, str]] = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
}

# Whisper language hints (ISO 639-1). Hinglish gets none (auto-detect); its transcript may
# therefore come back in Devanagari, which the pipeline must accept anyway.
LANGUAGE_HINTS: Final[dict[Language, str | None]] = {
    Language.HINDI: "hi",
    Language.MARATHI: "mr",
    Language.GUJARATI: "gu",
    Language.HINGLISH: None,
}
INDIC_LANGUAGES: Final = frozenset({Language.MARATHI, Language.GUJARATI})


class SttError(Exception):
    """Transcription failed. ``reason`` is a short code, safe to log."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    provider: str  # "groq" or "indic"


def base_content_type(value: str | None) -> str:
    """``audio/webm;codecs=opus`` -> ``audio/webm`` (lowercased, parameters dropped)."""
    return (value or "").split(";")[0].strip().lower()


def is_accepted_audio_type(value: str | None) -> bool:
    return base_content_type(value) in AUDIO_EXTENSIONS


def _clean(text: object) -> str:
    # Whisper often returns a leading space. This is a provider artefact, not user text.
    return text.strip() if isinstance(text, str) else ""


def _log(provider: str, started: float, size: int, outcome: str, chars: int = 0) -> None:
    logger.info(
        "stt provider=%s outcome=%s duration_ms=%d audio_bytes=%d transcript_chars=%d",
        provider,
        outcome,
        round((time.monotonic() - started) * 1000),
        size,
        chars,
    )


def _extract_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError as exc:
        raise SttError("bad_response") from exc
    if not isinstance(body, dict) or not isinstance(body.get("text"), str):
        raise SttError("bad_response")
    return _clean(body["text"])


def _groq_once(
    client: httpx.Client, settings: Settings, audio: bytes, content_type: str, language: Language
) -> str:
    key = settings.groq_api_key
    if key is None or settings.groq_stt_model is None:
        raise SttError("not_configured")
    data = {"model": settings.groq_stt_model, "response_format": "json", "temperature": "0"}
    hint = LANGUAGE_HINTS[language]
    if hint is not None:
        data["language"] = hint
    extension = AUDIO_EXTENSIONS[content_type]
    try:
        response = client.post(
            GROQ_TRANSCRIPTIONS_URL,
            headers={"Authorization": f"Bearer {key.get_secret_value()}"},
            data=data,
            files={"file": (f"audio.{extension}", audio, content_type)},
        )
    except httpx.TimeoutException as exc:
        raise SttError("timeout") from exc
    except httpx.TransportError as exc:
        raise SttError("network") from exc
    if response.status_code >= 500:
        raise SttError("upstream_5xx")
    if response.status_code >= 400:
        raise SttError("upstream_4xx")
    return _extract_text(response)


def _groq(
    settings: Settings,
    audio: bytes,
    content_type: str,
    language: Language,
    transport: httpx.BaseTransport | None,
) -> str:
    retryable = {"timeout", "network", "upstream_5xx"}
    with httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        for attempt in range(GROQ_ATTEMPTS):
            try:
                return _groq_once(client, settings, audio, content_type, language)
            except SttError as exc:
                if exc.reason not in retryable or attempt == GROQ_ATTEMPTS - 1:
                    raise
    raise SttError("unreachable")  # pragma: no cover - the loop always returns or raises


def _indic(
    url: str,
    audio: bytes,
    content_type: str,
    language: Language,
    transport: httpx.BaseTransport | None,
) -> str:
    hint = LANGUAGE_HINTS[language] or ""
    extension = AUDIO_EXTENSIONS[content_type]
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport) as client:
            response = client.post(
                f"{url.rstrip('/')}/transcribe",
                data={"language": hint},
                files={"file": (f"audio.{extension}", audio, content_type)},
            )
    except httpx.TimeoutException as exc:
        raise SttError("timeout") from exc
    except httpx.TransportError as exc:
        raise SttError("network") from exc
    if response.status_code >= 400:
        raise SttError("upstream_5xx" if response.status_code >= 500 else "upstream_4xx")
    text = _extract_text(response)
    if not text:
        raise SttError("empty_transcript")
    return text


def transcribe(
    settings: Settings,
    audio: bytes,
    content_type: str,
    language: Language,
    *,
    transport: httpx.BaseTransport | None = None,
) -> Transcript:
    """Turn recorded audio into text. Raises ``SttError`` if no provider could.

    The caller has checked that Groq STT is configured and that ``content_type`` is
    accepted. ``transport`` is for tests; production leaves it ``None``.
    """
    content_type = base_content_type(content_type)
    size = len(audio)
    modes = detect_modes(settings)

    if modes.indic_stt.is_real and language in INDIC_LANGUAGES and settings.indic_stt_url:
        started = time.monotonic()
        try:
            text = _indic(settings.indic_stt_url, audio, content_type, language, transport)
        except SttError as exc:
            _log("indic", started, size, exc.reason)
        else:
            _log("indic", started, size, "ok", len(text))
            return Transcript(text=text, provider="indic")

    if not modes.stt.is_real:
        raise SttError("not_configured")
    started = time.monotonic()
    try:
        text = _groq(settings, audio, content_type, language, transport)
    except SttError as exc:
        _log("groq", started, size, exc.reason)
        raise
    _log("groq", started, size, "ok", len(text))
    return Transcript(text=text, provider="groq")
