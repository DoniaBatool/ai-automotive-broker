"""Fixed, non-AI sender signature shared by every outgoing email
(outreach and winner notification). Values come from OUTREACH_SENDER_*."""
from __future__ import annotations

from app.utils.config import get_settings

DEFAULT_SIGNATURE_NAME = "Automotive Broker"


def signature_block() -> str:
    """'Regards,' plus the configured sender name / business / email lines.
    Falls back to 'Automotive Broker' when none are set."""
    settings = get_settings()
    parts = [p for p in (settings.outreach_sender_name, settings.outreach_sender_business,
                         settings.outreach_sender_email) if p]
    return "\n".join(["Regards,", *(parts or [DEFAULT_SIGNATURE_NAME])])
