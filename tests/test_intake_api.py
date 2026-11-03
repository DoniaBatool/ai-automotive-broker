"""P3: public intake --- validation, spam protection, contact dedupe, outreach trigger."""
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import func, select

from app.api.public import form_token_ok, issue_form_token
from app.db import get_session
from app.models import ActivityEvent, Contact, QuoteRequest
from app.utils.config import get_settings

BASE = {
    "full_name": "Jane Example", "email": "Jane@Example.com", "phone": "+1 (555) 010-0000",
    "vehicle_make": "Honda", "vehicle_model": "Civic", "vehicle_year": 2024,
    "vehicle_condition": "used", "consent": True,
}


async def _post(client, **overrides):
    token = (await client.get("/api/public/form-token")).json()["token"]
    payload = {**BASE, "form_token": token, **overrides}
    with patch("app.api.public.run_outreach", new=AsyncMock()) as outreach:
        response = await client.post("/api/public/quote-requests", json=payload)
    return response, outreach


async def _count(model):
    async with get_session() as s:
        return await s.scalar(select(func.count()).select_from(model))


async def test_valid_submission_creates_contact_and_request_and_triggers_outreach(client):
    response, outreach = await _post(client, budget=25000, budget_currency="gbp",
                                     needed_by=(date.today() + timedelta(days=30)).isoformat(),
                                     preferred_colour="Blue")
    assert response.status_code == 202, response.text
    ref = response.json()["reference"]
    assert ref.startswith("REQ-")
    outreach.assert_called_once_with(ref)
    async with get_session() as s:
        r = await s.get(QuoteRequest, ref)
        contact = await s.get(Contact, r.contact_id)
    assert r.status == "NEW" and r.source == "intake_form"
    assert r.vehicle == "Honda Civic 2024"
    assert r.vehicle_condition == "used" and r.preferred_colour == "Blue"
    assert r.budget == 25000 and r.budget_currency == "GBP"
    assert r.consent_given_at is not None
    assert contact.email == "jane@example.com"


async def test_same_email_reuses_contact_and_flags_different_details(client):
    await _post(client)
    await _post(client, full_name="Jane Different", phone="+1 555 999 9999")
    assert await _count(Contact) == 1
    assert await _count(QuoteRequest) == 2
    async with get_session() as s:
        contact = (await s.execute(select(Contact))).scalars().one()
        flagged = await s.scalar(select(func.count()).where(ActivityEvent.event_type == "CONTACT_DETAILS_DIFFER"))
    assert contact.full_name == "Jane Example"  # Q-5: not overwritten
    assert flagged == 1


@pytest.mark.parametrize("override, field", [
    ({"email": "not-an-email"}, "email"),
    ({"vehicle_year": 1800}, "vehicle_year"),
    ({"vehicle_condition": "brand-new"}, "vehicle_condition"),
    ({"consent": False}, "consent"),
    ({"phone": "call me maybe"}, "phone"),
    ({"full_name": " "}, "full_name"),
    ({"budget": 20000}, None),  # budget without currency
    ({"budget": 20000, "budget_currency": "JPY"}, None),
    ({"budget": -5, "budget_currency": "USD"}, "budget"),
    ({"needed_by": (date.today() - timedelta(days=1)).isoformat()}, "needed_by"),
    ({"required_features": "x" * 2001}, "required_features"),
])
async def test_invalid_submissions_are_rejected(client, override, field):
    response, outreach = await _post(client, **override)
    assert response.status_code == 422, override
    if field:
        assert any(field in str(err["loc"]) for err in response.json()["detail"])
    outreach.assert_not_called()
    assert await _count(QuoteRequest) == 0


async def test_honeypot_submission_is_silently_dropped(client):
    response, outreach = await _post(client, company_website="http://spam.example.com")
    assert response.status_code == 202
    assert response.json()["reference"].startswith("REQ-")
    outreach.assert_not_called()
    assert await _count(QuoteRequest) == 0


async def test_missing_or_forged_token_is_silently_dropped(client):
    for token in (None, "123.abc", "garbage"):
        response, outreach = await _post(client, form_token=token)
        assert response.status_code == 202
    assert await _count(QuoteRequest) == 0


def test_form_token_rules(monkeypatch):
    monkeypatch.setenv("INTAKE_MIN_FILL_SECONDS", "3")
    get_settings.cache_clear()
    token = issue_form_token(now=1_000_000)
    assert not form_token_ok(token, now=1_000_001)  # too fast = bot
    assert form_token_ok(token, now=1_000_010)
    assert not form_token_ok(token, now=1_000_000 + 25 * 3600)  # expired
    ts, sig = token.split(".")
    assert not form_token_ok(f"{int(ts) - 100}.{sig}", now=1_000_010)  # tampered timestamp


async def test_intake_is_rate_limited(client, monkeypatch):
    monkeypatch.setenv("INTAKE_RATE_LIMIT", "2/minute")
    get_settings.cache_clear()
    codes = [(await _post(client))[0].status_code for _ in range(3)]
    assert codes == [202, 202, 429]
