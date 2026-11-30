"""Twilio webhooks (feature 08). Outside ``/api``: no session cookie, form-encoded bodies.

* ``POST /webhooks/twilio/whatsapp``: a customer's WhatsApp message.
* ``POST /webhooks/twilio/status``: a delivery-status callback for a message we sent.

Both are **signature-validated** in code (``app.services.twilio.validate_signature``). A
missing or wrong ``X-Twilio-Signature``, or Twilio not configured (WhatsApp in mock mode),
is **403** and nothing is read or written.

The signed URL is rebuilt as Twilio called it: ``PUBLIC_BASE_URL`` when set, otherwise the
``X-Forwarded-Proto`` and ``X-Forwarded-Host`` (or ``Host``) headers, which is what ngrok
passes on, plus the path and the raw query string. Trusting those headers is safe here: a
forged header only changes the URL, and the HMAC still needs the auth token.

Inbound flow: match the sender's number to one shop (``match_inbound_sender``; several shops
pick the one that messaged the number most recently), then run the shared handler
(``app.services.inbound``) in a session scoped to that shop. An unknown number is logged
masked and gets no reply. Replies go through the outbox, never through TwiML, so the answer
is always an empty ``<Response/>`` with 200. A redelivered ``MessageSid`` is acknowledged and
nothing is done again.

The CSRF middleware (``app.api.csrf``) only covers ``/api``, so these routes are untouched by
it; the signature is their defence.
"""

from __future__ import annotations

import logging
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from starlette.concurrency import run_in_threadpool

from app.api.deps import SessionFactory, SettingsDep
from app.config import Settings
from app.log import mask_phone
from app.models import Customer, MessageChannel
from app.modes import detect_modes
from app.services import twilio, whatsapp
from app.services.customer_lookup import match_inbound_sender
from app.services.inbound import handle_inbound
from app.services.public_url import TWILIO_STATUS_WEBHOOK_PATH, TWILIO_WHATSAPP_WEBHOOK_PATH
from app.tenancy import shop_scoped_session

logger = logging.getLogger("voicekhata.webhooks")

router = APIRouter(tags=["webhooks"])

EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
MAX_WEBHOOK_BYTES = 64 * 1024


def empty_twiml() -> Response:
    return Response(content=EMPTY_TWIML, media_type="text/xml")


def _first(value: str | None) -> str | None:
    if not value:
        return None
    head = value.split(",")[0].strip()
    return head or None


def public_request_url(request: Request, settings: Settings) -> str:
    """The URL Twilio signed: public base + path + raw query string."""
    if settings.public_base_url:
        base = settings.public_base_url.rstrip("/")
    else:
        proto = _first(request.headers.get("x-forwarded-proto")) or request.url.scheme
        host = (
            _first(request.headers.get("x-forwarded-host"))
            or request.headers.get("host")
            or request.url.netloc
        )
        base = f"{proto}://{host}"
    query = request.url.query
    return base + request.url.path + (f"?{query}" if query else "")


def forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


async def verified_params(request: Request, settings: Settings) -> list[tuple[str, str]]:
    """The form parameters, only if the request really comes from Twilio. 403 otherwise."""
    if not detect_modes(settings).whatsapp.is_real or settings.twilio_auth_token is None:
        logger.warning("twilio webhook refused: WhatsApp is not configured (mock mode)")
        raise forbidden()
    raw = await request.body()
    if len(raw) > MAX_WEBHOOK_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="too large")
    try:
        params = parse_qsl(raw.decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError as exc:
        raise forbidden() from exc
    signature = request.headers.get("x-twilio-signature")
    url = public_request_url(request, settings)
    if not twilio.validate_signature(
        settings.twilio_auth_token.get_secret_value(), url, params, signature
    ):
        logger.warning(
            "twilio webhook refused: %s signature", "bad" if signature else "missing"
        )
        raise forbidden()
    return params


def _handle_message(
    factory: sessionmaker[Session], settings: Settings, sender: str, body: str, sid: str
) -> None:
    try:
        match = match_inbound_sender(sender, factory)
        if match is None:
            logger.info("inbound from an unknown number %s: ignored", mask_phone(sender))
            return
        with shop_scoped_session(match.shop_id, factory) as db:
            customer = db.scalars(select(Customer).where(Customer.id == match.customer_id)).one()
            handle_inbound(
                db,
                customer,
                body,
                channel=MessageChannel.TWILIO,
                provider_sid=sid,
                settings=settings,
            )
    except Exception as exc:
        # Never a 500 to Twilio: the message is logged (type only) and acknowledged.
        logger.warning("inbound handling failed: %s", type(exc).__name__)


@router.post(TWILIO_WHATSAPP_WEBHOOK_PATH)
async def twilio_whatsapp_inbound(
    request: Request, settings: SettingsDep, factory: SessionFactory
) -> Response:
    values = dict(await verified_params(request, settings))
    sid = values.get("MessageSid") or values.get("SmsMessageSid")
    sender = values.get("From")
    if not sid or not sender:
        return empty_twiml()
    body = values.get("Body", "")
    await run_in_threadpool(_handle_message, factory, settings, sender, body, sid)
    return empty_twiml()


def _apply_status(
    factory: sessionmaker[Session], sid: str, message_status: str, error_code: str | None
) -> None:
    try:
        if not whatsapp.apply_status_callback(factory, sid, message_status, error_code):
            logger.info("status callback for an unknown message: ignored")
    except Exception as exc:
        logger.warning("status callback failed: %s", type(exc).__name__)


@router.post(TWILIO_STATUS_WEBHOOK_PATH)
async def twilio_status_callback(
    request: Request, settings: SettingsDep, factory: SessionFactory
) -> Response:
    values = dict(await verified_params(request, settings))
    sid = values.get("MessageSid")
    message_status = values.get("MessageStatus")
    if sid and message_status:
        await run_in_threadpool(
            _apply_status, factory, sid, message_status, values.get("ErrorCode") or None
        )
    return empty_twiml()
