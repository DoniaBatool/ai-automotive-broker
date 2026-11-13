"""
FastAPI application entrypoint (guide Section 24).

Run locally:
    uvicorn app.main:app --reload

Starts even when optional integrations (OpenAI, SendGrid) are not
configured --- /health shows what is available.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.public import router as public_router
from app.api.webhooks import router as webhooks_router
from app.db import get_session, run_migrations
from app.jobs.quote_window import start_scheduler
from app.utils.config import get_settings
from app.utils.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    if settings.run_migrations_on_startup:
        try:
            await run_migrations()
            logger.info("Database migrations applied.")
        except Exception as exc:  # noqa: BLE001
            logger.error("Database migration failed: %s", exc)
    if not settings.openai_configured:
        logger.warning("OPENAI_API_KEY not set --- AI drafting/extraction will be recorded as failed.")
    if not settings.email_configured:
        logger.warning(
            "Email provider '%s' not fully configured --- outreach/notifications will be recorded as failed.",
            settings.email_provider,
        )
    scheduler = start_scheduler() if settings.run_scheduler else None
    logger.info("Automotive broker backend started.")
    yield
    if scheduler is not None:
        scheduler.shutdown()


app = FastAPI(title="AI Automotive Broker", lifespan=lifespan)

# CORS: only the web/ origin, with credentials (CRM_SPEC §7.6). In
# production web/ proxies /api/* via Next.js rewrites, so most calls are
# same-origin anyway.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().web_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(auth_router)
app.include_router(public_router)
app.include_router(admin_router)
app.include_router(webhooks_router)


@app.get("/health")
async def health() -> dict:
    settings = get_settings()
    db_ok = True
    try:
        async with get_session() as session:
            await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "openai_configured": settings.openai_configured,
        "sendgrid_configured": settings.sendgrid_configured,
        "email_provider": settings.email_provider,
        "email_configured": settings.email_configured,
    }
