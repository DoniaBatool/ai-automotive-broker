"""
API request/response models for the CRM (CRM_SPEC.md §6, §8.1).
Backend validation is the real check; web/ mirrors these rules.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.utils.config import get_settings

T = TypeVar("T")

_PHONE_RE = re.compile(r"^[0-9 +\-()]{6,30}$")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# --------------------------------------------------------------------- auth
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str


# ------------------------------------------------------------------- intake
class IntakeRequestIn(BaseModel):
    """Public intake form (CRM_SPEC §8.1 + Q-3/Q-6/Q-11). Also used by the
    admin "new request" action (Q-8), where the spam fields are ignored."""

    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    vehicle_make: str = Field(min_length=1, max_length=100)
    vehicle_model: str = Field(min_length=1, max_length=100)
    vehicle_year: int
    trim: str | None = Field(default=None, max_length=100)
    vehicle_condition: Literal["new", "used", "either"]
    preferred_colour: str | None = Field(default=None, max_length=50)
    needed_by: date | None = None
    required_features: str | None = Field(default=None, max_length=2000)
    budget: float | None = Field(default=None, gt=0, le=10_000_000)
    budget_currency: str | None = Field(default=None, max_length=3)
    other_requirements: str | None = Field(default=None, max_length=2000)
    consent: bool
    # Spam protection (§8.3) --- hidden fields
    company_website: str | None = Field(default=None, max_length=200)
    form_token: str | None = Field(default=None, max_length=200)

    @field_validator("full_name", "vehicle_make", "vehicle_model", mode="before")
    @classmethod
    def _strip_required(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("phone", "trim", "preferred_colour", "required_features",
                     "other_requirements", "budget_currency", mode="before")
    @classmethod
    def _strip_optional(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is not None and not _PHONE_RE.match(v):
            raise ValueError("Phone may only contain digits, spaces, +, -, ( and ) (6-30 characters)")
        return v

    @field_validator("vehicle_year")
    @classmethod
    def _year(cls, v):
        max_year = date.today().year + 1
        if not 1900 <= v <= max_year:
            raise ValueError(f"Year must be between 1900 and {max_year}")
        return v

    @field_validator("needed_by")
    @classmethod
    def _needed_by(cls, v):
        if v is not None and v < date.today():
            raise ValueError("'Needed by' must be today or later")
        return v

    @field_validator("consent")
    @classmethod
    def _consent(cls, v):
        if v is not True:
            raise ValueError("Please agree to be contacted about this request")
        return v

    @model_validator(mode="after")
    def _budget_currency(self):
        if self.budget is not None:
            supported = get_settings().supported_currencies
            if not self.budget_currency:
                raise ValueError("Choose the budget currency")
            self.budget_currency = self.budget_currency.upper()
            if self.budget_currency not in supported:
                raise ValueError(f"Budget currency must be one of {', '.join(sorted(supported))}")
        else:
            self.budget_currency = None
        return self


class IntakeAccepted(BaseModel):
    reference: str


class FormTokenOut(BaseModel):
    token: str


# ----------------------------------------------------------------- contacts
class ContactIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=5000)


class ContactPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=5000)


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    full_name: str
    email: str
    phone: str | None
    source: str
    notes: str | None
    created_at: datetime
    updated_at: datetime
    request_count: int = 0


# ------------------------------------------------------------------ dealers
class DealerIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sales_email: EmailStr
    contact_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)
    makes: list[str] | None = None
    notes: str | None = Field(default=None, max_length=5000)


class DealerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    sales_email: EmailStr | None = None
    contact_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)
    makes: list[str] | None = None
    notes: str | None = Field(default=None, max_length=5000)


class DealerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    sales_email: str
    contact_name: str | None
    phone: str | None
    address: str | None
    status: str
    makes: list[str] | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


# ----------------------------------------------------------------- requests
class RequestSummary(BaseModel):
    request_id: str
    contact_id: str
    customer_name: str
    vehicle: str
    status: str
    source: str
    created_at: datetime
    deadline: datetime | None
    reply_count: int = 0
    best_price: float | None = None
    best_currency: str | None = None
    review_reason: str | None = None


class BoardColumn(BaseModel):
    key: str
    title: str
    stages: list[str]
    count: int
    cards: list[RequestSummary]


class OutboundEmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    dealer_id: str | None
    kind: str
    to_email: str
    subject: str
    body: str
    status: str
    error: str | None
    sent_at: datetime | None
    created_at: datetime


class ReplyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    dealer_id: str | None
    sender_email: str
    subject: str | None
    received_at: datetime
    clean_text: str
    had_pdf: bool
    is_late: bool
    status: str
    error: str | None


class QuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    request_id: str
    reply_id: str | None
    dealer_id: str | None
    dealer_name: str
    dealer_email: str
    vehicle: str
    price: float | None
    currency: str | None
    normalized_price: float | None
    normalized_currency: str | None
    additional_fees: float | None
    delivery_time: str | None
    availability: str | None
    needs_review: bool
    review_reason: str | None
    status: str
    invalid_reason: str | None
    review_state: str
    review_note: str | None
    received_at: datetime | None


class RequestDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    request_id: str
    contact_id: str
    customer_name: str
    customer_email: str
    customer_phone: str | None
    vehicle: str
    vehicle_make: str
    vehicle_model: str
    vehicle_year: int
    trim: str | None
    vehicle_condition: str
    preferred_colour: str | None
    needed_by: date | None
    required_features: str | None
    budget: float | None
    budget_currency: str | None
    other_requirements: str | None
    source: str
    status: str
    review_reason: str | None
    created_at: datetime
    outreach_sent_at: datetime | None
    deadline: datetime | None
    closed_at: datetime | None
    winner_quote_id: int | None
    winner_dealer_id: str | None
    winner_dealer_email: str | None
    allowed_actions: list[str] = []
    outbound_emails: list[OutboundEmailOut] = []
    replies: list[ReplyOut] = []
    quotes: list[QuoteOut] = []


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    occurred_at: datetime
    event_type: str
    actor_type: str
    actor_admin_id: str | None
    summary: str
    request_id: str | None
    contact_id: str | None
    dealer_id: str | None
    quote_id: int | None
    data: dict | None


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class QuoteReviewIn(BaseModel):
    action: Literal["approve", "reject"]
    corrections: dict | None = None
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("corrections")
    @classmethod
    def _corrections(cls, v):
        if not v:
            return None
        allowed = {"price", "currency", "vehicle", "delivery_time", "availability", "additional_fees"}
        unknown = set(v) - allowed
        if unknown:
            raise ValueError(f"Cannot correct: {', '.join(sorted(unknown))}")
        if "price" in v and v["price"] is not None and float(v["price"]) <= 0:
            raise ValueError("price must be > 0")
        return v


class ResolveIn(BaseModel):
    action: Literal["pick_winner", "close_no_winner"]
    quote_id: int | None = None
    note: str | None = Field(default=None, max_length=2000)


class CancelIn(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class ReviewQuoteOut(QuoteOut):
    """A quote waiting for manual review, with the context the reviewer needs."""
    request_vehicle: str = ""
    reply_text: str | None = None


class ReviewQueue(BaseModel):
    requests: list[RequestSummary]
    quotes: list[ReviewQuoteOut]


class Stats(BaseModel):
    by_stage: dict[str, int]
    open_requests: int
    needs_review: int
    pending_quote_reviews: int
    replies_last_24h: int
