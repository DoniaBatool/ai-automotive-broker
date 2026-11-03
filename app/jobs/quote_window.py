"""
24-hour collection window (guide Stage 8).

"Do not rely on the webhook itself to sleep for 24 hours" --- a periodic
background job (APScheduler) finds requests whose deadline has passed
(stage OUTREACH_SENT or COLLECTING) and evaluates them.

APScheduler's in-process scheduler does not coordinate across workers:
run ONE process with RUN_SCHEDULER=true (others false), or move this to
a cron-triggered worker at deployment (P8).
"""
from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.db import get_session, utcnow
from app.models import QuoteRequest
from app.services.pipeline import Stage
from app.services.quote_service import evaluate_request
from app.utils.logging import get_logger, log_event

logger = get_logger(__name__)

_CHECK_INTERVAL_SECONDS = 60


async def requests_past_deadline() -> list[str]:
    async with get_session() as session:
        result = await session.execute(
            select(QuoteRequest.request_id).where(
                QuoteRequest.status.in_((Stage.OUTREACH_SENT, Stage.COLLECTING)),
                QuoteRequest.deadline.is_not(None),
                QuoteRequest.deadline <= utcnow(),
            )
        )
        return list(result.scalars().all())


async def check_deadlines() -> None:
    for request_id in await requests_past_deadline():
        log_event(logger, stage="WINDOW_CLOSED", status="EVALUATING", request_id=request_id)
        await evaluate_request(request_id)  # records its own errors on the timeline


def start_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_deadlines, "interval", seconds=_CHECK_INTERVAL_SECONDS)
    scheduler.start()
    return scheduler
