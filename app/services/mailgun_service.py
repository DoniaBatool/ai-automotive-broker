"""
Mailgun integration --- outbound dealer broadcast (Stage 5), and the
fixed final winner notification (Stage 21). Inbound reply handling lives
in app/api/webhooks.py + app/services/email_service.py (Stage 6-9).

Recommended Implementation Decision: use a dedicated/isolated sending
subdomain for dealer outreach (guide Stage 5, "Deliverability") to
protect the client's primary domain reputation.

Request correlation (guide Stage 30): each outreach email sets a
request-specific Reply-To address (reply+<request_id>@<domain>). Mailgun
routes replies to that address back to the inbound webhook, and the
webhook reads the request_id straight off the "recipient" field ---
avoids depending on the subject line or on dealers preserving custom
headers in their reply.
"""
from __future__ import annotations

import httpx

from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)


class MailgunService:
    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.mailgun_api_key
        self._domain = settings.mailgun_domain
        self._from_email = settings.mailgun_from_email

    def reply_to_address(self, request_id: str) -> str:
        return f"reply+{request_id}@{self._domain}"

    async def send_email(
        self,
        *,
        to: str,
        subject: str,
        text: str,
        request_id: str | None = None,
        reply_to: str | None = None,
    ) -> str:
        """Send one email through Mailgun; returns the Mailgun message id."""
        url = f"https://api.mailgun.net/v3/{self._domain}/messages"
        data = {
            "from": self._from_email,
            "to": to,
            "subject": subject,
            "text": text,
        }
        if reply_to:
            data["h:Reply-To"] = reply_to
        if request_id:
            # Secondary correlation signal, in case a dealer's mail client
            # preserves custom headers on reply (guide Stage 30).
            data["h:X-Broker-Request-Id"] = request_id

        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, auth=("api", self._api_key), data=data)
            response.raise_for_status()
            result = response.json()

        message_id = result.get("id", "")
        log_event(
            logger,
            stage="MAILGUN_SEND",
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
        dealer. AI is not involved in sending --- Mailgun handles delivery."""
        reply_to = self.reply_to_address(request_id)
        message_ids = []
        for dealer in dealers:
            message_id = await self.send_email(
                to=dealer.email, subject=subject, text=body,
                request_id=request_id, reply_to=reply_to,
            )
            message_ids.append(message_id)
        return message_ids

    async def send_winner_notification(
        self, *, dealer_email: str, dealer_name: str, customer_name: str,
        customer_email: str, vehicle: str, request_id: str,
    ) -> str:
        """Stage 21: fixed, non-AI final notification template."""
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
            "Regards,\n"
            "Automotive Broker"
        )
        return await self.send_email(
            to=dealer_email, subject=subject, text=body, request_id=request_id
        )
