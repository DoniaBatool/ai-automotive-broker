"""Manual check of the OpenAI integration with the REAL API (not part of the test suite).

What it verifies, using the project's own OpenAIService (same code Railway runs):
  1. Which candidate models your OpenAI key can actually use.
  2. The outreach email draft (guide Stage 4).
  3. Structured quote extraction (guide Stage 11) on four fake dealer replies,
     including the strict JSON schema from _strict_json_schema().

All data is fake (Example Motors, example.com). Nothing is sent by email and
nothing is written to the database. The API key is read from .env and is
never printed.

Run from the repo root, inside the backend virtualenv:

    python scripts/check_openai.py                    # uses OPENAI_MODEL from .env
    python scripts/check_openai.py --model gpt-4.1-mini
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CANDIDATES = ["gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano", "gpt-4o", "gpt-4o-mini"]

FAKE_REQUEST = dict(
    customer_id="cust-example-1",
    customer_name="Example Customer",
    customer_email="customer@example.com",
    vehicle_make="Toyota",
    vehicle_model="Corolla",
    year=2024,
    trim="Hybrid",
    vehicle_condition="used",
    preferred_colour="white",
    budget=18500.0,
    budget_currency="GBP",
    requirements="Under 20,000 miles, full service history.",
)

# (label, reply text, what we expect)
REPLIES = [
    (
        "clear price",
        "Hi,\n\nThanks for your enquiry. We have a 2024 Toyota Corolla Hybrid in white, "
        "17,200 miles, full service history. Price is GBP 17,950. Available now, "
        "delivery within 5 working days.\n\nRegards,\nSam, Example Motors\nsales@examplemotors.example.com",
        "price 17950, currency GBP, needs_review False",
    ),
    (
        "price plus fees",
        "Hello,\n\nWe can supply the Corolla Hybrid 2024 at 18,200 pounds. There is a 250 pound "
        "preparation fee on top. Delivery 2 weeks.\n\nKind regards,\nPriya, Sample Autos Ltd\n"
        "priya@sampleautos.example.com",
        "price 18200, additional_fees 250, currency GBP",
    ),
    (
        "no price",
        "Hi, thanks for getting in touch. We may be able to find one for you, please call us on "
        "the number below to discuss.\n\nTom, Demo Cars\ntom@democars.example.com",
        "price null, needs_review True",
    ),
    (
        "price range",
        "Hi,\n\nDepending on spec we would be somewhere between 17,500 and 19,000 for that car.\n\n"
        "Lee, Placeholder Motors\nlee@placeholdermotors.example.com",
        "no single price: needs_review True (never a guessed price)",
    ),
]


async def list_candidate_models() -> None:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    available = {m.id for m in (await client.models.list()).data}
    print("Candidate models on this key:")
    for name in CANDIDATES:
        print(f"  {'YES' if name in available else 'no '}  {name}")
    print()


async def main(model: str | None) -> int:
    if model:
        os.environ["OPENAI_MODEL"] = model  # must be set before settings load

    from app.schemas.customer_request import CustomerRequest
    from app.services.openai_service import OpenAIService, QuoteExtractionError
    from app.utils.config import get_settings

    settings = get_settings()
    if not settings.openai_api_key:
        print("OPENAI_API_KEY is not set in .env")
        return 1
    print(f"Model under test: {settings.openai_model}\n")

    await list_candidate_models()

    service = OpenAIService()
    failures = 0

    print("== Outreach email (Stage 4) ==")
    try:
        email = await service.generate_dealer_email(CustomerRequest(**FAKE_REQUEST))
        print(email.strip(), "\n")
        if "{{dealer_name}}" not in email:
            print("WARNING: placeholder {{dealer_name}} missing from the draft\n")
            failures += 1
    except Exception as exc:  # noqa: BLE001 - manual check script
        print(f"FAILED: {type(exc).__name__}: {exc}\n")
        failures += 1

    print("== Quote extraction (Stage 11, strict schema) ==")
    for label, text, expected in REPLIES:
        print(f"-- {label}  (expect: {expected})")
        try:
            quote = await service.extract_quote(text)
            print(
                f"   dealer={quote.dealer_name!r} email={quote.dealer_email} price={quote.price} "
                f"currency={quote.currency} fees={quote.additional_fees} "
                f"delivery={quote.delivery_time!r} needs_review={quote.needs_review} "
                f"reason={quote.review_reason!r}"
            )
        except QuoteExtractionError as exc:
            print(f"   QuoteExtractionError (reply kept for review in the real pipeline): {exc}")
            failures += 1
        except Exception as exc:  # noqa: BLE001
            print(f"   FAILED: {type(exc).__name__}: {exc}")
            failures += 1

    print(f"\nDone. Hard failures: {failures}. Read the four extraction lines above against the 'expect' notes.")
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="override OPENAI_MODEL for this run only")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.model)))
