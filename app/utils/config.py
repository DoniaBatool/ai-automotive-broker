"""
Centralized configuration, loaded from environment variables / .env.

Per the implementation guide (Section 25 / Section 37): never hard-code
secrets, never commit .env.

Values are read inside __init__ (instance-level), not as class
attributes computed once at import time --- that pattern would freeze
whatever os.environ looked like the moment this module was first
imported, making the settings both fragile in production (env vars set
after import are ignored) and unable to be overridden in tests.
"""
from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self) -> None:
        # OpenAI
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "")

        # HubSpot
        self.hubspot_access_token: str = os.getenv("HUBSPOT_ACCESS_TOKEN", "")
        self.hubspot_app_client_secret: str = os.getenv("HUBSPOT_APP_CLIENT_SECRET", "")
        self.hubspot_dealer_object_type: str = os.getenv("HUBSPOT_DEALER_OBJECT_TYPE", "")

        # Mailgun
        self.mailgun_api_key: str = os.getenv("MAILGUN_API_KEY", "")
        self.mailgun_domain: str = os.getenv("MAILGUN_DOMAIN", "")
        self.mailgun_from_email: str = os.getenv("MAILGUN_FROM_EMAIL", "")
        self.mailgun_signing_key: str = os.getenv("MAILGUN_SIGNING_KEY", "")

        # Database (guide Section 31/49) --- SQLite by default, needs no
        # separate server; point this at a Postgres DSN for production
        # (e.g. postgresql+asyncpg://user:pass@host/db).
        self.database_url: str = os.getenv(
            "DATABASE_URL", "sqlite+aiosqlite:///./automotive_broker.db"
        )

        # Currency (guide Stage 17) --- Frankfurter by default; override
        # to point at a different provider with the same
        # /latest?base=X&symbols=Y response shape.
        self.exchange_rate_api_base_url: str = os.getenv("EXCHANGE_RATE_API_BASE_URL", "")

        # Tie-breaking (guide Stage 54 / Section 58 Q12): "manual_review"
        # is the safe default --- the guide is explicit that this rule
        # must NOT be invented without the client's confirmation. Set to
        # "earliest_reply" only once the client has actually agreed to
        # that rule.
        self.tie_break_rule: str = os.getenv("TIE_BREAK_RULE", "manual_review")

        # App
        self.quote_window_hours: int = int(os.getenv("QUOTE_WINDOW_HOURS", "24"))
        self.supported_currencies: set[str] = set(
            c.strip().upper()
            for c in os.getenv("SUPPORTED_CURRENCIES", "USD,EUR,GBP").split(",")
            if c.strip()
        )
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")


@lru_cache
def get_settings() -> Settings:
    return Settings()
