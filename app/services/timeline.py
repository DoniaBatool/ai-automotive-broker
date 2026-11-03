"""
Activity timeline writer (CRM_SPEC.md §3.9 / §4).

Every pipeline event and admin action is recorded through
`record_event()` --- the ONLY writer of `activity_events`. It adds the
row to the caller's session, so the event is committed in the same
transaction as the change it describes.

Never put secrets, API keys or full email bodies into `data`.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ActivityEvent

# CRM_SPEC §4 --- the complete list; record_event() rejects anything else.
EVENT_TYPES = frozenset({
    "CONTACT_CREATED", "CONTACT_UPDATED", "CONTACT_DETAILS_DIFFER",
    "REQUEST_CREATED", "STAGE_CHANGED",
    "DEALERS_MATCHED", "NO_ACTIVE_DEALERS",
    "OUTREACH_DRAFTED", "OUTREACH_DRAFT_FAILED", "OUTREACH_SENT", "OUTREACH_FAILED",
    "REPLY_RECEIVED", "REPLY_FROM_UNKNOWN_SENDER", "REPLY_LATE", "REPLY_DUPLICATE", "REPLY_PARSE_FAILED",
    "QUOTE_EXTRACTED", "QUOTE_EXTRACTION_FAILED", "QUOTE_VALIDATED", "QUOTE_INVALID",
    "QUOTE_NEEDS_REVIEW", "QUOTE_REVIEWED",
    "CURRENCY_NORMALIZED", "CURRENCY_FAILED",
    "WINDOW_CLOSED", "WINNER_SELECTED", "TIE_DETECTED", "NO_VALID_QUOTES",
    "DEALER_LOOKUP_OK", "DEALER_LOOKUP_NOT_FOUND",
    "WINNER_NOTIFIED", "NOTIFICATION_FAILED",
    "NOTE_ADDED",
    "DEALER_CREATED", "DEALER_UPDATED", "DEALER_DEACTIVATED", "DEALER_REACTIVATED",
    "REQUEST_CANCELLED",
    "ERROR",
})

ACTOR_TYPES = frozenset({"system", "ai", "admin", "customer", "dealer"})


class UnknownEventTypeError(ValueError):
    pass


def record_event(
    session: AsyncSession,
    event_type: str,
    summary: str,
    *,
    actor_type: str = "system",
    actor_admin_id: str | None = None,
    request_id: str | None = None,
    contact_id: str | None = None,
    dealer_id: str | None = None,
    reply_id: str | None = None,
    quote_id: int | None = None,
    data: dict | None = None,
) -> ActivityEvent:
    if event_type not in EVENT_TYPES:
        raise UnknownEventTypeError(event_type)
    if actor_type not in ACTOR_TYPES:
        raise ValueError(f"unknown actor_type {actor_type!r}")
    event = ActivityEvent(
        event_type=event_type,
        summary=summary[:500],
        actor_type=actor_type,
        actor_admin_id=actor_admin_id,
        request_id=request_id,
        contact_id=contact_id,
        dealer_id=dealer_id,
        reply_id=reply_id,
        quote_id=quote_id,
        data=data,
    )
    session.add(event)
    return event
