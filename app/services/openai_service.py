"""
AI is used at exactly two points in this pipeline (guide Section 4 /
Section 39 / Section 64) and nowhere else:

1. generate_dealer_email  --- Stage 4: draft ONE outreach email template.
2. extract_quote          --- Stage 11: extract structured data from a
                                dealer's cleaned reply.

AI never selects the winning quote (that is deterministic Python logic
--- see app/business/winner.py) and never sends email directly (SendGrid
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

from app.business.validation import normalize_currency_code
from app.schemas.customer_request import CustomerRequest
from app.schemas.dealer_quote import DealerQuote
from app.utils.config import get_settings
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

# Default model; override with OPENAI_MODEL. Confirm it is still the
# recommended model at deployment time.
DEFAULT_MODEL = "gpt-4.1"

# The outreach draft is written ONCE per request and personalised per
# dealer in Python by replacing this placeholder (no LLM call per dealer).
DEALER_NAME_PLACEHOLDER = "{{dealer_name}}"

OUTREACH_SYSTEM_PROMPT = """\
Create a concise, professional dealer quotation request.

Use only the customer and dealer information supplied.

Do not invent vehicle specifications, prices, availability, delivery
dates, or customer information.

Ask the dealer to provide the price, currency, availability, delivery
time, and applicable fees.

The same email is sent to several dealers. Address the dealer only as
{{dealer_name}} (write that placeholder literally, it is replaced later).
Do not mention other dealers. Do not include the customer's email
address or phone number. Return only the email body, no subject line.
Do not add a closing line, sign-off or signature: the application adds
the sender's signature itself.
"""

EXTRACTION_SYSTEM_PROMPT = """\
Extract only information explicitly supported by the dealer's message.

Do not invent missing values.

Extract the quoted price, currency, vehicle, dealer identity, and
delivery information.

Give the currency as a 3-letter ISO 4217 code: GBP for pounds or the
pound sign, EUR for euros or the euro sign, USD for dollars or the dollar
sign. If the dealer names another currency, use its ISO code. If no
currency is stated, leave it null.

If the price, currency, or vehicle match is missing, ambiguous, or
contradictory, set needs_review to true and give a short review_reason
instead of guessing a value. Leave received_at as null --- it is filled
in by the application, not by you.
"""


EXTRACTION_MAX_ATTEMPTS = 3
EXTRACTION_MAX_OUTPUT_TOKENS = 1000
EXTRACTION_MAX_INPUT_CHARS = 20000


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


class OpenAINotConfiguredError(RuntimeError):
    """OPENAI_API_KEY is not set --- the app still runs, but AI steps
    are recorded as failed on the timeline instead of crashing startup."""


def personalise_outreach(template: str, dealer_name: str) -> str:
    """Python (not AI) fills in the dealer's name for each recipient."""
    if DEALER_NAME_PLACEHOLDER in template:
        return template.replace(DEALER_NAME_PLACEHOLDER, dealer_name)
    return template


class OpenAIService:
    def __init__(self) -> None:
        settings = get_settings()
        self._model = settings.openai_model or DEFAULT_MODEL
        # None when no key is configured (graceful degradation).
        self._client = AsyncOpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None

    def _require_client(self) -> AsyncOpenAI:
        if self._client is None:
            raise OpenAINotConfiguredError("OPENAI_API_KEY is not set")
        return self._client

    async def generate_dealer_email(self, customer_request: CustomerRequest) -> str:
        """Stage 4: ONE outreach email template per request, containing
        the {{dealer_name}} placeholder; personalise_outreach() fills it
        in per dealer (guide's 'Important design decision' --- no LLM call
        per dealer)."""
        client = self._require_client()
        cr = customer_request
        budget = (
            f"{cr.budget:,.2f} {cr.budget_currency or ''}".strip() if cr.budget is not None else "not specified"
        )
        user_input = (
            "Customer request:\n"
            f"Vehicle: {cr.vehicle_make} {cr.vehicle_model} {cr.year}\n"
            f"Trim: {cr.trim or 'not specified'}\n"
            f"Condition: {cr.vehicle_condition}\n"
            f"Preferred colour: {cr.preferred_colour or 'not specified'}\n"
            f"Needed by: {cr.needed_by.isoformat() if cr.needed_by else 'not specified'}\n"
            f"Required features: {cr.required_features or 'none specified'}\n"
            f"Budget: {budget}\n"
            f"Other requirements: {cr.requirements or 'none'}\n"
        )

        response = await client.responses.create(
            model=self._model,
            input=[
                {"role": "system", "content": OUTREACH_SYSTEM_PROMPT},
                {"role": "user", "content": user_input},
            ],
        )

        log_event(logger, stage="AI_OUTREACH_EMAIL", status="SUCCESS")
        return response.output_text

    async def extract_quote(self, cleaned_email: str) -> DealerQuote:
        """Stage 11: turn a cleaned dealer reply into a validated
        DealerQuote via Structured Outputs on the Responses API.

        Raises QuoteExtractionError if the model's output fails Pydantic
        validation (e.g. price <= 0 despite Stage 16.2's constraint) ---
        callers MUST handle this without losing the reply (guide
        Section 33)."""
        client = self._require_client()
        # Dealer replies can carry long quoted threads; the quote is always in
        # the newest part, so cap the input to keep the model focused.
        email_text = cleaned_email[:EXTRACTION_MAX_INPUT_CHARS]
        last_error: ValidationError | None = None
        quote: DealerQuote | None = None
        for attempt in range(1, EXTRACTION_MAX_ATTEMPTS + 1):
            response = await client.responses.create(
                model=self._model,
                input=[
                    {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": email_text},
                ],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "dealer_quote",
                        "schema": _strict_json_schema(DealerQuote),
                        "strict": True,
                    }
                },
                max_output_tokens=EXTRACTION_MAX_OUTPUT_TOKENS,
            )
            try:
                quote = DealerQuote.model_validate_json(response.output_text)
                break
            except ValidationError as exc:
                last_error = exc
                log_event(
                    logger, stage="AI_QUOTE_EXTRACTION",
                    status="SCHEMA_VALIDATION_FAILED",
                    detail=f"attempt {attempt}/{EXTRACTION_MAX_ATTEMPTS}: "
                    + str(exc).replace("\n", " ")[:300],
                )
        if quote is None:
            raise QuoteExtractionError(str(last_error)) from last_error

        # Python owns currency handling: map "pounds" / "£" etc. to ISO codes.
        quote.currency = normalize_currency_code(quote.currency)

        log_event(
            logger,
            stage="AI_QUOTE_EXTRACTION",
            status="NEEDS_REVIEW" if quote.needs_review else "SUCCESS",
        )
        return quote
