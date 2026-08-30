"""
Webhook receivers (guide Stage 2, Stage 7).

Both endpoints: verify signature -> quick response -> hand real work to
a background task. Guide Section 2 / Stage 2 "Production considerations":
"Return a quick HTTP response... avoid doing a very long process inside
the webhook request."
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app import repository
from app.schemas.customer_request import CustomerRequest
from app.services.hubspot_service import HubSpotService
from app.services.mailgun_service import MailgunService
from app.services.openai_service import OpenAIService
from app.services.quote_service import handle_dealer_reply
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event
from app.utils.webhook_security import (
    verify_hubspot_signature,
    verify_mailgun_signature,
    webhook_replay_guard,
)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = get_logger(__name__)


def _new_request_id() -> str:
    # Guide Stage 30 example format: REQ-2026-000123. A UUID suffix is
    # used here instead of a sequence number to avoid needing a
    # database counter for this MVP scaffold.
    return f"REQ-{uuid.uuid4().hex[:12].upper()}"


async def _run_outreach(customer_request: CustomerRequest, request_id: str) -> None:
    """Stage 3-5, run in the background so the webhook can return
    immediately."""
    hubspot = HubSpotService()
    mailgun = MailgunService()
    openai_service = OpenAIService()
    settings = get_settings()

    dealers = await hubspot.get_active_dealers()
    if not dealers:
        log_event(logger, stage="DEALER_PULL", status="NO_ACTIVE_DEALERS", request_id=request_id)
        return

    # Stage 4: generate ONE template, then personalize per dealer only if
    # truly required (guide's "Important design decision" --- avoid one
    # LLM call per dealer).
    template = await openai_service.generate_dealer_email(customer_request, dealers[0])

    await repository.create_request(
        request_id=request_id,
        customer_name=customer_request.customer_name,
        customer_email=customer_request.customer_email,
        vehicle=f"{customer_request.vehicle_make} {customer_request.vehicle_model} {customer_request.year}",
        window_hours=settings.quote_window_hours,
    )

    await mailgun.broadcast_to_dealers(
        dealers=dealers,
        subject=f"Quote Request — {customer_request.vehicle_make} {customer_request.vehicle_model} {customer_request.year}",
        body=template,
        request_id=request_id,
    )
    log_event(logger, stage="OUTREACH_SENT", status="SUCCESS", request_id=request_id, detail=f"dealers={len(dealers)}")


@router.post("/hubspot")
async def hubspot_webhook(request: Request, background_tasks: BackgroundTasks):
    settings = get_settings()
    raw_body = await request.body()

    signature = request.headers.get("X-HubSpot-Signature-v3", "")
    timestamp = request.headers.get("X-HubSpot-Request-Timestamp", "")

    # TODO before production: confirm against HubSpot's signature test
    # tool that `str(request.url)` matches the exact URI HubSpot signed
    # (scheme/host/path/query) for your deployed webhook URL.
    if not verify_hubspot_signature(
        method=request.method,
        uri=str(request.url),
        raw_body=raw_body,
        timestamp=timestamp,
        signature=signature,
        client_secret=settings.hubspot_app_client_secret,
    ):
        log_event(logger, stage="HUBSPOT_WEBHOOK", status="SIGNATURE_INVALID")
        raise HTTPException(status_code=401, detail="Invalid signature")

    if webhook_replay_guard.seen_before(f"hubspot:{signature}"):
        log_event(logger, stage="HUBSPOT_WEBHOOK", status="REPLAY_REJECTED")
        raise HTTPException(status_code=409, detail="Duplicate webhook delivery")

    payload = await request.json()

    # TODO: map the actual HubSpot form-field property names once
    # confirmed with the client (guide Stage 1) --- this assumes the
    # conceptual payload shape from guide Stage 2.
    try:
        customer_request = CustomerRequest(
            customer_id=str(payload["customer_id"]),
            customer_name=payload["customer_name"],
            customer_email=payload["customer_email"],
            vehicle_make=payload["vehicle_make"],
            vehicle_model=payload["vehicle_model"],
            year=int(payload["year"]),
            requirements=payload.get("requirements"),
        )
    except (KeyError, ValueError) as exc:
        log_event(logger, stage="HUBSPOT_WEBHOOK", status="INVALID_PAYLOAD", detail=str(exc))
        raise HTTPException(status_code=422, detail=f"Invalid payload: {exc}") from exc

    request_id = _new_request_id()
    log_event(logger, stage="HUBSPOT_WEBHOOK", status="RECEIVED", request_id=request_id)

    background_tasks.add_task(_run_outreach, customer_request, request_id)
    return {"status": "received", "request_id": request_id}


def _extract_request_id_from_recipient(recipient: str) -> str | None:
    """Stage 30 correlation: recipient looks like
    reply+REQ-XXXXXXXXXXXX@mg.yourdomain.com."""
    local_part = recipient.split("@", 1)[0]
    if local_part.startswith("reply+"):
        return local_part[len("reply+"):]
    return None


def _build_raw_email(form) -> bytes:
    """Prefer Mailgun's full raw MIME (`body-mime`, when the inbound
    route is configured to include it) since it preserves attachments
    and headers exactly. Falls back to a synthesized minimal message
    from the parsed fields Mailgun always sends, so the pipeline still
    works without that route option enabled."""
    body_mime = form.get("body-mime")
    if body_mime:
        return body_mime.encode("utf-8") if isinstance(body_mime, str) else bytes(body_mime)

    sender = form.get("sender", "")
    subject = form.get("subject", "")
    body_html = form.get("body-html")
    body_plain = form.get("body-plain", "")

    if body_html:
        content_type = "text/html"
        body = body_html
    else:
        content_type = "text/plain"
        body = body_plain

    synthetic = (
        f"From: {sender}\r\n"
        f"Subject: {subject}\r\n"
        f"Message-Id: <{form.get('Message-Id', uuid.uuid4().hex)}>\r\n"
        f"Content-Type: {content_type}; charset=utf-8\r\n"
        "\r\n"
        f"{body}"
    )
    return synthetic.encode("utf-8")


@router.post("/mailgun/inbound")
async def mailgun_inbound_webhook(request: Request, background_tasks: BackgroundTasks):
    settings = get_settings()
    form = await request.form()

    timestamp = str(form.get("timestamp", ""))
    token = str(form.get("token", ""))
    signature = str(form.get("signature", ""))

    if not verify_mailgun_signature(
        timestamp=timestamp, token=token, signature=signature,
        signing_key=settings.mailgun_signing_key,
    ):
        log_event(logger, stage="MAILGUN_WEBHOOK", status="SIGNATURE_INVALID")
        raise HTTPException(status_code=401, detail="Invalid signature")

    if webhook_replay_guard.seen_before(f"mailgun:{token}"):
        log_event(logger, stage="MAILGUN_WEBHOOK", status="REPLAY_REJECTED")
        raise HTTPException(status_code=409, detail="Duplicate webhook delivery")

    recipient = str(form.get("recipient", ""))
    request_id = _extract_request_id_from_recipient(recipient)
    if request_id is None:
        log_event(logger, stage="MAILGUN_WEBHOOK", status="NO_CORRELATION", detail=recipient)
        raise HTTPException(status_code=422, detail="Could not correlate reply to a request")

    raw_email = _build_raw_email(form)
    log_event(logger, stage="MAILGUN_WEBHOOK", status="RECEIVED", request_id=request_id)

    background_tasks.add_task(handle_dealer_reply, raw_email, request_id)
    return {"status": "received"}
