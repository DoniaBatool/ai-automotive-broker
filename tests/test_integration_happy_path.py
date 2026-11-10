"""
Exercises the real pipeline end to end --- public intake (P3) -> Stage
3-5 outreach from the CRM dealers table (P4) -> Stage 6-16 replies ->
Stage 17-21 evaluation, CRM lookup and notification --- with only the
external services (SendGrid, OpenAI) mocked. (Was HubSpot-mocked; now
uses CRM fixtures.)
"""
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from app.services.outreach_service import add_signature
from app.db import get_session, utcnow
from app.jobs.quote_window import check_deadlines
from app.models import ActivityEvent, DealerQuote, OutboundEmail, QuoteRequest
from app.schemas.dealer_quote import DealerQuote as DealerQuoteSchema
from app.services.quote_service import handle_dealer_reply
from tests.helpers import add_dealer, raw_email

INTAKE = {
    "full_name": "John Doe", "email": "john@example.com", "phone": "+44 7700 900000",
    "vehicle_make": "Toyota", "vehicle_model": "Corolla", "vehicle_year": 2023,
    "vehicle_condition": "new", "preferred_colour": "White", "consent": True,
    "company_website": "", "form_token": None,
}


async def test_full_pipeline_picks_the_lowest_valid_quote(configured_env, client):
    await add_dealer("ABC Motors", "sales@abc.com")
    await add_dealer("XYZ Cars", "quotes@xyz.com")

    token = (await client.get("/api/public/form-token")).json()["token"]
    with patch("app.services.outreach_service.OpenAIService.generate_dealer_email",
               new=AsyncMock(return_value="Hello {{dealer_name}}, please send your best quote.")), \
         patch("app.services.outreach_service.SendGridService.send_email",
               new=AsyncMock(side_effect=["sg-1", "sg-2"])) as send:
        response = await client.post("/api/public/quote-requests", json={**INTAKE, "form_token": token})
        assert response.status_code == 202, response.text
        request_id = response.json()["reference"]
        # Personalised in Python, one AI draft for both dealers
        bodies = sorted(call.kwargs["text"] for call in send.await_args_list)
        # ... then the fixed (non-AI) signature is appended to each email.
        assert bodies == [add_signature("Hello ABC Motors, please send your best quote."),
                          add_signature("Hello XYZ Cars, please send your best quote.")]
        assert all(b.count("Please reply to this email with your quote.") == 1 for b in bodies)

    # Higher-priced quote arrives first --- winner is by price, not order.
    replies = [
        ("sales@abc.com", DealerQuoteSchema(dealer_name="ABC Motors", dealer_email="sales@abc.com",
                                            vehicle="Toyota Corolla 2023", price=21500, currency="USD")),
        ("quotes@xyz.com", DealerQuoteSchema(dealer_name="XYZ Cars", dealer_email="quotes@xyz.com",
                                             vehicle="Toyota Corolla 2023", price=21200, currency="USD")),
    ]
    with patch("app.services.quote_service.OpenAIService.extract_quote",
               new=AsyncMock(side_effect=[q for _, q in replies])):
        for i, (sender, quote) in enumerate(replies):
            await handle_dealer_reply(raw_email(sender, f"msg-{i}@dealer.com", f"{int(quote.price)} USD"), request_id)

    # Close the window and let the 24-hour job evaluate.
    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        r.deadline = utcnow() - timedelta(minutes=1)
        await s.commit()
    with patch("app.services.quote_service.SendGridService.send_winner_notification",
               new=AsyncMock(return_value="sg-final")) as notify:
        await check_deadlines()
        notify.assert_awaited_once()
        assert notify.await_args.kwargs["dealer_email"] == "quotes@xyz.com"

    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        statuses = {q.dealer_email: q.status for q in (await s.execute(
            select(DealerQuote).where(DealerQuote.request_id == request_id))).scalars()}
        events = [e.event_type for e in (await s.execute(
            select(ActivityEvent).where(ActivityEvent.request_id == request_id).order_by(ActivityEvent.id))).scalars()]
        outbound = (await s.execute(select(OutboundEmail).where(OutboundEmail.request_id == request_id))).scalars().all()

    assert r.status == "NOTIFIED"
    assert r.winner_dealer_email == "quotes@xyz.com"
    assert r.winner_dealer_id is not None
    assert statuses == {"quotes@xyz.com": "WINNER", "sales@abc.com": "NOT_WINNER"}
    assert sorted(o.kind for o in outbound) == ["OUTREACH", "OUTREACH", "WINNER_NOTIFICATION"]
    for expected in ("REQUEST_CREATED", "DEALERS_MATCHED", "OUTREACH_DRAFTED", "OUTREACH_SENT",
                     "REPLY_RECEIVED", "QUOTE_EXTRACTED", "WINDOW_CLOSED", "QUOTE_VALIDATED",
                     "WINNER_SELECTED", "DEALER_LOOKUP_OK", "WINNER_NOTIFIED"):
        assert expected in events, expected
    stage_path = [e for e in events if e == "STAGE_CHANGED"]
    assert len(stage_path) == 6  # NEW>OUTREACH_SENT>COLLECTING>WINDOW_CLOSED>EVALUATING>WINNER_SELECTED>NOTIFIED
