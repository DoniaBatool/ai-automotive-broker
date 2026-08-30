"""
24-hour collection window (guide Stage 8).

"Do not rely on the webhook itself to sleep for 24 hours" --- this uses
a periodic background job (APScheduler) that polls for requests whose
deadline has passed and evaluates them. For a multi-process/production
deployment, replace APScheduler with a real task queue / cron-triggered
worker --- APScheduler's in-process scheduler does not coordinate across
workers (the database itself, via app/repository.py, is now shared and
durable; only the *scheduling* is still single-process).
"""
from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app import repository
from app.services.quote_service import evaluate_request
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

_CHECK_INTERVAL_SECONDS = 60


async def _check_deadlines() -> None:
    for record in await repository.requests_past_deadline():
        log_event(logger, stage="WINDOW_CLOSED", status="EVALUATING", request_id=record.request_id)
        try:
            await evaluate_request(record)
        except Exception as exc:  # noqa: BLE001 - guide Section 33: never silently lose a request
            await repository.update_status(record.request_id, "ERROR")
            log_event(
                logger, stage="WINDOW_CLOSED", status="ERROR",
                request_id=record.request_id, detail=str(exc),
            )


def start_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(_check_deadlines, "interval", seconds=_CHECK_INTERVAL_SECONDS)
    scheduler.start()
    return scheduler
