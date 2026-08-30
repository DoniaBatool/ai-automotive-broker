"""
In-memory storage standing in for a real database.

Guide Section 31: "The original methodology does not specify a separate
database... for production, you should decide whether persistent
storage is required." This in-memory store is fine for local
development/demo; swap for Postgres/SQLite etc. before production ---
everything here restarts empty on process restart, and won't survive
multiple worker processes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.schemas.dealer_quote import DealerQuote


@dataclass
class QuoteRequestRecord:
    request_id: str
    customer_name: str
    customer_email: str
    vehicle: str
    created_at: datetime
    deadline: datetime
    status: str = "NEW"  # see guide Section 32 for the full status list
    quotes: list[DealerQuote] = field(default_factory=list)
    seen_message_ids: set[str] = field(default_factory=set)
    winner: DealerQuote | None = None


class InMemoryStore:
    def __init__(self) -> None:
        self._requests: dict[str, QuoteRequestRecord] = {}

    def create_request(
        self, *, request_id: str, customer_name: str, customer_email: str,
        vehicle: str, window_hours: int,
    ) -> QuoteRequestRecord:
        now = datetime.now(timezone.utc)
        record = QuoteRequestRecord(
            request_id=request_id,
            customer_name=customer_name,
            customer_email=customer_email,
            vehicle=vehicle,
            created_at=now,
            deadline=now + timedelta(hours=window_hours),
            status="OUTREACH_SENT",
        )
        self._requests[request_id] = record
        return record

    def get_request(self, request_id: str) -> QuoteRequestRecord | None:
        return self._requests.get(request_id)

    def add_quote(self, request_id: str, quote: DealerQuote, message_id: str | None) -> bool:
        """Returns False if this message_id was already recorded (Stage 16.4
        duplicate detection --- keyed on Message-ID, not just count)."""
        record = self._requests[request_id]
        if message_id and message_id in record.seen_message_ids:
            return False
        if message_id:
            record.seen_message_ids.add(message_id)
        record.quotes.append(quote)
        return True

    def requests_past_deadline(self) -> list[QuoteRequestRecord]:
        now = datetime.now(timezone.utc)
        return [
            r for r in self._requests.values()
            if r.status == "OUTREACH_SENT" and r.deadline <= now
        ]


store = InMemoryStore()
