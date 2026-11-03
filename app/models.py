"""
ORM tables for the custom CRM (CRM_SPEC.md §3) --- replaces HubSpot as
the system of record (guide §31 / §49, overridden by the custom CRM).

Portable across SQLite (dev/tests) and Postgres/Neon (deployment):
String ids (uuid4 text), JSON, UTCDateTime, Numeric(asdecimal=False).
Request stages live in `quote_requests.status` and are ONLY changed by
app.services.pipeline.transition_stage().
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime, utcnow


def new_id() -> str:
    return str(uuid.uuid4())


Money = Numeric(12, 2, asdecimal=False)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


# --------------------------------------------------------------------------
# Admin auth (CRM_SPEC §3.1, §3.2, §7)
# --------------------------------------------------------------------------
class AdminUser(TimestampMixin, Base):
    __tablename__ = "admin_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    admin_user_id: Mapped[str] = mapped_column(ForeignKey("admin_users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(300), default=None)

    admin_user: Mapped[AdminUser] = relationship()


class RateLimitHit(Base):
    """In-house rate limiter storage (CRM_SPEC §8.3, Q-2). One row per
    attempt; old rows are pruned on write."""

    __tablename__ = "rate_limit_hits"
    __table_args__ = (Index("ix_rate_limit_hits_key_created", "key", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


# --------------------------------------------------------------------------
# CRM core (CRM_SPEC §3.3 - §3.9)
# --------------------------------------------------------------------------
class Dealer(TimestampMixin, Base):
    __tablename__ = "dealers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    sales_email: Mapped[str] = mapped_column(String(320), unique=True)
    contact_name: Mapped[str | None] = mapped_column(String(200), default=None)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)
    address: Mapped[str | None] = mapped_column(String(500), default=None)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | inactive
    makes: Mapped[list | None] = mapped_column(JSON, default=None)  # not used for matching (Q-4)
    notes: Mapped[str | None] = mapped_column(Text, default=None)


class Contact(TimestampMixin, Base):
    __tablename__ = "contacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)
    source: Mapped[str] = mapped_column(String(20), default="intake_form")  # intake_form | admin
    notes: Mapped[str | None] = mapped_column(Text, default=None)

    requests: Mapped[list["QuoteRequest"]] = relationship(back_populates="contact")


class QuoteRequest(Base):
    __tablename__ = "quote_requests"

    request_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    contact_id: Mapped[str] = mapped_column(ForeignKey("contacts.id"), index=True)

    # Snapshot of what the customer submitted (guide Stage 1 + Q-3 additions)
    customer_name: Mapped[str] = mapped_column(String(200))
    customer_email: Mapped[str] = mapped_column(String(320))
    customer_phone: Mapped[str | None] = mapped_column(String(50), default=None)
    vehicle_make: Mapped[str] = mapped_column(String(100))
    vehicle_model: Mapped[str] = mapped_column(String(100))
    vehicle_year: Mapped[int] = mapped_column(Integer)
    trim: Mapped[str | None] = mapped_column(String(100), default=None)
    vehicle_condition: Mapped[str] = mapped_column(String(10), default="either")  # new | used | either
    preferred_colour: Mapped[str | None] = mapped_column(String(50), default=None)
    needed_by: Mapped[date | None] = mapped_column(Date, default=None)
    required_features: Mapped[str | None] = mapped_column(Text, default=None)
    budget: Mapped[float | None] = mapped_column(Money, default=None)
    budget_currency: Mapped[str | None] = mapped_column(String(3), default=None)
    other_requirements: Mapped[str | None] = mapped_column(Text, default=None)
    consent_given_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    vehicle: Mapped[str] = mapped_column(String(300))  # display string, e.g. "Toyota Corolla 2023"
    source: Mapped[str] = mapped_column(String(20), default="intake_form")

    # Pipeline
    status: Mapped[str] = mapped_column(String(30), default="NEW", index=True)
    review_reason: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
    outreach_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)

    # Result write-back (guide §1 step 16)
    winner_quote_id: Mapped[int | None] = mapped_column(
        ForeignKey("dealer_quotes.id", use_alter=True), default=None
    )
    winner_dealer_id: Mapped[str | None] = mapped_column(ForeignKey("dealers.id"), default=None)
    winner_dealer_email: Mapped[str | None] = mapped_column(String(320), default=None)

    contact: Mapped[Contact] = relationship(back_populates="requests")


class DealerReply(Base):
    __tablename__ = "dealer_replies"
    __table_args__ = (UniqueConstraint("request_id", "message_id", name="uq_reply_request_message"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("quote_requests.request_id"), index=True)
    dealer_id: Mapped[str | None] = mapped_column(ForeignKey("dealers.id"), default=None)
    message_id: Mapped[str | None] = mapped_column(String(998), default=None)
    sender_email: Mapped[str] = mapped_column(String(320))
    recipient: Mapped[str | None] = mapped_column(String(320), default=None)
    subject: Mapped[str | None] = mapped_column(String(998), default=None)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    clean_text: Mapped[str] = mapped_column(Text, default="")
    had_pdf: Mapped[bool] = mapped_column(Boolean, default=False)
    is_late: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="RECEIVED")  # RECEIVED|PARSING|EXTRACTED|DUPLICATE|ERROR
    error: Mapped[str | None] = mapped_column(Text, default=None)


class DealerQuote(Base):
    __tablename__ = "dealer_quotes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("quote_requests.request_id"), index=True)
    reply_id: Mapped[str | None] = mapped_column(ForeignKey("dealer_replies.id"), default=None)
    dealer_id: Mapped[str | None] = mapped_column(ForeignKey("dealers.id"), default=None)
    message_id: Mapped[str | None] = mapped_column(String(998), default=None)
    received_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)

    # Extracted by AI (guide Stage 12), re-validated by Python
    dealer_name: Mapped[str] = mapped_column(String(200))
    dealer_email: Mapped[str] = mapped_column(String(320))
    vehicle: Mapped[str] = mapped_column(String(300))
    price: Mapped[float | None] = mapped_column(Money, default=None)
    currency: Mapped[str | None] = mapped_column(String(3), default=None)
    delivery_time: Mapped[str | None] = mapped_column(String(200), default=None)
    availability: Mapped[str | None] = mapped_column(String(200), default=None)
    additional_fees: Mapped[float | None] = mapped_column(Money, default=None)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reason: Mapped[str | None] = mapped_column(Text, default=None)

    # Python-side results
    normalized_price: Mapped[float | None] = mapped_column(Money, default=None)
    normalized_currency: Mapped[str | None] = mapped_column(String(3), default=None)
    status: Mapped[str] = mapped_column(String(20), default="EXTRACTED")
    invalid_reason: Mapped[str | None] = mapped_column(Text, default=None)

    # Manual review (CRM_SPEC §6.3)
    review_state: Mapped[str] = mapped_column(String(10), default="none")  # none|pending|approved|rejected
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    review_note: Mapped[str | None] = mapped_column(Text, default=None)


class OutboundEmail(Base):
    __tablename__ = "outbound_emails"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("quote_requests.request_id"), index=True)
    dealer_id: Mapped[str | None] = mapped_column(ForeignKey("dealers.id"), default=None)
    kind: Mapped[str] = mapped_column(String(30))  # OUTREACH | WINNER_NOTIFICATION
    to_email: Mapped[str] = mapped_column(String(320))
    reply_to: Mapped[str | None] = mapped_column(String(320), default=None)
    subject: Mapped[str] = mapped_column(String(998))
    body: Mapped[str] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), default=None)
    status: Mapped[str] = mapped_column(String(10), default="QUEUED")  # QUEUED | SENT | FAILED
    error: Mapped[str | None] = mapped_column(Text, default=None)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ActivityEvent(Base):
    """The timeline (CRM_SPEC §3.9 / §4). Append-only; written only via
    app.services.timeline.record_event()."""

    __tablename__ = "activity_events"
    __table_args__ = (
        Index("ix_activity_events_request_time", "request_id", "occurred_at"),
        Index("ix_activity_events_contact_time", "contact_id", "occurred_at"),
        Index("ix_activity_events_dealer_time", "dealer_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    event_type: Mapped[str] = mapped_column(String(50))
    request_id: Mapped[str | None] = mapped_column(ForeignKey("quote_requests.request_id"), default=None)
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("contacts.id"), default=None)
    dealer_id: Mapped[str | None] = mapped_column(ForeignKey("dealers.id"), default=None)
    reply_id: Mapped[str | None] = mapped_column(ForeignKey("dealer_replies.id"), default=None)
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("dealer_quotes.id"), default=None)
    actor_type: Mapped[str] = mapped_column(String(10), default="system")  # system|ai|admin|customer|dealer
    actor_admin_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), default=None)
    summary: Mapped[str] = mapped_column(String(500))
    data: Mapped[dict | None] = mapped_column(JSON, default=None)
