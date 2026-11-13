"""
Stage 3-5: dealer pull (CRM) -> ONE AI-drafted outreach email ->
SendGrid send to every matched dealer. Runs in the background after a
request is created (public intake or admin), so the HTTP call returns
fast (guide Stage 2 "Production considerations").

Every step is written to the timeline; the stage moves only through
transition_stage().
"""
from __future__ import annotations

import re
from datetime import timedelta

from app.db import get_session, utcnow
from app.models import OutboundEmail, QuoteRequest
from app.services import crm_service
from app.services.openai_service import OpenAIService, personalise_outreach
from app.services.pipeline import Stage, transition_stage
from app.services.email_provider import get_email_service
from app.services.sendgrid_service import SendGridService  # noqa: F401  (kept: tests patch it)
from app.services.timeline import record_event
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)


_SIGNOFF_LINE = re.compile(
    r"^(best regards|kind regards|warm regards|regards|sincerely|yours sincerely|best wishes|thank you|thanks)[,.!]?$",
    re.IGNORECASE,
)


def strip_trailing_signoff(text: str) -> str:
    """Remove a closing line the AI may still add, so the fixed signature
    is the only sign-off."""
    lines = text.rstrip().splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and _SIGNOFF_LINE.match(lines[-1].strip()):
        lines.pop()
    return "\n".join(lines).rstrip()


def add_signature(body: str) -> str:
    """Append the fixed, non-AI sender signature (settings: OUTREACH_SENDER_*)."""
    settings = get_settings()
    signature = ["Regards,"]
    for part in (settings.outreach_sender_name, settings.outreach_sender_business, settings.outreach_sender_email):
        if part:
            signature.append(part)
    return (
        f"{strip_trailing_signoff(body)}\n\n"
        "Please reply to this email with your quote.\n\n"
        + "\n".join(signature)
    )


def outreach_subject(request: QuoteRequest) -> str:
    return f"Quote Request — {request.vehicle} [{request.request_id}]"


async def run_outreach(request_id: str) -> None:
    settings = get_settings()
    async with get_session() as session:
        request = await session.get(QuoteRequest, request_id)
        if request is None or request.status != Stage.NEW:
            log_event(logger, stage="OUTREACH", status="SKIPPED", request_id=request_id)
            return

        # Stage 3 --- dealer pull from the CRM
        dealers = await crm_service.get_active_dealers(session)
        if not dealers:
            record_event(
                session, "NO_ACTIVE_DEALERS", "No active dealers to send the request to",
                request_id=request_id, contact_id=request.contact_id,
            )
            await transition_stage(session, request, Stage.FAILED, reason="No active dealers")
            await session.commit()
            return
        record_event(
            session, "DEALERS_MATCHED", f"{len(dealers)} active dealer(s) selected",
            request_id=request_id, contact_id=request.contact_id,
            data={"dealer_ids": [d.id for d in dealers]},
        )

        # Stage 4 --- ONE AI draft for all dealers
        try:
            template = await OpenAIService().generate_dealer_email(
                crm_service.customer_request_from(request)
            )
        except Exception as exc:  # noqa: BLE001 --- guide §33: record, don't crash
            record_event(
                session, "OUTREACH_DRAFT_FAILED", "AI could not draft the outreach email",
                request_id=request_id, contact_id=request.contact_id,
                data={"error": str(exc)[:300]},
            )
            await transition_stage(session, request, Stage.FAILED, reason="Outreach draft failed")
            await session.commit()
            return
        record_event(
            session, "OUTREACH_DRAFTED", "AI drafted the outreach email",
            actor_type="ai", request_id=request_id, contact_id=request.contact_id,
        )
        await session.commit()

        # Stage 5 --- SendGrid send, one email per dealer (AI never sends)
        sendgrid = get_email_service()
        reply_to = sendgrid.reply_to_address(request_id)
        subject = outreach_subject(request)
        sent = 0
        for dealer in dealers:
            body = add_signature(personalise_outreach(template, dealer.name))
            outbound = OutboundEmail(
                request_id=request_id, dealer_id=dealer.id, kind="OUTREACH",
                to_email=dealer.email, reply_to=reply_to, subject=subject, body=body,
            )
            session.add(outbound)
            try:
                outbound.provider_message_id = await sendgrid.send_email(
                    to=dealer.email, subject=subject, text=body,
                    request_id=request_id, reply_to=reply_to,
                )
                outbound.status = "SENT"
                outbound.sent_at = utcnow()
                sent += 1
                record_event(
                    session, "OUTREACH_SENT", f"Outreach sent to {dealer.name}",
                    request_id=request_id, dealer_id=dealer.id,
                )
            except Exception as exc:  # noqa: BLE001
                outbound.status = "FAILED"
                outbound.error = str(exc)[:500]
                record_event(
                    session, "OUTREACH_FAILED", f"Outreach to {dealer.name} failed",
                    request_id=request_id, dealer_id=dealer.id, data={"error": str(exc)[:300]},
                )
            await session.commit()

        if sent == 0:
            await transition_stage(session, request, Stage.FAILED, reason="Outreach could not be sent to any dealer")
        else:
            now = utcnow()
            request.outreach_sent_at = now
            request.deadline = now + timedelta(hours=settings.quote_window_hours)
            await transition_stage(
                session, request, Stage.OUTREACH_SENT,
                reason=f"Sent to {sent} of {len(dealers)} dealer(s); window closes in {settings.quote_window_hours}h",
            )
        await session.commit()
        log_event(logger, stage="OUTREACH", status="DONE", request_id=request_id, detail=f"sent={sent}")
