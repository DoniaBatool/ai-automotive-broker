from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from app.db import get_session
from app.models import ActivityEvent, DealerQuote, DealerReply
from app.schemas.dealer_quote import DealerQuote as DealerQuoteSchema
from app.services.openai_service import QuoteExtractionError
from app.services.quote_service import handle_dealer_reply
from tests.helpers import add_dealer, open_window_request, raw_email

RAW_EMAIL = raw_email("ABC Motors <sales@abc.com>", "msg-1@abc.com",
                      "Best price is very competitive. Contact me to discuss.", subject="Quote")


async def test_extraction_failure_is_routed_to_manual_review_not_lost(configured_env):
    """Guide Section 33: an AI extraction failure must never silently
    drop the dealer's reply --- it must still be stored, flagged
    needs_review / pending review, and visible on the timeline."""
    await add_dealer("ABC Motors", "sales@abc.com")
    request_id = await open_window_request()

    with patch("app.services.quote_service.OpenAIService.extract_quote",
               new=AsyncMock(side_effect=QuoteExtractionError("price: field required"))):
        await handle_dealer_reply(RAW_EMAIL, request_id)

    async with get_session() as s:
        quotes = (await s.execute(select(DealerQuote).where(DealerQuote.request_id == request_id))).scalars().all()
        reply = (await s.execute(select(DealerReply).where(DealerReply.request_id == request_id))).scalars().one()
        events = {e.event_type for e in (await s.execute(
            select(ActivityEvent).where(ActivityEvent.request_id == request_id))).scalars()}

    assert len(quotes) == 1
    quote = quotes[0]
    assert quote.needs_review is True
    assert quote.review_state == "pending"
    assert quote.dealer_email == "sales@abc.com"
    assert "price: field required" in quote.review_reason
    assert quote.received_at is not None
    assert reply.clean_text  # the dealer's text is kept for the reviewer
    assert {"REPLY_RECEIVED", "QUOTE_EXTRACTION_FAILED", "QUOTE_NEEDS_REVIEW"} <= events


async def test_empty_dealer_name_from_ai_is_filled_from_dealers_table(configured_env):
    await add_dealer("ABC Motors", "sales@abc.com")
    request_id = await open_window_request()
    extracted = DealerQuoteSchema.model_construct(
        dealer_name="", dealer_email="sales@abc.com", vehicle="Corolla", price=None,
        currency=None, delivery_time=None, availability=None, additional_fees=None,
        received_at=None, needs_review=True, review_reason="No price given",
    )
    with patch("app.services.quote_service.OpenAIService.extract_quote",
               new=AsyncMock(return_value=extracted)):
        await handle_dealer_reply(RAW_EMAIL, request_id)
    async with get_session() as s:
        quote = (await s.execute(select(DealerQuote).where(DealerQuote.request_id == request_id))).scalars().one()
    assert quote.dealer_name == "ABC Motors"
