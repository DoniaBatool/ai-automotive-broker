"""
Structured dealer quote --- the contract between OpenAI's extraction
output and Python's deterministic business logic (guide Stage 12 /
Section 26).

`needs_review` / `review_reason` (2026 update): when the model cannot
confidently find a price, currency, or vehicle match, it says so
explicitly. Such quotes are excluded from automatic comparison and go to
the manual review queue instead of being silently dropped.

`received_at` is populated by the system after extraction, never by the
model.

NOTE: DealerQuote is sent to OpenAI as a strict JSON schema --- keep it
flat and always pass it through openai_service._strict_json_schema().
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
    """A dealer record from the CRM `dealers` table (guide Stage 3)."""

    id: str
    name: str
    email: EmailStr
    status: str
