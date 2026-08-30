"""
Orchestrates Stage 6-21 once a dealer reply arrives: clean -> extract
(AI) -> validate -> store -> (after the window closes) normalize
currency -> select winner -> HubSpot lookup -> Mailgun notification.
"""
from __future__ import annotations

from app.business.winner import NoValidQuotesError, TieError, filter_valid_quotes, select_winner
from app.schemas.dealer_quote import Dealer, DealerQuote
from app.services.currency_service import normalize_price
from app.services.email_service import process_dealer_reply
from app.services.hubspot_service import HubSpotService
from app.services.mailgun_service import MailgunService
from app.services.openai_service import OpenAIService, QuoteExtractionError
from app.store import QuoteRequestRecord, store
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)


async def handle_dealer_reply(raw_email: bytes, request_id: str) -> None:
    """Stage 6-16: process one inbound dealer reply end-to-end up to
    validated storage. Does NOT select a winner --- that only happens
    after the 24-hour window closes (see evaluate_request / jobs/quote_window.py).

    Never silently drops a reply (guide Section 33): if the model's
    output fails schema validation entirely, we still store a
    needs_review quote built from what we verified ourselves (the
    envelope sender) so a human can follow up, instead of losing the
    dealer's message.
    """
    record = store.get_request(request_id)
    if record is None:
        log_event(logger, stage="DEALER_REPLY", status="UNKNOWN_REQUEST", request_id=request_id)
        return

    processed = process_dealer_reply(raw_email)
    openai_service = OpenAIService()

    try:
        quote = await openai_service.extract_quote(processed.clean_text)
        # The extraction prompt does not know the sender address; trust
        # the verified envelope sender over anything the model returned.
        quote.dealer_email = processed.sender_email  # type: ignore[assignment]
    except QuoteExtractionError as exc:
        quote = DealerQuote(
            dealer_name=processed.sender_email.split("@", 1)[0],
            dealer_email=processed.sender_email,
            vehicle=record.vehicle,
            needs_review=True,
            review_reason=f"AI extraction failed schema validation: {exc}",
        )
        log_event(
            logger, stage="DEALER_REPLY", status="EXTRACTION_FAILED_ROUTED_TO_REVIEW",
            request_id=request_id, detail=str(exc),
        )

    added = store.add_quote(request_id, quote, processed.message_id)
    log_event(
        logger,
        stage="DEALER_REPLY",
        status="STORED" if added else "DUPLICATE",
        request_id=request_id,
        message_id=processed.message_id,
    )


async def evaluate_request(record: QuoteRequestRecord) -> None:
    """Stage 17-21: run once the 24-hour window has closed for this
    request (called from the background job, not from a webhook)."""
    settings = get_settings()
    hubspot = HubSpotService()
    mailgun = MailgunService()

    allowed_dealers: list[Dealer] = await hubspot.get_active_dealers()

    valid_quotes = filter_valid_quotes(
        record.quotes,
        supported_currencies=settings.supported_currencies,
        allowed_dealers=allowed_dealers,
    )

    quotes_with_normalized_price: list[tuple[DealerQuote, float]] = []
    for quote in valid_quotes:
        normalized = await normalize_price(quote.price, quote.currency)  # type: ignore[arg-type]
        quotes_with_normalized_price.append((quote, normalized))

    try:
        winner = select_winner(quotes_with_normalized_price)
    except NoValidQuotesError:
        record.status = "NO_VALID_QUOTES"
        log_event(logger, stage="WINNER_SELECTION", status="NO_VALID_QUOTES", request_id=record.request_id)
        return
    except TieError as exc:
        record.status = "TIE_NEEDS_MANUAL_REVIEW"
        log_event(logger, stage="WINNER_SELECTION", status="TIE", request_id=record.request_id, detail=str(exc))
        return

    record.winner = winner
    record.status = "WINNER_SELECTED"
    log_event(logger, stage="WINNER_SELECTION", status="SUCCESS", request_id=record.request_id)

    # Stage 20: confirm the winning dealer's CRM record before notifying.
    dealer_record = await hubspot.find_dealer_by_email(winner.dealer_email)
    dealer_name = dealer_record.name if dealer_record else winner.dealer_name

    await mailgun.send_winner_notification(
        dealer_email=winner.dealer_email,
        dealer_name=dealer_name,
        customer_name=record.customer_name,
        customer_email=record.customer_email,
        vehicle=record.vehicle,
        request_id=record.request_id,
    )
    record.status = "NOTIFIED"
    log_event(logger, stage="WINNER_NOTIFICATION", status="SUCCESS", request_id=record.request_id)
