"""P1: stages, transition_stage(), timeline, migrations."""
import pathlib
import re

import pytest
from sqlalchemy import select

from app.db import get_session
from app.models import ActivityEvent, QuoteRequest
from app.services.pipeline import (
    ALL_STAGES,
    ALLOWED_TRANSITIONS,
    BOARD_COLUMNS,
    InvalidTransitionError,
    Stage,
    can_transition,
    transition_stage,
)
from app.services.timeline import UnknownEventTypeError, record_event
from tests.helpers import add_request

APP_DIR = pathlib.Path(__file__).resolve().parent.parent / "app"


def test_every_stage_has_a_transition_entry_and_a_board_column():
    assert set(ALLOWED_TRANSITIONS) == set(ALL_STAGES)
    on_board = [s for _, _, stages in BOARD_COLUMNS for s in stages]
    assert sorted(on_board) == sorted(ALL_STAGES)


@pytest.mark.parametrize("stage", [Stage.NOTIFIED, Stage.NO_VALID_QUOTES, Stage.CANCELLED])
def test_terminal_stages_have_no_exits(stage):
    assert ALLOWED_TRANSITIONS[stage] == frozenset()


def test_can_transition_examples():
    assert can_transition(Stage.NEW, Stage.OUTREACH_SENT)
    assert not can_transition(Stage.NEW, Stage.WINNER_SELECTED)
    assert not can_transition(Stage.NOTIFIED, Stage.CANCELLED)


async def test_transition_updates_stage_and_writes_timeline_event():
    request_id = await add_request()
    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        await transition_stage(s, r, Stage.CANCELLED, actor_type="admin", reason="customer changed mind")
        await s.commit()
        assert r.status == Stage.CANCELLED
        assert r.closed_at is not None
        event = (await s.execute(select(ActivityEvent).where(
            ActivityEvent.request_id == request_id, ActivityEvent.event_type == "STAGE_CHANGED"))).scalars().one()
    assert event.data == {"from": "NEW", "to": "CANCELLED", "reason": "customer changed mind"}
    assert event.actor_type == "admin"


async def test_invalid_transition_raises_and_changes_nothing():
    request_id = await add_request()
    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        with pytest.raises(InvalidTransitionError):
            await transition_stage(s, r, Stage.NOTIFIED)
        assert r.status == Stage.NEW


async def test_failed_to_evaluating_requires_outreach_sent():
    request_id = await add_request(stage=Stage.FAILED)
    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        with pytest.raises(InvalidTransitionError):
            await transition_stage(s, r, Stage.EVALUATING)


async def test_needs_review_sets_and_clears_review_reason():
    request_id = await add_request(stage=Stage.EVALUATING)
    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        await transition_stage(s, r, Stage.NEEDS_REVIEW, reason="Tie")
        assert r.review_reason == "Tie"
        await transition_stage(s, r, Stage.EVALUATING)
        assert r.review_reason is None


def test_only_pipeline_module_writes_request_status():
    """CRM rule: every stage change goes through transition_stage()."""
    offenders = []
    for path in APP_DIR.rglob("*.py"):
        if path.name == "pipeline.py":
            continue
        for lineno, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"\b(request|r|record|quote_request)\.status\s*=[^=]", line):
                offenders.append(f"{path.relative_to(APP_DIR)}:{lineno}")
    assert offenders == []


async def test_record_event_rejects_unknown_types():
    async with get_session() as s:
        with pytest.raises(UnknownEventTypeError):
            record_event(s, "SOMETHING_MADE_UP", "x")
        with pytest.raises(ValueError):
            record_event(s, "NOTE_ADDED", "x", actor_type="robot")


def test_alembic_migrations_match_models(tmp_path, monkeypatch):
    """`alembic upgrade head` on an empty SQLite DB must produce exactly
    the models' schema (no drift), and downgrade must work."""
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    from app.db import Base, _alembic_config
    from app.utils.config import get_settings

    db = tmp_path / "mig.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db}")
    get_settings.cache_clear()
    cfg = _alembic_config()
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    engine = create_engine(f"sqlite:///{db}")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine.dispose()
