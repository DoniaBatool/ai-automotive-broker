"""
Resend integration --- same job as SendGridService (outbound dealer
broadcast, Stage 5, and the fixed winner notification, Stage 21), used
when EMAIL_PROVIDER=resend. Inbound replies arrive at
app/api/webhooks.py (POST /webhooks/resend/inbound).

Why Resend exists here: the demo is built on Resend because SendGrid's
trial is not available in every country. Client deployments use SendGrid
with the client's own account. Both expose the SAME methods, so the
pipeline never knows which one is active (see app/services/email_provider.py).

Request correlation (guide Stage 30) is unchanged: Reply-To is
reply+<request_id>@<RESEND_INBOUND_DOMAIN>; the inbound webhook reads the
request id from the recipient address.

Uses the Resend REST API (POST /emails) over httpx, so it never blocks
the event loop.
"""
from __future__ import annotations

import httpx

from app.services.sendgrid_service import SendGridService
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

_API_BASE = "https://api.resend.com"
_USER_AGENT = "automotive-broker/1.0"


class ResendNotConfiguredError(RuntimeError):
    """RESEND_API_KEY / RESEND_FROM_EMAIL / RESEND_INBOUND_DOMAIN missing ---
    the send is recorded as failed instead of crashing."""


class ResendService:
    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.resend_api_key
        self._from_email = settings.resend_from_email
        self._inbound_domain = settings.resend_inbound_domain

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
        """Send one email through Resend; returns Resend's email id."""
        if not (self._api_key and self._from_email):
            raise ResendNotConfiguredError("RESEND_API_KEY / RESEND_FROM_EMAIL not set")
        payload: dict = {
            "from": self._from_email,
            "to": [to],
            "subject": subject,
            "text": text,
        }
        if reply_to:
            payload["reply_to"] = reply_to
        if request_id:
            # Secondary correlation signal (guide Stage 30).
            payload["headers"] = {"X-Broker-Request-Id": request_id}

        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{_API_BASE}/emails",
                headers={"Authorization": f"Bearer {self._api_key}", "User-Agent": _USER_AGENT},
                json=payload,
            )
            response.raise_for_status()

        message_id = str(response.json().get("id", ""))
        log_event(
            logger, stage="RESEND_SEND", status="SUCCESS",
            request_id=request_id, message_id=message_id, detail=f"to={to}",
        )
        return message_id

    async def broadcast_to_dealers(
        self, *, dealers, subject: str, body: str, request_id: str
    ) -> list[str]:
        reply_to = self.reply_to_address(request_id)
        return [
            await self.send_email(
                to=dealer.email, subject=subject, text=body,
                request_id=request_id, reply_to=reply_to,
            )
            for dealer in dealers
        ]

    # The winner notification text is fixed (guide Stage 21) and must be
    # identical for every provider, so it is shared, not copied.
    winner_notification = staticmethod(SendGridService.winner_notification)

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

    async def fetch_received_email(self, email_id: str) -> dict:
        """The `email.received` webhook carries metadata only; the body,
        headers and attachments come from the Receiving API."""
        if not self._api_key:
            raise ResendNotConfiguredError("RESEND_API_KEY not set")
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                f"{_API_BASE}/emails/receiving/{email_id}",
                headers={"Authorization": f"Bearer {self._api_key}", "User-Agent": _USER_AGENT},
            )
            response.raise_for_status()
            return response.json()

    async def download_raw_email(self, download_url: str) -> bytes:
        """Full raw MIME (keeps PDF attachments and headers exactly). The
        URL is pre-signed and short-lived, so no API key is sent."""
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(download_url)
            response.raise_for_status()
            return response.content
