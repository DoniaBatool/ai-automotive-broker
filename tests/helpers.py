"""Shared test helpers --- clearly fake data only (example.com / Example Motors)."""
from __future__ import annotations

from app.db import get_session
from app.models import Dealer, QuoteRequest
from app.services import crm_service
from app.services.pipeline import Stage

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "correct-horse-battery-staple"


def raw_email(sender: str, msg_id: str, body: str, subject: str = "Re: Quote Request") -> bytes:
    return (
        f"From: {sender}\r\n"
        f"Subject: {subject}\r\n"
        f"Message-Id: <{msg_id}>\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        f"{body}"
    ).encode("utf-8")


async def add_dealer(name: str, email: str, status: str = "active") -> str:
    async with get_session() as session:
        dealer = Dealer(name=name, sales_email=email, status=status)
        session.add(dealer)
        await session.commit()
        return dealer.id


async def add_request(*, email: str = "john@example.com", name: str = "John Doe",
                      make: str = "Toyota", model: str = "Corolla", year: int = 2023,
                      stage: str | None = None, **overrides) -> str:
    """Creates contact + request (stage NEW). With `stage`, forces the
    stage directly for test setup only (not through transition_stage)."""
    async with get_session() as session:
        request = await crm_service.create_quote_request(
            session, full_name=name, email=email, phone=None, vehicle_make=make,
            vehicle_model=model, vehicle_year=year, trim=None, vehicle_condition="either",
            preferred_colour=None, needed_by=None, required_features=None, budget=None,
            budget_currency=None, other_requirements=None, consent=True, source="intake_form",
        )
        for key, value in overrides.items():
            setattr(request, key, value)
        if stage:
            setattr(request, "status", stage)  # test setup shortcut
        await session.commit()
        return request.request_id


async def get_request(request_id: str) -> QuoteRequest:
    async with get_session() as session:
        return await session.get(QuoteRequest, request_id)


async def open_window_request(**kwargs) -> str:
    """A request whose outreach went out and whose window is still open."""
    from datetime import timedelta

    from app.db import utcnow

    now = utcnow()
    return await add_request(stage=Stage.OUTREACH_SENT, outreach_sent_at=now,
                             deadline=now + timedelta(hours=24), **kwargs)
