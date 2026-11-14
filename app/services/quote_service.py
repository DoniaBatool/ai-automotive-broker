"""
Stage 6-21 once a dealer reply arrives and after the 24-hour window:
clean -> extract (AI) -> store -> (window closed) validate -> normalize
currency -> select winner (Python) -> CRM dealer lookup -> fixed
SendGrid notification. Plus the admin manual-review actions
(CRM_SPEC.md §6.3).

AI only extracts. Python validates, compares and picks the winner. Every
step is written to the timeline; stages only move via transition_stage().
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.business.validation import is_allowed_dealer, is_structurally_valid, is_supported_currency
from app.business.winner import NoValidQuotesError, TieError, select_winner
from app.db import get_session, utcnow
from app.models import DealerQuote as DealerQuoteORM
from app.models import DealerReply, OutboundEmail, QuoteRequest
from app.schemas.dealer_quote import DealerQuote
from app.services import crm_service
from app.services.currency_service import BASE_CURRENCY, CurrencyConversionError, normalize_price
from app.services.email_service import process_dealer_reply
from app.services.openai_service import OpenAIService, QuoteExtractionError
from app.services.pipeline import Stage, transition_stage
from app.services.email_provider import get_email_service
from app.services.sendgrid_service import SendGridService  # noqa: F401  (kept: tests patch it)
from app.services.timeline import record_event
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

ACCEPTING_REPLIES = (Stage.OUTREACH_SENT, Stage.COLLECTING)


class ReviewActionError(Exception):
    """An admin review action that is not allowed in the current state."""


def quote_to_schema(q: DealerQuoteORM) -> DealerQuote:
    return DealerQuote(
        dealer_name=q.dealer_name, dealer_email=q.dealer_email, vehicle=q.vehicle,
        price=q.price, currency=q.currency, delivery_time=q.delivery_time,
        availability=q.availability, additional_fees=q.additional_fees,
        needs_review=q.needs_review, review_reason=q.review_reason, received_at=q.received_at,
    )


# ---------------------------------------------------------------------------
# Stage 6-16: one inbound reply
# ---------------------------------------------------------------------------
async def handle_dealer_reply(raw_email: bytes, request_id: str, *, recipient: str | None = None) -> None:
    """Process one inbound dealer reply up to a stored quote. Never
    silently drops a reply (guide §33): parse/extraction failures are
    stored and routed to manual review. Winner selection only happens
    after the window closes (evaluate_request)."""
    async with get_session() as session:
        request = await session.get(QuoteRequest, request_id)
        if request is None:
            log_event(logger, stage="DEALER_REPLY", status="UNKNOWN_REQUEST", request_id=request_id)
            return

        received_at = utcnow()
        try:
            processed = process_dealer_reply(raw_email)
        except Exception as exc:  # noqa: BLE001
            reply = DealerReply(
                request_id=request_id, sender_email="unknown", recipient=recipient,
                received_at=received_at, status="ERROR", error=f"Could not parse email: {exc}"[:500],
            )
            session.add(reply)
            await session.flush()
            record_event(
                session, "REPLY_PARSE_FAILED", "A reply arrived but could not be read",
                request_id=request_id, reply_id=reply.id, data={"error": str(exc)[:300]},
            )
            await session.commit()
            return

        sender = (processed.sender_email or "").strip().lower()

        # Stage 16.4 --- duplicate detection on Message-ID per request
        if processed.message_id:
            existing = await session.scalar(
                select(DealerReply.id).where(
                    DealerReply.request_id == request_id, DealerReply.message_id == processed.message_id
                )
            )
            if existing is not None:
                record_event(
                    session, "REPLY_DUPLICATE", f"Duplicate reply ignored from {sender}",
                    request_id=request_id, reply_id=existing, data={"message_id": processed.message_id},
                )
                await session.commit()
                log_event(logger, stage="DEALER_REPLY", status="DUPLICATE", request_id=request_id,
                          message_id=processed.message_id)
                return

        dealer = await crm_service.find_dealer_by_email(session, sender) if sender else None
        is_late = request.deadline is not None and received_at > request.deadline
        had_pdf = any(name.lower().endswith(".pdf") for name, _ in processed.attachments)

        reply = DealerReply(
            request_id=request_id, dealer_id=dealer.id if dealer else None,
            message_id=processed.message_id, sender_email=sender or "unknown", recipient=recipient,
            subject=processed.subject, received_at=received_at, clean_text=processed.clean_text,
            had_pdf=had_pdf, is_late=is_late, status="PARSING",
        )
        session.add(reply)
        await session.flush()

        who = dealer.name if dealer else sender
        record_event(
            session, "REPLY_RECEIVED", f"Reply received from {who}", actor_type="dealer",
            request_id=request_id, dealer_id=reply.dealer_id, reply_id=reply.id,
        )
        if dealer is None:
            record_event(
                session, "REPLY_FROM_UNKNOWN_SENDER", f"{sender} is not a known dealer",
                request_id=request_id, reply_id=reply.id,
            )
        if is_late:
            record_event(
                session, "REPLY_LATE", "Reply arrived after the 24-hour window (stored, not compared)",
                request_id=request_id, reply_id=reply.id, dealer_id=reply.dealer_id,
            )
        elif request.status == Stage.OUTREACH_SENT:
            await transition_stage(session, request, Stage.COLLECTING, reason="First dealer reply received")
        await session.commit()

        # Stage 11-14 --- AI extraction
        try:
            extracted = await OpenAIService().extract_quote(processed.clean_text)
            # Trust the verified envelope sender over anything the model returned.
            extracted.dealer_email = sender  # type: ignore[assignment]
            # The model may leave the name empty; the dealers table knows who this is.
            if dealer and not (extracted.dealer_name or "").strip():
                extracted.dealer_name = dealer.name
            extraction_error = None
        except (QuoteExtractionError, Exception) as exc:  # noqa: BLE001
            # model_construct: built from data we verified ourselves; skip
            # re-validation so an odd sender address can't lose the reply.
            extracted = DealerQuote.model_construct(
                dealer_name=dealer.name if dealer else (sender.split("@", 1)[0] or "unknown"),
                dealer_email=sender or "unknown",
                price=None, currency=None, delivery_time=None, availability=None,
                additional_fees=None, received_at=None,
                vehicle=request.vehicle,
                needs_review=True,
                review_reason=f"AI extraction failed: {exc}"[:500],
            )
            extraction_error = str(exc)

        quote = DealerQuoteORM(
            request_id=request_id, reply_id=reply.id, dealer_id=reply.dealer_id,
            message_id=processed.message_id, received_at=received_at,
            dealer_name=extracted.dealer_name, dealer_email=str(extracted.dealer_email),
            vehicle=extracted.vehicle, price=extracted.price, currency=extracted.currency,
            delivery_time=extracted.delivery_time, availability=extracted.availability,
            additional_fees=extracted.additional_fees, needs_review=extracted.needs_review,
            review_reason=extracted.review_reason,
            status="NEEDS_REVIEW" if extracted.needs_review else "EXTRACTED",
            review_state="pending" if extracted.needs_review else "none",
        )
        session.add(quote)
        reply.status = "ERROR" if extraction_error else "EXTRACTED"
        reply.error = extraction_error[:500] if extraction_error else None
        await session.flush()

        if extraction_error:
            record_event(
                session, "QUOTE_EXTRACTION_FAILED", "AI could not read a quote from this reply",
                request_id=request_id, reply_id=reply.id, quote_id=quote.id,
                data={"error": extraction_error[:300]},
            )
        else:
            price = f"{extracted.price:,.2f} {extracted.currency or ''}".strip() if extracted.price else "no price"
            record_event(
                session, "QUOTE_EXTRACTED", f"Quote extracted: {price}", actor_type="ai",
                request_id=request_id, reply_id=reply.id, quote_id=quote.id, dealer_id=quote.dealer_id,
            )
        if quote.needs_review:
            record_event(
                session, "QUOTE_NEEDS_REVIEW", f"Quote needs manual review: {quote.review_reason or ''}",
                request_id=request_id, reply_id=reply.id, quote_id=quote.id, dealer_id=quote.dealer_id,
            )
        await session.commit()
        log_event(logger, stage="DEALER_REPLY", status="STORED", request_id=request_id,
                  message_id=processed.message_id)


# ---------------------------------------------------------------------------
# Stage 16-21: evaluation after the window closes
# ---------------------------------------------------------------------------
async def _comparable_quotes(session: AsyncSession, request_id: str) -> list[DealerQuoteORM]:
    """Quotes from on-time replies only (late replies are stored, not compared)."""
    result = await session.execute(
        select(DealerQuoteORM)
        .outerjoin(DealerReply, DealerReply.id == DealerQuoteORM.reply_id)
        .where(DealerQuoteORM.request_id == request_id)
        .where((DealerReply.id.is_(None)) | (DealerReply.is_late.is_(False)))
        .order_by(DealerQuoteORM.id)
    )
    return list(result.scalars().all())


async def _validate_and_normalize(session: AsyncSession, request: QuoteRequest) -> tuple[list, int]:
    """Stage 16 + 17. Returns ([(orm_quote, schema_quote, normalized_price)], pending_review_count)."""
    settings = get_settings()
    allowed = await crm_service.get_active_dealers(session)
    comparable: list[tuple[DealerQuoteORM, DealerQuote, float]] = []
    pending = 0
    for q in await _comparable_quotes(session, request.request_id):
        if q.review_state == "pending":
            pending += 1
            continue
        if q.review_state == "rejected":
            q.status = "INVALID"
            q.invalid_reason = q.invalid_reason or "Rejected in manual review"
            continue
        schema = quote_to_schema(q)
        reason = None
        if not is_structurally_valid(schema):
            reason = "Missing or invalid price, currency or vehicle"
        elif not is_supported_currency(schema, settings.supported_currencies):
            reason = f"Currency {schema.currency} is not supported"
        elif not is_allowed_dealer(schema, allowed):
            reason = "Sender is not an active dealer"
        if reason:
            q.status = "INVALID"
            q.invalid_reason = reason
            record_event(
                session, "QUOTE_INVALID", f"{q.dealer_name}: {reason}",
                request_id=request.request_id, quote_id=q.id, dealer_id=q.dealer_id,
            )
            continue
        q.status = "VALIDATED"
        q.invalid_reason = None
        record_event(
            session, "QUOTE_VALIDATED", f"{q.dealer_name}: {q.price:,.2f} {q.currency}",
            request_id=request.request_id, quote_id=q.id, dealer_id=q.dealer_id,
        )
        try:
            normalized = await normalize_price(q.price, q.currency)  # type: ignore[arg-type]
        except CurrencyConversionError as exc:
            q.status = "ERROR"
            q.invalid_reason = f"Currency conversion failed: {exc}"[:500]
            record_event(
                session, "CURRENCY_FAILED", f"{q.dealer_name}: currency conversion failed (excluded)",
                request_id=request.request_id, quote_id=q.id, data={"error": str(exc)[:300]},
            )
            continue
        q.normalized_price = round(normalized, 2)
        q.normalized_currency = BASE_CURRENCY
        if (q.currency or "").upper() != BASE_CURRENCY:
            record_event(
                session, "CURRENCY_NORMALIZED",
                f"{q.dealer_name}: {q.price:,.2f} {q.currency} = {normalized:,.2f} {BASE_CURRENCY}",
                request_id=request.request_id, quote_id=q.id,
            )
        comparable.append((q, schema, normalized))
    return comparable, pending


async def _finish_with_winner(
    session: AsyncSession, request: QuoteRequest, winner: DealerQuoteORM, *,
    actor_type: str = "system", actor_admin_id: str | None = None, how: str = "lowest valid quote",
) -> None:
    """Record the winner, Stage 20 CRM lookup, Stage 21 fixed notification."""
    for q in await _comparable_quotes(session, request.request_id):
        if q.id == winner.id:
            q.status = "WINNER"
        elif q.status in ("VALIDATED", "WINNER"):
            q.status = "NOT_WINNER"
    request.winner_quote_id = winner.id
    request.winner_dealer_email = winner.dealer_email
    record_event(
        session, "WINNER_SELECTED",
        f"Winner: {winner.dealer_name} at {winner.price:,.2f} {winner.currency} ({how})",
        actor_type=actor_type, actor_admin_id=actor_admin_id,
        request_id=request.request_id, quote_id=winner.id, dealer_id=winner.dealer_id,
    )
    await transition_stage(session, request, Stage.WINNER_SELECTED,
                           actor_type=actor_type, actor_admin_id=actor_admin_id)
    await session.commit()

    # Stage 20 --- confirm the dealer record in the CRM before notifying
    dealer = await crm_service.find_dealer_by_email(session, winner.dealer_email)
    if dealer is None or dealer.status != "active":
        record_event(
            session, "DEALER_LOOKUP_NOT_FOUND",
            f"No active CRM dealer for {winner.dealer_email}; notification not sent",
            request_id=request.request_id, quote_id=winner.id,
        )
        await transition_stage(session, request, Stage.NEEDS_REVIEW,
                               reason="Winning dealer not found in the CRM")
        await session.commit()
        return
    request.winner_dealer_id = dealer.id
    record_event(
        session, "DEALER_LOOKUP_OK", f"CRM dealer confirmed: {dealer.name}",
        request_id=request.request_id, dealer_id=dealer.id,
    )
    await session.commit()

    # Stage 21 --- fixed, non-AI notification
    sendgrid = get_email_service()
    subject, body = sendgrid.winner_notification(
        dealer_name=dealer.name, customer_name=request.customer_name,
        customer_email=request.customer_email, vehicle=request.vehicle,
    )
    outbound = OutboundEmail(
        request_id=request.request_id, dealer_id=dealer.id, kind="WINNER_NOTIFICATION",
        to_email=dealer.sales_email, subject=subject, body=body,
    )
    session.add(outbound)
    try:
        outbound.provider_message_id = await sendgrid.send_winner_notification(
            dealer_email=dealer.sales_email, dealer_name=dealer.name,
            customer_name=request.customer_name, customer_email=request.customer_email,
            vehicle=request.vehicle, request_id=request.request_id,
        )
        outbound.status = "SENT"
        outbound.sent_at = utcnow()
    except Exception as exc:  # noqa: BLE001
        outbound.status = "FAILED"
        outbound.error = str(exc)[:500]
        record_event(
            session, "NOTIFICATION_FAILED", f"Winner notification to {dealer.name} failed",
            request_id=request.request_id, dealer_id=dealer.id, data={"error": str(exc)[:300]},
        )
        await transition_stage(session, request, Stage.NEEDS_REVIEW,
                               reason="Winner notification could not be sent")
        await session.commit()
        return
    record_event(
        session, "WINNER_NOTIFIED", f"Winner notification sent to {dealer.name}",
        request_id=request.request_id, dealer_id=dealer.id,
    )
    await transition_stage(session, request, Stage.NOTIFIED)
    await session.commit()


async def _evaluate(session: AsyncSession, request: QuoteRequest) -> None:
    """Runs with the request already in EVALUATING."""
    settings = get_settings()
    comparable, pending = await _validate_and_normalize(session, request)
    await session.commit()

    try:
        winner_schema = select_winner(
            [(schema, price) for _, schema, price in comparable], tie_break_rule=settings.tie_break_rule,
        )
    except NoValidQuotesError:
        if pending:
            await transition_stage(session, request, Stage.NEEDS_REVIEW,
                                   reason=f"No valid quotes yet; {pending} quote(s) waiting for manual review")
        else:
            record_event(session, "NO_VALID_QUOTES", "No valid quotes to compare",
                         request_id=request.request_id)
            await transition_stage(session, request, Stage.NO_VALID_QUOTES)
        await session.commit()
        return
    except TieError as exc:
        record_event(session, "TIE_DETECTED", "Two or more dealers tied at the lowest price",
                     request_id=request.request_id, data={"detail": str(exc)[:300]})
        await transition_stage(session, request, Stage.NEEDS_REVIEW,
                               reason="Tie at the lowest price (TIE_BREAK_RULE=manual_review)")
        await session.commit()
        return

    winner = next(orm for orm, schema, _ in comparable if schema is winner_schema)
    await _finish_with_winner(session, request, winner)


async def evaluate_request(request_id: str) -> None:
    """Called by the 24-hour job once the deadline has passed."""
    async with get_session() as session:
        request = await session.get(QuoteRequest, request_id)
        if request is None or request.status not in ACCEPTING_REPLIES:
            return
        record_event(session, "WINDOW_CLOSED", "24-hour reply window closed",
                     request_id=request_id, contact_id=request.contact_id)
        await transition_stage(session, request, Stage.WINDOW_CLOSED)
        await transition_stage(session, request, Stage.EVALUATING)
        await session.commit()
        try:
            await _evaluate(session, request)
        except Exception as exc:  # noqa: BLE001 --- guide §33: never silently lose a request
            await session.rollback()
            request = await session.get(QuoteRequest, request_id)
            record_event(session, "ERROR", "Evaluation failed", request_id=request_id,
                         data={"error": str(exc)[:300]})
            if request.status in (Stage.EVALUATING, Stage.WINNER_SELECTED):
                await transition_stage(session, request, Stage.FAILED, reason="Evaluation error")
            await session.commit()
            log_event(logger, stage="EVALUATION", status="ERROR", request_id=request_id, detail=str(exc))


# ---------------------------------------------------------------------------
# Admin actions (CRM_SPEC §6.3)
# ---------------------------------------------------------------------------
async def review_quote(
    session: AsyncSession, quote_id: int, *, action: str, admin_id: str,
    corrections: dict | None = None, note: str | None = None,
) -> DealerQuoteORM:
    quote = await session.get(DealerQuoteORM, quote_id)
    if quote is None:
        raise ReviewActionError("Quote not found")
    if quote.review_state != "pending":
        raise ReviewActionError("This quote is not waiting for review")
    if action == "approve":
        for field in ("price", "currency", "vehicle", "delivery_time", "availability", "additional_fees"):
            if corrections and field in corrections and corrections[field] is not None:
                setattr(quote, field, corrections[field])
        if quote.currency:
            quote.currency = quote.currency.upper()
        quote.needs_review = False
        quote.review_state = "approved"
        quote.status = "EXTRACTED"  # re-validated by Python on the next evaluation
    elif action == "reject":
        quote.review_state = "rejected"
        quote.status = "INVALID"
        quote.invalid_reason = "Rejected in manual review"
    else:
        raise ReviewActionError("action must be approve or reject")
    quote.reviewed_by = admin_id
    quote.reviewed_at = utcnow()
    quote.review_note = note
    record_event(
        session, "QUOTE_REVIEWED", f"Quote from {quote.dealer_name} {action}d"
        + (" with corrections" if corrections else ""),
        actor_type="admin", actor_admin_id=admin_id, request_id=quote.request_id,
        quote_id=quote.id, dealer_id=quote.dealer_id,
        data={"action": action, "corrections": corrections or None, "note": note},
    )
    return quote


async def re_evaluate(request_id: str, *, admin_id: str) -> None:
    """NEEDS_REVIEW / FAILED -> EVALUATING and run the same Python rules again."""
    async with get_session() as session:
        request = await session.get(QuoteRequest, request_id)
        if request is None:
            raise ReviewActionError("Request not found")
        await transition_stage(session, request, Stage.EVALUATING, actor_type="admin",
                               actor_admin_id=admin_id, reason="Re-evaluation requested by admin")
        await session.commit()
        try:
            await _evaluate(session, request)
        except Exception as exc:  # noqa: BLE001
            await session.rollback()
            request = await session.get(QuoteRequest, request_id)
            record_event(session, "ERROR", "Re-evaluation failed", request_id=request_id,
                         data={"error": str(exc)[:300]})
            if request.status in (Stage.EVALUATING, Stage.WINNER_SELECTED):
                await transition_stage(session, request, Stage.FAILED, reason="Evaluation error")
            await session.commit()


async def resolve_pick_winner(request_id: str, quote_id: int, *, admin_id: str) -> None:
    """Q-9 (approved): only from NEEDS_REVIEW, only a VALIDATED quote of
    this request; the same fixed notification is sent."""
    async with get_session() as session:
        request = await session.get(QuoteRequest, request_id)
        if request is None:
            raise ReviewActionError("Request not found")
        if request.status != Stage.NEEDS_REVIEW:
            raise ReviewActionError("A winner can only be picked while the request needs review")
        quote = await session.get(DealerQuoteORM, quote_id)
        if quote is None or quote.request_id != request_id:
            raise ReviewActionError("Quote not found for this request")
        if quote.status not in ("VALIDATED", "NOT_WINNER", "WINNER"):
            raise ReviewActionError("Only a validated quote can be picked as the winner")
        await _finish_with_winner(session, request, quote, actor_type="admin",
                                  actor_admin_id=admin_id, how="picked by admin in manual review")


async def resolve_close_no_winner(session: AsyncSession, request: QuoteRequest, *, admin_id: str, note: str | None) -> None:
    if request.status != Stage.NEEDS_REVIEW:
        raise ReviewActionError("Only a request that needs review can be closed this way")
    record_event(session, "NO_VALID_QUOTES", "Closed by admin with no winner" + (f": {note}" if note else ""),
                 actor_type="admin", actor_admin_id=admin_id, request_id=request.request_id)
    await transition_stage(session, request, Stage.NO_VALID_QUOTES, actor_type="admin",
                           actor_admin_id=admin_id, reason=note)
