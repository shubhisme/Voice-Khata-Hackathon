"""``GET /api/status``: truthful mock/real state per integration, plus tunnel URLs.

The deck quotes this page, so it must never overstate what is built.
"""

from __future__ import annotations

from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.modes import IntegrationState, detect_modes
from app.services.ngrok import fetch_ngrok_public_url
from app.services.public_url import (
    TWILIO_WHATSAPP_WEBHOOK_PATH,
    PublicUrlSource,
    resolve_public_base_url,
)

router = APIRouter()

WEBHOOK_NOT_READY_NOTE = (
    "Not active until feature 08 (WhatsApp confirmation). The route does not exist yet."
)


class IntegrationOut(BaseModel):
    mode: Literal["mock", "real"]
    missing_env: list[str]
    forced_mock: bool

    @classmethod
    def from_state(cls, state: IntegrationState) -> IntegrationOut:
        return cls(
            mode=state.mode.value,
            missing_env=list(state.missing_env),
            forced_mock=state.forced_mock,
        )


class IntegrationsOut(BaseModel):
    llm: IntegrationOut
    stt: IntegrationOut
    whatsapp: IntegrationOut
    indic_stt: IntegrationOut


class NgrokOut(BaseModel):
    configured: bool
    state: Literal["idle_no_token", "online", "unreachable"]
    public_url: str | None


class TwilioWebhookOut(BaseModel):
    path: str
    url: str
    webhook_ready: bool
    note: str


class StatusResponse(BaseModel):
    service: str
    mock_mode_forced: bool
    any_mock: bool
    integrations: IntegrationsOut
    ngrok: NgrokOut
    public_base_url: str
    public_base_url_source: PublicUrlSource
    twilio_webhook: TwilioWebhookOut


def get_ngrok_transport() -> httpx.AsyncBaseTransport | None:
    """Default: real network. Tests override this with ``httpx.MockTransport``."""
    return None


@router.get("/api/status", response_model=StatusResponse)
async def status(
    settings: Annotated[Settings, Depends(get_settings)],
    transport: Annotated[httpx.AsyncBaseTransport | None, Depends(get_ngrok_transport)],
) -> StatusResponse:
    modes = detect_modes(settings)

    ngrok_configured = settings.ngrok_authtoken is not None
    ngrok_url: str | None = None
    if ngrok_configured:
        ngrok_url = await fetch_ngrok_public_url(settings.ngrok_api_url, transport=transport)
    ngrok_state: Literal["idle_no_token", "online", "unreachable"]
    if not ngrok_configured:
        ngrok_state = "idle_no_token"
    elif ngrok_url:
        ngrok_state = "online"
    else:
        ngrok_state = "unreachable"

    base_url, source = resolve_public_base_url(settings.public_base_url, ngrok_url)

    return StatusResponse(
        service="voice-khata-api",
        mock_mode_forced=modes.forced_mock,
        any_mock=modes.any_mock,
        integrations=IntegrationsOut(
            llm=IntegrationOut.from_state(modes.llm),
            stt=IntegrationOut.from_state(modes.stt),
            whatsapp=IntegrationOut.from_state(modes.whatsapp),
            indic_stt=IntegrationOut.from_state(modes.indic_stt),
        ),
        ngrok=NgrokOut(configured=ngrok_configured, state=ngrok_state, public_url=ngrok_url),
        public_base_url=base_url,
        public_base_url_source=source,
        twilio_webhook=TwilioWebhookOut(
            path=TWILIO_WHATSAPP_WEBHOOK_PATH,
            url=base_url + TWILIO_WHATSAPP_WEBHOOK_PATH,
            webhook_ready=False,
            note=WEBHOOK_NOT_READY_NOTE,
        ),
    )
