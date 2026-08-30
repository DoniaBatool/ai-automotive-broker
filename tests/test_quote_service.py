from unittest.mock import AsyncMock, patch

from app.services.openai_service import QuoteExtractionError
from app.services.quote_service import handle_dealer_reply
from app.store import InMemoryStore
from app.utils.config import get_settings
import app.services.quote_service as quote_service_module


RAW_EMAIL = (
    b"From: ABC Motors <sales@abc.com>\r\n"
    b"Subject: Quote\r\n"
    b"Message-Id: <msg-1@abc.com>\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"\r\n"
    b"Best price is very competitive. Contact me to discuss."
)


async def test_extraction_failure_is_routed_to_manual_review_not_lost(monkeypatch):
    """Guide Section 33: an AI extraction failure must never silently
    drop the dealer's reply --- it must still land in the request's
    quote list, flagged needs_review, so a human can follow up."""
    # OpenAIService's constructor requires a key to build the client,
    # even though the real API is never called below (extract_quote is
    # mocked) --- mirrors the real requirement to set OPENAI_API_KEY.
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    get_settings.cache_clear()

    test_store = InMemoryStore()
    record = test_store.create_request(
        request_id="REQ-TEST", customer_name="John Doe", customer_email="john@example.com",
        vehicle="Toyota Corolla GLI 2023", window_hours=24,
    )

    try:
        with patch.object(quote_service_module, "store", test_store), \
             patch.object(
                 quote_service_module.OpenAIService, "extract_quote",
                 new=AsyncMock(side_effect=QuoteExtractionError("price: field required")),
             ):
            await handle_dealer_reply(RAW_EMAIL, "REQ-TEST")
    finally:
        get_settings.cache_clear()  # don't leak the dummy key into other tests

    assert len(record.quotes) == 1
    quote = record.quotes[0]
    assert quote.needs_review is True
    assert quote.dealer_email == "sales@abc.com"
    assert "price: field required" in quote.review_reason
