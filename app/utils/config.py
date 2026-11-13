"""
Centralized configuration, loaded from environment variables / .env.

Per the implementation guide (Section 25 / Section 37): never hard-code
secrets, never commit .env.

Values are read inside __init__ (instance-level), so tests can override
them with monkeypatch.setenv + get_settings.cache_clear().

Optional integrations (OpenAI, SendGrid, currency API) may be missing:
the app still starts; the pipeline records a clear error on the
timeline when it needs a missing one (see /health for what is
configured).
"""
from __future__ import annotations

import os
import secrets
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        # OpenAI
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
        self.openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4.1")

        # SendGrid --- chosen over Mailgun (2026): comparable free tier
        # and it's what the original client methodology document names.
        self.sendgrid_api_key: str = os.getenv("SENDGRID_API_KEY", "")
        self.sendgrid_from_email: str = os.getenv("SENDGRID_FROM_EMAIL", "")
        # Domain your SendGrid Inbound Parse route's MX records point at
        # --- used to build the reply+<request_id>@<domain> address.
        self.sendgrid_inbound_domain: str = os.getenv("SENDGRID_INBOUND_DOMAIN", "")
        # Public key from SendGrid's signed-webhook settings (ECDSA).
        self.sendgrid_webhook_public_key: str = os.getenv("SENDGRID_WEBHOOK_PUBLIC_KEY", "")

        # Which email provider sends outreach/notifications and receives
        # replies: "sendgrid" (client deployments) or "resend" (demo).
        # See docs/EMAIL_PROVIDERS.md. Unknown values fall back to sendgrid.
        provider = os.getenv("EMAIL_PROVIDER", "sendgrid").strip().lower()
        self.email_provider: str = provider if provider in {"sendgrid", "resend"} else "sendgrid"

        # Resend --- used for the demo (SendGrid needs a trial that is not
        # available in every country). Receiving shares the sending key.
        self.resend_api_key: str = os.getenv("RESEND_API_KEY", "")
        self.resend_from_email: str = os.getenv("RESEND_FROM_EMAIL", "")
        # Subdomain whose MX points at Resend receiving, e.g.
        # parse.example.com --- used to build reply+<request_id>@<domain>.
        self.resend_inbound_domain: str = os.getenv("RESEND_INBOUND_DOMAIN", "")
        # Signing secret of the Resend webhook (whsec_...), Svix HMAC.
        self.resend_webhook_secret: str = os.getenv("RESEND_WEBHOOK_SECRET", "")

        # Fixed signature appended to every outreach email by Python (never by
        # the AI). Business defaults to the product name; the reply address
        # defaults to the active provider's sender address.
        self.outreach_sender_name: str = os.getenv("OUTREACH_SENDER_NAME", "").strip()
        self.outreach_sender_business: str = os.getenv("OUTREACH_SENDER_BUSINESS", "QuoteKeys").strip()
        self.outreach_sender_email: str = (
            os.getenv("OUTREACH_SENDER_EMAIL", "").strip()
            or (self.resend_from_email if self.email_provider == "resend" else self.sendgrid_from_email)
        )

        # Database --- SQLite by default; Postgres (Neon) at deployment,
        # e.g. postgresql+asyncpg://user:pass@host/db
        self.database_url: str = os.getenv(
            "DATABASE_URL", "sqlite+aiosqlite:///./automotive_broker.db"
        )
        # Run `alembic upgrade head` automatically when the app starts.
        self.run_migrations_on_startup: bool = _bool("RUN_MIGRATIONS_ON_STARTUP", True)
        # Run the 24-hour window checker inside this process.
        self.run_scheduler: bool = _bool("RUN_SCHEDULER", True)

        # Currency (guide Stage 17) --- Frankfurter by default.
        self.exchange_rate_api_base_url: str = os.getenv("EXCHANGE_RATE_API_BASE_URL", "")

        # Tie-breaking (guide Stage 54 / §58 Q12): do NOT change from
        # manual_review until the rule has actually been confirmed.
        self.tie_break_rule: str = os.getenv("TIE_BREAK_RULE", "manual_review")

        # Pipeline
        self.quote_window_hours: int = int(os.getenv("QUOTE_WINDOW_HOURS", "24"))
        self.supported_currencies: set[str] = set(
            c.strip().upper()
            for c in os.getenv("SUPPORTED_CURRENCIES", "USD,EUR,GBP").split(",")
            if c.strip()
        )
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")

        # Admin auth (CRM_SPEC §7) --- FastAPI owns the session.
        self.admin_email: str = os.getenv("ADMIN_EMAIL", "")
        self.admin_initial_password: str = os.getenv("ADMIN_INITIAL_PASSWORD", "")
        self.admin_session_hours: int = int(os.getenv("ADMIN_SESSION_HOURS", "12"))
        self.cookie_secure: bool = _bool("COOKIE_SECURE", True)
        self.session_cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "ab_admin_session")

        # web/ origin: CORS allow-list + Origin check on admin writes.
        self.web_origin: str = os.getenv("WEB_ORIGIN", "http://localhost:3000").rstrip("/")

        # Signs the intake form's anti-spam timestamp token. If unset, a
        # random key is generated per process (tokens then stop working
        # after a restart --- set it in .env for real use).
        self.app_secret_key: str = os.getenv("APP_SECRET_KEY", "") or _process_secret()

        # In-house rate limits (CRM_SPEC §8.3): "N/period" rules joined
        # by ";" --- period is second, minute, hour or day.
        self.intake_rate_limit: str = os.getenv("INTAKE_RATE_LIMIT", "5/minute;30/day")
        self.login_rate_limit: str = os.getenv("LOGIN_RATE_LIMIT", "5/minute;50/day")
        # Minimum seconds between rendering the intake form and submitting it.
        self.intake_min_fill_seconds: int = int(os.getenv("INTAKE_MIN_FILL_SECONDS", "2"))

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def sendgrid_configured(self) -> bool:
        return bool(self.sendgrid_api_key and self.sendgrid_from_email and self.sendgrid_inbound_domain)

    @property
    def resend_configured(self) -> bool:
        return bool(self.resend_api_key and self.resend_from_email and self.resend_inbound_domain)

    @property
    def email_configured(self) -> bool:
        """True when the ACTIVE provider (EMAIL_PROVIDER) is fully set up."""
        return self.resend_configured if self.email_provider == "resend" else self.sendgrid_configured


_PROCESS_SECRET: str | None = None


def _process_secret() -> str:
    global _PROCESS_SECRET
    if _PROCESS_SECRET is None:
        _PROCESS_SECRET = secrets.token_urlsafe(32)
    return _PROCESS_SECRET


@lru_cache
def get_settings() -> Settings:
    return Settings()
