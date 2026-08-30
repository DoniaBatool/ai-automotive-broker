"""
AI is used at exactly two points in this pipeline (guide Section 4 /
Section 39 / Section 64) and nowhere else:

1. generate_dealer_email  --- Stage 4: draft ONE outreach email template.
2. extract_quote          --- Stage 11: extract structured data from a
                                dealer's cleaned reply.

AI never selects the winning quote (that is deterministic Python logic
--- see app/business/winner.py) and never sends email directly (Mailgun
does that).

Recommended Implementation Decision (2026 update): built on the
**Responses API**, not Chat Completions. OpenAI's Assistants API (beta)
is being fully retired on August 26, 2026, and Responses is the
officially recommended interface for all new projects, including
Structured Outputs (`text.format` instead of `response_format`).
"""
from __future__ import annotations

from typing import Any

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from app.schemas.customer_request import CustomerRequest
from app.schemas.dealer_quote import Dealer, DealerQuote
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

# Confirm this is still the recommended model at build time --- do not
# assume it is current by the time this project ships.
DEFAULT_MODEL = "gpt-4.1"

OUTREACH_SYSTEM_PROMPT = """\
Create a concise, professional dealer quotation request.

Use only the customer and dealer information supplied.

Do not invent vehicle specifications, prices, availability, delivery
dates, or customer information.

Ask the dealer to provide the price, currency, availability, delivery
time, and applicable fees.
"""

EXTRACTION_SYSTEM_PROMPT = """\
Extract only information explicitly supported by the dealer's message.

Do not invent missing values.

Extract the quoted price, currency, vehicle, dealer identity, and
delivery information.

If the price, currency, or vehicle match is missing, ambiguous, or
contradictory, set needs_review to true and give a short review_reason
instead of guessing a value. Leave received_at as null --- it is filled
in by the application, not by you.
"""


class QuoteExtractionError(Exception):
    """Raised when the model's output cannot be turned into a valid
    DealerQuote at all (schema violation despite Structured Outputs).
    Callers must not let this silently drop the dealer's reply --- see
    quote_service.handle_dealer_reply for the required fallback."""


def _strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """OpenAI's strict Structured Outputs mode has two hard requirements
    that a plain `model.model_json_schema()` does NOT satisfy by
    default: (1) every property must be listed in "required" (an
    "optional" field is instead represented as a type union with null,
    but the key itself is still mandatory in the output), and (2)
    "additionalProperties": false must be set on every object. Confirmed
    against OpenAI's Structured Outputs guide (2026) --- a schema that
    skips either of these is rejected when `strict: true`.

    This assumes a flat schema (no nested object/array-of-object
    fields) --- DealerQuote and CustomerRequest both qualify. A nested
    model would need this applied recursively into "$defs" too.
    """
    schema = model.model_json_schema()
    schema["required"] = list(schema.get("properties", {}).keys())
    schema["additionalProperties"] = False
    return schema


class OpenAIService:
    def __init__(self) -> None:
        settings = get_settings()
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def generate_dealer_email(
        self, customer_request: CustomerRequest, dealer: Dealer
    ) -> str:
        """Stage 4: one outreach email template, personalized/sent per
        dealer via Mailgun (guide's 'Important design decision' --- do not
        call the LLM separately for every dealer unless truly needed)."""
        user_input = (
            f"Customer request:\n"
            f"Vehicle: {customer_request.vehicle_make} {customer_request.vehicle_model} "
            f"{customer_request.year}\n"
            f"Trim: {customer_request.trim or 'not specified'}\n"
            f"Required features: {customer_request.required_features or 'none specified'}\n\n"
            f"Dealer: {dealer.name}"
        )

        response = await self._client.responses.create(
            model=DEFAULT_MODEL,
            input=[
                {"role": "system", "content": OUTREACH_SYSTEM_PROMPT},
                {"role": "user", "content": user_input},
            ],
        )

        log_event(logger, stage="AI_OUTREACH_EMAIL", status="SUCCESS", dealer_id=dealer.id)
        return response.output_text

    async def extract_quote(self, cleaned_email: str) -> DealerQuote:
        """Stage 11: turn a cleaned dealer reply into a validated
        DealerQuote via Structured Outputs on the Responses API.

        Raises QuoteExtractionError if the model's output fails Pydantic
        validation (e.g. price <= 0 despite Stage 16.2's constraint) ---
        callers MUST handle this without losing the reply (guide
        Section 33)."""
        response = await self._client.responses.create(
            model=DEFAULT_MODEL,
            input=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": cleaned_email},
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": "dealer_quote",
                    "schema": _strict_json_schema(DealerQuote),
                    "strict": True,
                }
            },
        )

        try:
            quote = DealerQuote.model_validate_json(response.output_text)
        except ValidationError as exc:
            log_event(
                logger, stage="AI_QUOTE_EXTRACTION", status="SCHEMA_VALIDATION_FAILED",
                detail=str(exc).replace("\n", " "),
            )
            raise QuoteExtractionError(str(exc)) from exc

        log_event(
            logger,
            stage="AI_QUOTE_EXTRACTION",
            status="NEEDS_REVIEW" if quote.needs_review else "SUCCESS",
        )
        return quote
