"""
Public intake (CRM_SPEC.md §6.4, §8) --- replaces the HubSpot form
(guide Stage 1) and HubSpot webhook (Stage 2).

Spam protection (§8.3): hidden honeypot field + signed form-render
timestamp (too fast = bot) + in-house per-IP rate limit. Spam is
answered with a normal-looking 202 and nothing is created.
"""
from __future__ import annotations

import hashlib
import hmac
import time
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip
from app.db import get_db
from app.schemas.crm import FormTokenOut, IntakeAccepted, IntakeRequestIn
from app.services import crm_service, rate_limit
from app.services.outreach_service import run_outreach
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

router = APIRouter(prefix="/api/public", tags=["public"])
logger = get_logger(__name__)

_TOKEN_MAX_AGE_SECONDS = 24 * 3600


def _sign(timestamp: str) -> str:
    key = get_settings().app_secret_key.encode()
    return hmac.new(key, f"intake:{timestamp}".encode(), hashlib.sha256).hexdigest()[:32]


def issue_form_token(now: float | None = None) -> str:
    ts = str(int(now if now is not None else time.time()))
    return f"{ts}.{_sign(ts)}"


def form_token_ok(token: str | None, now: float | None = None) -> bool:
    if not token or "." not in token:
        return False
    ts, sig = token.split(".", 1)
    if not ts.isdigit() or not hmac.compare_digest(sig, _sign(ts)):
        return False
    age = (now if now is not None else time.time()) - int(ts)
    return get_settings().intake_min_fill_seconds <= age <= _TOKEN_MAX_AGE_SECONDS


def _fake_reference() -> str:
    return f"REQ-{uuid.uuid4().hex[:12].upper()}"


@router.get("/form-token", response_model=FormTokenOut)
async def form_token():
    """web/ fetches this when it renders the intake form."""
    return FormTokenOut(token=issue_form_token())


@router.post("/quote-requests", response_model=IntakeAccepted, status_code=202)
async def submit_quote_request(body: IntakeRequestIn, request: Request, background_tasks: BackgroundTasks,
                               session: AsyncSession = Depends(get_db)):
    settings = get_settings()
    ip = client_ip(request)
    allowed = await rate_limit.hit(session, f"intake:ip:{ip}", settings.intake_rate_limit)
    await session.commit()
    if not allowed:
        log_event(logger, stage="INTAKE", status="RATE_LIMITED")
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many requests from this connection. Please try again later.")

    if body.company_website or not form_token_ok(body.form_token):
        log_event(logger, stage="INTAKE", status="INTAKE_SPAM_REJECTED")
        return IntakeAccepted(reference=_fake_reference())

    quote_request = await crm_service.create_quote_request(
        session,
        full_name=body.full_name, email=body.email, phone=body.phone,
        vehicle_make=body.vehicle_make, vehicle_model=body.vehicle_model,
        vehicle_year=body.vehicle_year, trim=body.trim,
        vehicle_condition=body.vehicle_condition, preferred_colour=body.preferred_colour,
        needed_by=body.needed_by, required_features=body.required_features,
        budget=body.budget, budget_currency=body.budget_currency,
        other_requirements=body.other_requirements, consent=body.consent,
        source="intake_form",
    )
    await session.commit()
    background_tasks.add_task(run_outreach, quote_request.request_id)
    log_event(logger, stage="INTAKE", status="RECEIVED", request_id=quote_request.request_id)
    return IntakeAccepted(reference=quote_request.request_id)
