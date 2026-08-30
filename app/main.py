"""
FastAPI application entrypoint (guide Section 24).

Run locally:
    uvicorn app.main:app --reload
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.webhooks import router as webhooks_router
from app.db import init_db
from app.jobs.quote_window import start_scheduler
from app.utils.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    await init_db()
    scheduler = start_scheduler()
    logger.info("Automotive broker backend started; 24-hour window checker running.")
    yield
    scheduler.shutdown()


app = FastAPI(title="AI Automotive Broker", lifespan=lifespan)
app.include_router(webhooks_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
