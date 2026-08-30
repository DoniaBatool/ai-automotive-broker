"""
QuoteRequestRecord: the shape the rest of the app works with in memory,
regardless of how it was loaded. Persistence itself lives in
app/repository.py (SQLAlchemy-backed) --- this module used to also hold
an in-memory-only store; that has been replaced by a real database
(guide Section 31/49). Kept as a plain dataclass, not an ORM model, so
business logic (app/business/*, app/services/quote_service.py) doesn't
need to import SQLAlchemy at all.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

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
    winner: DealerQuote | None = None
