"""
Structured dealer quote --- the contract between OpenAI's extraction
output and Python's deterministic business logic (guide Stage 12 /
Section 26).

`needs_review` / `review_reason` are a Recommended Implementation
Decision (2026 update): when the model cannot confidently find a price,
currency, or vehicle match, it should say so explicitly instead of the
application guessing from a missing/invalid field. Quotes flagged this
way are excluded from automatic comparison (Stage 18 / Section 50) and
routed to manual review (Stage 51) instead of being silently dropped.

`received_at` is populated by the system after extraction (see
quote_service.handle_dealer_reply), never by the model --- it exists so
business/winner.py can offer an "earliest reply" tie-break option
(guide Stage 54) without a second lookup.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class DealerQuote(BaseModel):
    dealer_name: str
    dealer_email: EmailStr
    vehicle: str
    price: float | None = Field(default=None, gt=0)
    currency: str | None = None
    delivery_time: str | None = None
    availability: str | None = None
    additional_fees: float | None = None
    needs_review: bool = False
    review_reason: str | None = None
    received_at: datetime | None = None


class Dealer(BaseModel):
    """A dealer record as retrieved from the HubSpot custom object (Stage 3)."""

    id: str
    hubspot_id: str
    name: str
    email: EmailStr
    status: str
