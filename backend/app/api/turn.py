"""``POST /api/turn`` (typed or dictated text) and ``POST /api/turn/audio`` (mic recording).

Both run the same ``run_turn`` entry point (feature 03 will put the graph behind it). The
shop always comes from the session cookie. Errors have one shape, ``{error_code, message}``,
with ``message`` in the shop's language (a draft: see app/messages.py).

Text passes through byte for byte: it is validated (not empty, at most 500 characters) but
never trimmed, normalised or recased.
"""

from __future__ import annotations

import logging
from typing import Annotated, Final

import httpx
from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import messages
from app.api.deps import CurrentShop, SettingsDep, TenantDb
from app.graph.turn import TurnReply, TurnSource, run_turn
from app.models import Language
from app.modes import detect_modes
from app.services import stt

router = APIRouter(prefix="/api/turn", tags=["turn"])
logger = logging.getLogger("voicekhata.turn")

MAX_TEXT_CHARS: Final = 500
MAX_AUDIO_BYTES: Final = 2 * 1024 * 1024
REQUEST_HEADER: Final = "x-vk-request"  # sent as X-VK-Request: 1


class TurnApiError(Exception):
    """Raised to answer with ``{error_code, message}``; see ``turn_error_handler``."""

    def __init__(self, status_code: int, error_code: str, language: Language) -> None:
        super().__init__(error_code)
        self.status_code = status_code
        self.error_code = error_code
        self.language = language


async def turn_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, TurnApiError)  # noqa: S101 - registered for this type only
    return JSONResponse(
        {"error_code": exc.error_code, "message": messages.message(exc.error_code, exc.language)},
        status_code=exc.status_code,
    )


def get_stt_transport() -> httpx.BaseTransport | None:
    """Default: real network. Tests override this with ``httpx.MockTransport``."""
    return None


SttTransport = Annotated[httpx.BaseTransport | None, Depends(get_stt_transport)]


class TurnIn(BaseModel):
    text: str  # no strip, no constraints: validated by ``validate_text`` so errors localise


class AudioTurnOut(BaseModel):
    transcript: str
    reply: TurnReply


def validate_text(text: str, language: Language) -> None:
    if not text.strip():
        raise TurnApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, messages.TEXT_EMPTY, language)
    if len(text) > MAX_TEXT_CHARS:
        raise TurnApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, messages.TEXT_TOO_LONG, language)


async def _run(db: TenantDb, shop: CurrentShop, text: str, source: TurnSource) -> TurnReply:
    # The graph (feature 03) makes network calls, so keep it off the event loop.
    return await run_in_threadpool(run_turn, db, shop, text, source=source)


@router.post("")
async def post_turn(body: TurnIn, shop: CurrentShop, db: TenantDb) -> TurnReply:
    validate_text(body.text, shop.preferred_language)
    return await _run(db, shop, body.text, "text")


async def _read_audio(request: Request, language: Language) -> bytes:
    too_large = TurnApiError(status.HTTP_413_CONTENT_TOO_LARGE, messages.AUDIO_TOO_LARGE, language)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_AUDIO_BYTES:
        raise too_large
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_AUDIO_BYTES:  # no Content-Length (chunked), or it lied
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/audio")
async def post_turn_audio(
    request: Request,
    shop: CurrentShop,
    db: TenantDb,
    settings: SettingsDep,
    transport: SttTransport,
) -> AudioTurnOut:
    language = shop.preferred_language
    # CSRF, see app/api/csrf.py. Checked after authentication so an anonymous caller gets 401.
    if request.headers.get(REQUEST_HEADER) != "1":
        raise TurnApiError(status.HTTP_403_FORBIDDEN, messages.REQUEST_HEADER_MISSING, language)
    content_type = request.headers.get("content-type")
    if not stt.is_accepted_audio_type(content_type):
        raise TurnApiError(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, messages.AUDIO_UNSUPPORTED_TYPE, language
        )
    audio = await _read_audio(request, language)
    if not audio:
        raise TurnApiError(status.HTTP_422_UNPROCESSABLE_CONTENT, messages.AUDIO_EMPTY, language)
    # Mock mode never fakes a transcript: the mic is simply unavailable.
    if not detect_modes(settings).stt.is_real:
        raise TurnApiError(status.HTTP_409_CONFLICT, messages.STT_UNAVAILABLE, language)

    try:
        transcript = await run_in_threadpool(
            stt.transcribe,
            settings,
            audio,
            content_type or "",
            language,
            transport=transport,
        )
    except stt.SttError as exc:
        # 502: the upstream speech service failed. The reason code is in the stt log line.
        logger.info("audio turn failed: stt reason=%s", exc.reason)
        raise TurnApiError(status.HTTP_502_BAD_GATEWAY, messages.STT_FAILED, language) from exc

    text = transcript.text
    if not text.strip():
        raise TurnApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT, messages.TRANSCRIPT_EMPTY, language
        )
    validate_text(text, language)
    reply = await _run(db, shop, text, "voice")
    return AudioTurnOut(transcript=text, reply=reply)
