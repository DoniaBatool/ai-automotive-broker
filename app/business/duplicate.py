"""
Duplicate quote detection (guide Stage 16.4).

Duplicate handling is keyed on Message-ID + request/dealer identity, not
"every second email from a dealer is a duplicate" --- a dealer may
legitimately send more than one message. See app/store.py
(seen_message_ids) for where this is actually enforced against
persisted state; this module documents/exposes the key-building logic
so it can be unit tested in isolation.
"""
from __future__ import annotations


def duplicate_key(request_id: str, dealer_email: str) -> str:
    return f"{request_id}:{dealer_email.lower()}"
