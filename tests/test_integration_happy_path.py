"""
Exercises the real pipeline end to end --- Stage 3-5 (outreach) through
Stage 16-21 (extraction, storage, winner selection, notification) ---
with only the external services (HubSpot, Mailgun, OpenAI) mocked. This
is the test that would catch a wiring mistake between
app/api/webhooks.py, app/repository.py, and app/services/quote_service.py
that the narrower unit tests could each pass around.
"""
from unittest.mock import AsyncMock, patch

from app import repository
from app.api.webhooks import _run_outreach
from app.schemas.customer_request import CustomerRequest
from app.schemas.dealer_quote import Dealer, DealerQuote
from app.services.quote_service import evaluate_request, handle_dealer_reply
from app.utils.config import get_settings

DEALERS = [
    Dealer(id="1", hubspot_id="1", name="ABC Motors", email="sales@abc.com", status="active"),
    Dealer(id="2", hubspot_id="2", name="XYZ Cars", email="quotes@xyz.com", status="active"),
]

RAW_EMAIL_TEMPLATE = (
    b"From: {sender}\r\n"
    b"Subject: Re: Quote Request\r\n"
    b"Message-Id: <{msg_id}@dealer.com>\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"\r\n"
    b"Our best price is {price} USD."
)


async def test_full_pipeline_picks_the_lowest_valid_quote(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("HUBSPOT_ACCESS_TOKEN", "test-token")
    monkeypatch.setenv("MAILGUN_API_KEY", "test-key")
    monkeypatch.setenv("MAILGUN_DOMAIN", "mg.example.com")
    monkeypatch.setenv("MAILGUN_FROM_EMAIL", "broker@example.com")
    get_settings.cache_clear()

    customer_request = CustomerRequest(
        customer_id="cust-1", customer_name="John Doe", customer_email="john@example.com",
        vehicle_make="Toyota", vehicle_model="Corolla", year=2023,
    )

    # Ordered so the higher-priced quote (ABC Motors) is stored first and
    # the lower-priced one (XYZ Cars) second --- proves the winner is
    # picked by price, not by arrival order.
    replies = [
        ("sales@abc.com", DealerQuote(
            dealer_name="ABC Motors", dealer_email="sales@abc.com",
            vehicle="Toyota Corolla 2023", price=21500, currency="USD",
        )),
        ("quotes@xyz.com", DealerQuote(
            dealer_name="XYZ Cars", dealer_email="quotes@xyz.com",
            vehicle="Toyota Corolla 2023", price=21200, currency="USD",
        )),
    ]

    with patch("app.api.webhooks.HubSpotService") as MockHubSpot, \
         patch("app.api.webhooks.MailgunService") as MockOutreachMailgun, \
         patch("app.api.webhooks.OpenAIService") as MockOutreachOpenAI:
        MockHubSpot.return_value.get_active_dealers = AsyncMock(return_value=DEALERS)
        MockOutreachMailgun.return_value.broadcast_to_dealers = AsyncMock(return_value=["mg-id-1", "mg-id-2"])
        MockOutreachOpenAI.return_value.generate_dealer_email = AsyncMock(return_value="Please send your best quote.")

        request_id = "REQ-INTEGRATION-TEST"
        await _run_outreach(customer_request, request_id)

        MockOutreachMailgun.return_value.broadcast_to_dealers.assert_awaited_once()

    # Stage 6-16: two dealer replies arrive, in the order defined above.
    with patch(
        "app.services.quote_service.OpenAIService.extract_quote",
        new=AsyncMock(side_effect=[quote for _, quote in replies]),
    ):
        for i, (sender, quote) in enumerate(replies):
            raw = RAW_EMAIL_TEMPLATE.replace(b"{sender}", sender.encode()) \
                                     .replace(b"{msg_id}", f"msg-{i}".encode()) \
                                     .replace(b"{price}", str(int(quote.price)).encode())
            await handle_dealer_reply(raw, request_id)

    record = await repository.get_request(request_id)
    assert len(record.quotes) == 2

    # Stage 17-21: window closes, evaluate and notify the winner.
    with patch("app.services.quote_service.HubSpotService") as MockEvalHubSpot, \
         patch("app.services.quote_service.MailgunService") as MockEvalMailgun:
        MockEvalHubSpot.return_value.get_active_dealers = AsyncMock(return_value=DEALERS)
        MockEvalHubSpot.return_value.find_dealer_by_email = AsyncMock(
            return_value=Dealer(id="2", hubspot_id="2", name="XYZ Cars", email="quotes@xyz.com", status="active")
        )
        MockEvalMailgun.return_value.send_winner_notification = AsyncMock(return_value="mg-final-id")

        await evaluate_request(record)

        MockEvalMailgun.return_value.send_winner_notification.assert_awaited_once()
        call_kwargs = MockEvalMailgun.return_value.send_winner_notification.await_args.kwargs
        assert call_kwargs["dealer_email"] == "quotes@xyz.com"

    final_record = await repository.get_request(request_id)
    assert final_record.status == "NOTIFIED"
