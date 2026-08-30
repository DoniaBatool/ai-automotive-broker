"""
Structured, low-cardinality logging.

Per Section 38 of the implementation guide: log request_id / dealer_id /
message_id / processing_stage / status --- never dump full customer or
dealer email bodies into logs.
"""
from __future__ import annotations

import logging
import sys

from app.utils.config import get_settings


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
        stream=sys.stdout,
    )


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    *,
    request_id: str | None = None,
    dealer_id: str | None = None,
    message_id: str | None = None,
    stage: str,
    status: str,
    detail: str | None = None,
) -> None:
    """Emit one structured, safe-to-store log line (no raw email bodies)."""
    parts = [f"stage={stage}", f"status={status}"]
    if request_id:
        parts.append(f"request_id={request_id}")
    if dealer_id:
        parts.append(f"dealer_id={dealer_id}")
    if message_id:
        parts.append(f"message_id={message_id}")
    if detail:
        parts.append(f"detail={detail}")
    logger.info(" ".join(parts))
