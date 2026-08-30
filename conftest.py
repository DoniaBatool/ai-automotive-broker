import sys
from pathlib import Path

# Ensure the project root (containing the `app` package) is importable
# regardless of how pytest is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

from app.utils.config import get_settings


@pytest.fixture(autouse=True)
async def _fresh_test_database(monkeypatch, tmp_path):
    """Every test gets its own empty SQLite file, so tests never see
    another test's data and never touch the real automotive_broker.db.
    app/db.py caches an engine/session-factory per database URL, so a
    distinct URL here is all that's needed --- no manual engine reset."""
    db_path = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path}")
    get_settings.cache_clear()

    from app.db import init_db

    await init_db()

    yield

    get_settings.cache_clear()
