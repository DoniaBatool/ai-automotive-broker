"""
SendGrid integration --- outbound dealer broadcast (Stage 5), and the
fixed final winner notification (Stage 21). Inbound reply handling lives
in app/api/webhooks.py + app/services/email_service.py (Stage 6-9).

Chosen over Mailgun for this learning build (2026): both offer a free,
no-time-limit tier around 100 emails/day, but SendGrid is what the
original client methodology document (Section "Assumptions &
Dependencies") actually names throughout, so sticking with it keeps this
build aligned with what the doc describes end to end.

Recommended Implementation Decision: use a dedicated/isolated sending
subdomain for dealer outreach (guide Stage 5, "Deliverability") to
protect the client's primary domain reputation --- configure this via
SendGrid domain authentication, not in this code.

Request correlation (guide Stage 30): each outreach email sets a
request-specific Reply-To address (reply+<request_id>@<inbound-domain>).
SendGrid's Inbound Parse (configured against that domain's MX records)
routes replies to that address back to the inbound webhook, and the
webhook reads the request_id straight off the "to" field --- avoids
depending on the subject line or on dealers preserving custom headers in
their reply.

Uses the SendGrid Web API v3 (`/mail/send`) directly over httpx rather
than the official `sendgrid` SDK's `SendGridAPIClient`, because that SDK
call is synchronous and would block the event loop inside this async
service. The `sendgrid` package is still a dependency (see
requirements.txt) --- only for its `eventwebhook` signature-verification
helper, in app/utils/webhook_security.py.
"""
from __future__ import annotations

import httpx

from app.utils.config import get_settings
from app.utils.signature import signature_block
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

_SEND_URL = "https://api.sendgrid.com/v3/mail/send"


class SendGridNotConfiguredError(RuntimeError):
    """SENDGRID_API_KEY / SENDGRID_FROM_EMAIL / SENDGRID_INBOUND_DOMAIN
    missing --- the send is recorded as failed instead of crashing."""


class SendGridService:
    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.sendgrid_api_key
        self._from_email = settings.sendgrid_from_email
        self._inbound_domain = settings.sendgrid_inbound_domain

    def reply_to_address(self, request_id: str) -> str:
        return f"reply+{request_id}@{self._inbound_domain}"

    async def send_email(
        self,
        *,
        to: str,
        subject: str,
        text: str,
        request_id: str | None = None,
        reply_to: str | None = None,
    ) -> str:
        """Send one email through SendGrid; returns the message id from
        the `X-Message-Id` response header (SendGrid's `/mail/send`
        returns 202 with an empty body on success)."""
        if not (self._api_key and self._from_email):
            raise SendGridNotConfiguredError("SENDGRID_API_KEY / SENDGRID_FROM_EMAIL not set")
        payload: dict = {
            "personalizations": [{"to": [{"email": to}]}],
            "from": {"email": self._from_email},
            "subject": subject,
            "content": [{"type": "text/plain", "value": text}],
        }
        if reply_to:
            payload["reply_to"] = {"email": reply_to}
        if request_id:
            # Secondary correlation signal, in case a dealer's mail client
            # preserves custom headers on reply (guide Stage 30).
            payload["headers"] = {"X-Broker-Request-Id": request_id}

        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                _SEND_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
            )
            response.raise_for_status()

        message_id = response.headers.get("X-Message-Id", "")
        log_event(
            logger,
            stage="SENDGRID_SEND",
            status="SUCCESS",
            request_id=request_id,
            message_id=message_id,
            detail=f"to={to}",
        )
        return message_id

    async def broadcast_to_dealers(
        self, *, dealers, subject: str, body: str, request_id: str
    ) -> list[str]:
        """Stage 5: send the single AI-generated template to every matched
        dealer. AI is not involved in sending --- SendGrid handles delivery."""
        reply_to = self.reply_to_address(request_id)
        message_ids = []
        for dealer in dealers:
            message_id = await self.send_email(
                to=dealer.email, subject=subject, text=body,
                request_id=request_id, reply_to=reply_to,
            )
            message_ids.append(message_id)
        return message_ids

    @staticmethod
    def winner_notification(
        *, dealer_name: str, customer_name: str, customer_email: str, vehicle: str,
    ) -> tuple[str, str]:
        """Stage 21: fixed, non-AI final notification (subject, body)."""
        subject = "Customer Quote Request — Winning Dealer"
        body = (
            f"Hello {dealer_name},\n\n"
            "Thank you for your quotation.\n\n"
            "The customer has selected your quote for the requested vehicle.\n\n"
            "Customer details:\n"
            f"Name: {customer_name}\n"
            f"Email: {customer_email}\n\n"
            "Vehicle:\n"
            f"{vehicle}\n\n"
            "Please proceed with the next step.\n\n"
            + signature_block()
        )
        return subject, body

    async def send_winner_notification(
        self, *, dealer_email: str, dealer_name: str, customer_name: str,
        customer_email: str, vehicle: str, request_id: str,
    ) -> str:
        subject, body = self.winner_notification(
            dealer_name=dealer_name, customer_name=customer_name,
            customer_email=customer_email, vehicle=vehicle,
        )
        return await self.send_email(
            to=dealer_email, subject=subject, text=body, request_id=request_id
        )
