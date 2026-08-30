"""
Async, database-backed persistence for quote requests and dealer
quotes --- replaces the earlier in-memory store (guide Section 31/49).

Keeps the same QuoteRequestRecord shape the rest of the app already
uses (app/store.py) so callers barely change: swap `store.xxx(...)` for
`await repository.xxx(...)`.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import get_session
from app.models import DealerQuoteORM, QuoteRequestORM
from app.schemas.dealer_quote import DealerQuote
from app.store import QuoteRequestRecord


def _quote_orm_to_pydantic(orm: DealerQuoteORM) -> DealerQuote:
    return DealerQuote(
        dealer_name=orm.dealer_name,
        dealer_email=orm.dealer_email,
        vehicle=orm.vehicle,
        price=orm.price,
        currency=orm.currency,
        delivery_time=orm.delivery_time,
        availability=orm.availability,
        additional_fees=orm.additional_fees,
        needs_review=orm.needs_review,
        review_reason=orm.review_reason,
        received_at=orm.received_at,
    )


async def _load_record(session, orm: QuoteRequestORM) -> QuoteRequestRecord:
    quotes_result = await session.execute(
        select(DealerQuoteORM).where(DealerQuoteORM.request_id == orm.request_id)
    )
    record = QuoteRequestRecord(
        request_id=orm.request_id,
        customer_name=orm.customer_name,
        customer_email=orm.customer_email,
        vehicle=orm.vehicle,
        created_at=orm.created_at,
        deadline=orm.deadline,
        status=orm.status,
    )
    record.quotes = [_quote_orm_to_pydantic(q) for q in quotes_result.scalars().all()]
    return record


async def create_request(
    *, request_id: str, customer_name: str, customer_email: str, vehicle: str, window_hours: int,
) -> QuoteRequestRecord:
    now = datetime.now(timezone.utc)
    deadline = now + timedelta(hours=window_hours)

    async with get_session() as session:
        session.add(
            QuoteRequestORM(
                request_id=request_id, customer_name=customer_name, customer_email=customer_email,
                vehicle=vehicle, created_at=now, deadline=deadline, status="OUTREACH_SENT",
            )
        )
        await session.commit()

    return QuoteRequestRecord(
        request_id=request_id, customer_name=customer_name, customer_email=customer_email,
        vehicle=vehicle, created_at=now, deadline=deadline, status="OUTREACH_SENT",
    )


async def get_request(request_id: str) -> QuoteRequestRecord | None:
    async with get_session() as session:
        orm = await session.get(QuoteRequestORM, request_id)
        if orm is None:
            return None
        return await _load_record(session, orm)


async def add_quote(request_id: str, quote: DealerQuote, message_id: str | None) -> bool:
    """Returns False if this message_id was already recorded for this
    request (guide Stage 16.4 --- keyed on Message-ID, not just count).
    Enforced at the application level here (checked before insert) AND
    at the DB level (UniqueConstraint on models.DealerQuoteORM)."""
    async with get_session() as session:
        if message_id:
            existing = await session.execute(
                select(DealerQuoteORM).where(
                    DealerQuoteORM.request_id == request_id,
                    DealerQuoteORM.message_id == message_id,
                )
            )
            if existing.scalars().first() is not None:
                return False

        session.add(
            DealerQuoteORM(
                request_id=request_id,
                message_id=message_id,
                received_at=quote.received_at,
                dealer_name=quote.dealer_name,
                dealer_email=quote.dealer_email,
                vehicle=quote.vehicle,
                price=quote.price,
                currency=quote.currency,
                delivery_time=quote.delivery_time,
                availability=quote.availability,
                additional_fees=quote.additional_fees,
                needs_review=quote.needs_review,
                review_reason=quote.review_reason,
            )
        )
        await session.commit()
    return True


async def requests_past_deadline() -> list[QuoteRequestRecord]:
    now = datetime.now(timezone.utc)
    async with get_session() as session:
        result = await session.execute(
            select(QuoteRequestORM).where(
                QuoteRequestORM.status == "OUTREACH_SENT", QuoteRequestORM.deadline <= now
            )
        )
        return [await _load_record(session, orm) for orm in result.scalars().all()]


async def update_status(request_id: str, status: str, *, winner_dealer_email: str | None = None) -> None:
    async with get_session() as session:
        orm = await session.get(QuoteRequestORM, request_id)
        if orm is None:
            return
        orm.status = status
        if winner_dealer_email is not None:
            orm.winner_dealer_email = winner_dealer_email
        await session.commit()
