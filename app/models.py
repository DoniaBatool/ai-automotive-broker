"""
ORM tables (guide Section 49's suggested entities: quote_requests,
dealer_quotes --- dealers/dealer_replies are folded in since HubSpot
stays the source of truth for dealers, and app/parsers already produce
clean text rather than storing raw replies).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class QuoteRequestORM(Base):
    __tablename__ = "quote_requests"

    request_id: Mapped[str] = mapped_column(primary_key=True)
    customer_name: Mapped[str]
    customer_email: Mapped[str]
    vehicle: Mapped[str]
    created_at: Mapped[datetime]
    deadline: Mapped[datetime]
    status: Mapped[str] = mapped_column(default="NEW")  # guide Section 32
    winner_dealer_email: Mapped[str | None] = mapped_column(default=None)

    quotes: Mapped[list["DealerQuoteORM"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )


class DealerQuoteORM(Base):
    __tablename__ = "dealer_quotes"
    # Guide Stage 16.4: duplicate detection keyed on Message-ID + request
    # identity --- enforced here at the DB level too (belt-and-suspenders
    # alongside the application-level check in app/repository.py).
    __table_args__ = (
        UniqueConstraint("request_id", "message_id", name="uq_request_message"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("quote_requests.request_id"))
    message_id: Mapped[str | None]
    received_at: Mapped[datetime | None] = mapped_column(default=None)

    dealer_name: Mapped[str]
    dealer_email: Mapped[str]
    vehicle: Mapped[str]
    price: Mapped[float | None] = mapped_column(default=None)
    currency: Mapped[str | None] = mapped_column(default=None)
    delivery_time: Mapped[str | None] = mapped_column(default=None)
    availability: Mapped[str | None] = mapped_column(default=None)
    additional_fees: Mapped[float | None] = mapped_column(default=None)
    needs_review: Mapped[bool] = mapped_column(default=False)
    review_reason: Mapped[str | None] = mapped_column(Text, default=None)

    request: Mapped["QuoteRequestORM"] = relationship(back_populates="quotes")
