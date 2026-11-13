"""
Picks the email provider for outbound mail (EMAIL_PROVIDER).

  sendgrid (default) --- client deployments, the client's own account
  resend             --- the demo

Both classes expose the same methods (reply_to_address, send_email,
broadcast_to_dealers, winner_notification, send_winner_notification), so
outreach_service / quote_service only ever call get_email_service().
Inbound replies use the matching webhook route in app/api/webhooks.py.
"""
from __future__ import annotations

from app.services.resend_service import ResendService
from app.services.sendgrid_service import SendGridService
from app.utils.config import get_settings


def get_email_service() -> SendGridService | ResendService:
    if get_settings().email_provider == "resend":
        return ResendService()
    return SendGridService()
