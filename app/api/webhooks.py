"""
Inbound reply webhooks (guide Stage 7): verify the signature -> quick
response -> hand the real work to a background task.

  POST /webhooks/sendgrid/inbound  SendGrid Inbound Parse (ECDSA signature)
  POST /webhooks/resend/inbound    Resend `email.received` (Svix HMAC signature)

Both feed the same pipeline entry point (handle_dealer_reply). Which one
is used depends on EMAIL_PROVIDER (see docs/EMAIL_PROVIDERS.md).

(The HubSpot form webhook of guide Stage 2 was removed in P7 --- the
public intake endpoint in app/api/public.py replaces it.)
"""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.services.quote_service import handle_dealer_reply
from app.services.resend_service import ResendService
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event
from app.utils.webhook_security import (
    verify_sendgrid_signature,
    verify_svix_signature,
    webhook_replay_guard,
)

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

    return _synthetic_email(
        sender=form.get("from", ""), subject=form.get("subject", ""),
        body_html=form.get("html"), body_plain=form.get("text", ""),
    )


def _synthetic_email(*, sender: str, subject: str, body_html: str | None, body_plain: str | None) -> bytes:
    """Minimal RFC-822 message built from already-parsed fields."""
    body_plain = body_plain or ""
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


# --------------------------------------------------------------------------
# Resend (EMAIL_PROVIDER=resend)
# --------------------------------------------------------------------------


def _request_id_from_addresses(addresses) -> tuple[str | None, str]:
    """First reply+<request_id>@... address among the recipients."""
    for address in addresses or []:
        text = str(address)
        if "<" in text and ">" in text:  # "Name <addr@host>"
            text = text[text.rfind("<") + 1:text.rfind(">")]
        request_id = _extract_request_id_from_recipient(text)
        if request_id:
            return request_id, text
    return None, ""


async def process_resend_email(email_id: str, request_id: str, recipient: str) -> None:
    """Background task: the webhook only carries metadata, so fetch the
    body, then run the normal reply pipeline. A reply is never dropped
    silently: if it cannot be fetched, a placeholder reply (no price) goes
    through the pipeline and lands in manual review."""
    service = ResendService()
    try:
        meta = await service.fetch_received_email(email_id)
    except Exception as exc:  # noqa: BLE001
        log_event(logger, stage="RESEND_WEBHOOK", status="FETCH_FAILED",
                  request_id=request_id, detail=f"{email_id}: {str(exc)[:200]}")
        raw = _synthetic_email(
            sender="unknown@unknown.invalid", subject="(reply could not be fetched)",
            body_html=None,
            body_plain=f"[The reply body could not be fetched from Resend (email_id={email_id}). "
                       "Open it in the Resend dashboard.]",
        )
        await handle_dealer_reply(raw, request_id, recipient=recipient)
        return

    raw: bytes | None = None
    download_url = (meta.get("raw") or {}).get("download_url")
    if download_url:
        try:
            raw = await service.download_raw_email(download_url)
        except Exception as exc:  # noqa: BLE001
            log_event(logger, stage="RESEND_WEBHOOK", status="RAW_DOWNLOAD_FAILED",
                      request_id=request_id, detail=str(exc)[:200])
    if not raw:
        raw = _synthetic_email(
            sender=str(meta.get("from", "")), subject=str(meta.get("subject", "")),
            body_html=meta.get("html"), body_plain=meta.get("text"),
        )
    await handle_dealer_reply(raw, request_id, recipient=recipient)


@router.post("/resend/inbound")
async def resend_inbound_webhook(request: Request, background_tasks: BackgroundTasks):
    settings = get_settings()
    raw_body = await request.body()  # Svix signs the raw bytes

    if not verify_svix_signature(
        payload=raw_body,
        svix_id=request.headers.get("svix-id", ""),
        timestamp=request.headers.get("svix-timestamp", ""),
        signature_header=request.headers.get("svix-signature", ""),
        secret=settings.resend_webhook_secret,
    ):
        log_event(logger, stage="RESEND_WEBHOOK", status="SIGNATURE_INVALID")
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        event = json.loads(raw_body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Body is not valid JSON") from None

    if event.get("type") != "email.received":
        return {"status": "ignored"}

    data = event.get("data") or {}
    email_id = str(data.get("email_id", ""))
    if not email_id:
        raise HTTPException(status_code=422, detail="Missing email_id")

    # Resend delivers at least once: de-duplicate on the email id. Answer
    # 200 (not an error) so Resend stops retrying.
    if webhook_replay_guard.seen_before(f"resend:{email_id}"):
        log_event(logger, stage="RESEND_WEBHOOK", status="DUPLICATE_IGNORED", detail=email_id)
        return {"status": "duplicate"}

    request_id, recipient = _request_id_from_addresses(
        list(data.get("to") or []) + list(data.get("received_for") or [])
    )
    if request_id is None:
        # Permanent condition: 200 so Resend does not retry forever.
        log_event(logger, stage="RESEND_WEBHOOK", status="NO_CORRELATION", detail=email_id)
        return {"status": "no_correlation"}

    log_event(logger, stage="RESEND_WEBHOOK", status="RECEIVED", request_id=request_id)
    background_tasks.add_task(process_resend_email, email_id, request_id, recipient)
    return {"status": "received"}
