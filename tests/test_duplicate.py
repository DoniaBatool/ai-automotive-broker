"""Guide Stage 16.4: duplicates are keyed on Message-ID per request, not
"every second email from a dealer is a duplicate". (Rewritten for the
CRM: replies now live in dealer_replies; was repository.add_quote.)"""
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select

from app.db import get_session
from app.models import ActivityEvent, DealerQuote, DealerReply
from app.schemas.dealer_quote import DealerQuote as DealerQuoteSchema
from app.services.quote_service import handle_dealer_reply
from tests.helpers import add_dealer, open_window_request, raw_email


def _quote():
    return DealerQuoteSchema(dealer_name="ABC Motors", dealer_email="sales@abc.com",
                             vehicle="Toyota Corolla GLI 2023", price=21500, currency="USD")


async def _counts(request_id):
    async with get_session() as s:
        replies = await s.scalar(select(func.count()).where(DealerReply.request_id == request_id))
        quotes = await s.scalar(select(func.count()).where(DealerQuote.request_id == request_id))
        dup_events = await s.scalar(select(func.count()).where(
            ActivityEvent.request_id == request_id, ActivityEvent.event_type == "REPLY_DUPLICATE"))
    return replies, quotes, dup_events


async def test_duplicate_message_id_is_rejected(configured_env):
    await add_dealer("ABC Motors", "sales@abc.com")
    request_id = await open_window_request()
    email = raw_email("ABC Motors <sales@abc.com>", "msg-1@abc.com", "Best price 21500 USD")
    with patch("app.services.quote_service.OpenAIService.extract_quote",
               new=AsyncMock(side_effect=lambda *_: _quote())):
        await handle_dealer_reply(email, request_id)
        await handle_dealer_reply(email, request_id)

    assert await _counts(request_id) == (1, 1, 1)


async def test_legitimate_second_message_from_same_dealer_is_kept(configured_env):
    await add_dealer("ABC Motors", "sales@abc.com")
    request_id = await open_window_request()
    with patch("app.services.quote_service.OpenAIService.extract_quote",
               new=AsyncMock(side_effect=lambda *_: _quote())):
        await handle_dealer_reply(raw_email("sales@abc.com", "msg-1@abc.com", "21500 USD"), request_id)
        await handle_dealer_reply(raw_email("sales@abc.com", "msg-2@abc.com", "21400 USD"), request_id)

    assert await _counts(request_id) == (2, 2, 0)
