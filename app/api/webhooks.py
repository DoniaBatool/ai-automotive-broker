"""
SendGrid Inbound Parse webhook (guide Stage 7, SendGrid instead of
Mailgun): verify the ECDSA signature -> quick response -> hand the real
work to a background task.

(The HubSpot form webhook of guide Stage 2 was removed in P7 --- the
public intake endpoint in app/api/public.py replaces it.)
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.services.quote_service import handle_dealer_reply
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event
from app.utils.webhook_security import verify_sendgrid_signature, webhook_replay_guard

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = get_logger(__name__)


def _extract_request_id_from_recipient(recipient: str) -> str | None:
    """Stage 30 correlation: the inbound parse "to" field looks like
    reply+REQ-XXXXXXXXXXXX@parse.yourdomain.com."""
    local_part = recipient.split("@", 1)[0]
    if local_part.startswith("reply+"):
        return local_part[len("reply+"):]
    return None


def _build_raw_email(form) -> bytes:
    """Prefer SendGrid's full raw MIME (`email` field, sent only when
    Inbound Parse is configured with "POST the raw, full MIME message")
    since it preserves attachments and headers exactly. Falls back to a
    synthesized minimal message from the parsed fields SendGrid always
    sends, so the pipeline still works without that option enabled."""
    raw_mime = form.get("email")
    if raw_mime:
        return raw_mime.encode("utf-8") if isinstance(raw_mime, str) else bytes(raw_mime)

    sender = form.get("from", "")
    subject = form.get("subject", "")
    body_html = form.get("html")
    body_plain = form.get("text", "")

    if body_html:
        content_type = "text/html"
        body = body_html
    else:
        content_type = "text/plain"
        body = body_plain

    synthetic = (
        f"From: {sender}\r\n"
        f"Subject: {subject}\r\n"
        f"Message-Id: <{uuid.uuid4().hex}>\r\n"
        f"Content-Type: {content_type}; charset=utf-8\r\n"
        "\r\n"
        f"{body}"
    )
    return synthetic.encode("utf-8")


@router.post("/sendgrid/inbound")
async def sendgrid_inbound_webhook(request: Request, background_tasks: BackgroundTasks):
    settings = get_settings()

    # Must read the raw body BEFORE request.form() for the signature
    # check --- SendGrid signs the raw bytes, not the parsed fields.
    # Starlette caches the body on the first .body() call and .form()
    # re-uses that cache, so this does not break form parsing below.
    raw_body = await request.body()

    signature = request.headers.get("X-Twilio-Email-Event-Webhook-Signature", "")
    timestamp = request.headers.get("X-Twilio-Email-Event-Webhook-Timestamp", "")

    if not verify_sendgrid_signature(
        payload=raw_body, timestamp=timestamp, signature=signature,
        public_key=settings.sendgrid_webhook_public_key,
    ):
        log_event(logger, stage="SENDGRID_WEBHOOK", status="SIGNATURE_INVALID")
        raise HTTPException(status_code=401, detail="Invalid signature")

    if webhook_replay_guard.seen_before(f"sendgrid:{signature}"):
        log_event(logger, stage="SENDGRID_WEBHOOK", status="REPLAY_REJECTED")
        raise HTTPException(status_code=409, detail="Duplicate webhook delivery")

    form = await request.form()

    recipient = str(form.get("to", ""))
    request_id = _extract_request_id_from_recipient(recipient)
    if request_id is None:
        log_event(logger, stage="SENDGRID_WEBHOOK", status="NO_CORRELATION", detail=recipient)
        raise HTTPException(status_code=422, detail="Could not correlate reply to a request")

    raw_email = _build_raw_email(form)
    log_event(logger, stage="SENDGRID_WEBHOOK", status="RECEIVED", request_id=request_id)

    background_tasks.add_task(handle_dealer_reply, raw_email, request_id, recipient=recipient)
    return {"status": "received"}
