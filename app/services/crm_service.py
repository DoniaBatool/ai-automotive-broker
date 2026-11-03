"""
CRM data access used by the pipeline --- replaces hubspot_service.py
(guide Stage 3 dealer pull, Stage 20 dealer lookup, Stage 1-2 intake;
CRM_SPEC.md §3, §6.4).

Dealers are never hard-coded: the `dealers` table is the editable
source of truth.
"""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.models import Contact, Dealer as DealerORM, QuoteRequest
from app.schemas.customer_request import CustomerRequest
from app.schemas.dealer_quote import Dealer
from app.services.timeline import record_event


def _to_schema(orm: DealerORM) -> Dealer:
    return Dealer(id=orm.id, name=orm.name, email=orm.sales_email, status=orm.status)


async def get_active_dealers(session: AsyncSession) -> list[Dealer]:
    """Stage 3. Matching rule (Q-4, approved 2026-10-26): ALL active
    dealers get the outreach; `dealers.makes` is stored but not used."""
    result = await session.execute(
        select(DealerORM).where(DealerORM.status == "active").order_by(DealerORM.name)
    )
    return [_to_schema(d) for d in result.scalars().all()]


async def find_dealer_by_email(session: AsyncSession, email: str) -> DealerORM | None:
    """Stage 20 (and reply identity, §29): case-insensitive match on the
    dealer's sales email."""
    result = await session.execute(
        select(DealerORM).where(func.lower(DealerORM.sales_email) == email.strip().lower())
    )
    return result.scalars().first()


def new_request_id() -> str:
    # Guide §30 example format REQ-2026-000123; a random suffix avoids a
    # DB counter and is safe to put in the reply+<id>@ address.
    return f"REQ-{uuid.uuid4().hex[:12].upper()}"


def vehicle_label(make: str, model: str, year: int, trim: str | None = None) -> str:
    parts = [make.strip(), model.strip()]
    if trim:
        parts.append(trim.strip())
    parts.append(str(year))
    return " ".join(p for p in parts if p)


async def upsert_contact(
    session: AsyncSession,
    *,
    full_name: str,
    email: str,
    phone: str | None,
    source: str,
    actor_type: str,
    actor_admin_id: str | None = None,
) -> Contact:
    """Find the contact by email or create it. Q-5 (approved): an
    existing contact is NOT overwritten; differing name/phone is flagged
    on the timeline (CONTACT_DETAILS_DIFFER)."""
    email = email.strip().lower()
    result = await session.execute(select(Contact).where(Contact.email == email))
    contact = result.scalars().first()
    if contact is None:
        contact = Contact(full_name=full_name.strip(), email=email, phone=phone, source=source)
        session.add(contact)
        await session.flush()
        record_event(
            session, "CONTACT_CREATED", f"Contact created: {contact.full_name}",
            actor_type=actor_type, actor_admin_id=actor_admin_id, contact_id=contact.id,
            data={"source": source},
        )
        return contact

    differences = {}
    if full_name.strip() and full_name.strip() != contact.full_name:
        differences["full_name"] = {"stored": contact.full_name, "submitted": full_name.strip()}
    if phone and phone != contact.phone:
        differences["phone"] = {"stored": contact.phone, "submitted": phone}
    if differences:
        record_event(
            session, "CONTACT_DETAILS_DIFFER",
            "New submission has different contact details (kept the stored ones)",
            actor_type="system", contact_id=contact.id, data=differences,
        )
    return contact


async def create_quote_request(
    session: AsyncSession,
    *,
    full_name: str,
    email: str,
    phone: str | None,
    vehicle_make: str,
    vehicle_model: str,
    vehicle_year: int,
    trim: str | None,
    vehicle_condition: str,
    preferred_colour: str | None,
    needed_by: date | None,
    required_features: str | None,
    budget: float | None,
    budget_currency: str | None,
    other_requirements: str | None,
    consent: bool,
    source: str,
    actor_admin_id: str | None = None,
) -> QuoteRequest:
    """Shared by the public intake endpoint and the admin "new request"
    action (Q-8). Creates/links the contact and the request (stage NEW)
    and records the timeline events. Caller commits, then schedules
    outreach (app.services.outreach_service.run_outreach)."""
    actor_type = "admin" if source == "admin" else "customer"
    contact = await upsert_contact(
        session, full_name=full_name, email=email, phone=phone, source=source,
        actor_type=actor_type, actor_admin_id=actor_admin_id,
    )
    request = QuoteRequest(
        request_id=new_request_id(),
        contact_id=contact.id,
        customer_name=full_name.strip(),
        customer_email=email.strip().lower(),
        customer_phone=phone,
        vehicle_make=vehicle_make.strip(),
        vehicle_model=vehicle_model.strip(),
        vehicle_year=vehicle_year,
        trim=trim,
        vehicle_condition=vehicle_condition,
        preferred_colour=preferred_colour,
        needed_by=needed_by,
        required_features=required_features,
        budget=budget,
        budget_currency=budget_currency if budget is not None else None,
        other_requirements=other_requirements,
        consent_given_at=utcnow() if consent else None,
        vehicle=vehicle_label(vehicle_make, vehicle_model, vehicle_year, trim),
        source=source,
        status="NEW",
    )
    session.add(request)
    await session.flush()
    record_event(
        session, "REQUEST_CREATED", f"Request created for {request.vehicle}",
        actor_type=actor_type, actor_admin_id=actor_admin_id,
        request_id=request.request_id, contact_id=contact.id,
        data={"source": source},
    )
    return request


def customer_request_from(request: QuoteRequest) -> CustomerRequest:
    """The AI outreach draft's input, built from the stored request."""
    return CustomerRequest(
        customer_id=request.contact_id,
        customer_name=request.customer_name,
        customer_email=request.customer_email,
        customer_phone=request.customer_phone,
        vehicle_make=request.vehicle_make,
        vehicle_model=request.vehicle_model,
        year=request.vehicle_year,
        trim=request.trim,
        vehicle_condition=request.vehicle_condition,
        preferred_colour=request.preferred_colour,
        needed_by=request.needed_by,
        required_features=request.required_features,
        budget=request.budget,
        budget_currency=request.budget_currency,
        requirements=request.other_requirements,
    )
