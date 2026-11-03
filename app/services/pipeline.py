"""
Request pipeline stages (CRM_SPEC.md §5).

`transition_stage()` is the ONE function allowed to change
`quote_requests.status`. It validates the move against
ALLOWED_TRANSITIONS, updates the row (closed_at / review_reason) and
writes a STAGE_CHANGED timeline event in the same transaction.
tests/test_pipeline.py asserts no other module writes `.status = ` on a
QuoteRequest.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.models import QuoteRequest
from app.services.timeline import record_event


class Stage:
    NEW = "NEW"
    OUTREACH_SENT = "OUTREACH_SENT"
    COLLECTING = "COLLECTING"
    WINDOW_CLOSED = "WINDOW_CLOSED"
    EVALUATING = "EVALUATING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    WINNER_SELECTED = "WINNER_SELECTED"
    NOTIFIED = "NOTIFIED"
    NO_VALID_QUOTES = "NO_VALID_QUOTES"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


ALL_STAGES = (
    Stage.NEW, Stage.OUTREACH_SENT, Stage.COLLECTING, Stage.WINDOW_CLOSED, Stage.EVALUATING,
    Stage.NEEDS_REVIEW, Stage.WINNER_SELECTED, Stage.NOTIFIED, Stage.NO_VALID_QUOTES,
    Stage.CANCELLED, Stage.FAILED,
)

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    Stage.NEW: frozenset({Stage.OUTREACH_SENT, Stage.FAILED, Stage.CANCELLED}),
    Stage.OUTREACH_SENT: frozenset({Stage.COLLECTING, Stage.WINDOW_CLOSED, Stage.FAILED, Stage.CANCELLED}),
    Stage.COLLECTING: frozenset({Stage.WINDOW_CLOSED, Stage.FAILED, Stage.CANCELLED}),
    Stage.WINDOW_CLOSED: frozenset({Stage.EVALUATING}),
    Stage.EVALUATING: frozenset({
        Stage.WINNER_SELECTED, Stage.NEEDS_REVIEW, Stage.NO_VALID_QUOTES, Stage.FAILED,
    }),
    Stage.NEEDS_REVIEW: frozenset({
        Stage.WINNER_SELECTED, Stage.NO_VALID_QUOTES, Stage.EVALUATING, Stage.CANCELLED,
    }),
    Stage.WINNER_SELECTED: frozenset({Stage.NOTIFIED, Stage.NEEDS_REVIEW, Stage.FAILED}),
    Stage.FAILED: frozenset({Stage.EVALUATING, Stage.CANCELLED}),
    Stage.NOTIFIED: frozenset(),
    Stage.NO_VALID_QUOTES: frozenset(),
    Stage.CANCELLED: frozenset(),
}

TERMINAL_STAGES = frozenset({Stage.NOTIFIED, Stage.NO_VALID_QUOTES, Stage.CANCELLED})
CLOSING_STAGES = frozenset({Stage.NOTIFIED, Stage.NO_VALID_QUOTES, Stage.CANCELLED, Stage.FAILED})

# Kanban columns for the admin board (CRM_SPEC §5.1)
BOARD_COLUMNS: list[tuple[str, str, tuple[str, ...]]] = [
    ("new", "New", (Stage.NEW,)),
    ("collecting", "Collecting", (Stage.OUTREACH_SENT, Stage.COLLECTING)),
    ("evaluating", "Evaluating", (Stage.WINDOW_CLOSED, Stage.EVALUATING)),
    ("needs_review", "Needs review", (Stage.NEEDS_REVIEW,)),
    ("winner_selected", "Winner selected", (Stage.WINNER_SELECTED,)),
    ("done", "Done", (Stage.NOTIFIED,)),
    ("closed", "Closed", (Stage.NO_VALID_QUOTES, Stage.CANCELLED, Stage.FAILED)),
]


class InvalidTransitionError(Exception):
    def __init__(self, from_stage: str, to_stage: str):
        super().__init__(f"Cannot move a request from {from_stage} to {to_stage}")
        self.from_stage = from_stage
        self.to_stage = to_stage


def can_transition(from_stage: str, to_stage: str) -> bool:
    return to_stage in ALLOWED_TRANSITIONS.get(from_stage, frozenset())


async def transition_stage(
    session: AsyncSession,
    request: QuoteRequest,
    to_stage: str,
    *,
    actor_type: str = "system",
    actor_admin_id: str | None = None,
    reason: str | None = None,
) -> None:
    """Move `request` to `to_stage` (caller commits). Raises
    InvalidTransitionError for a move not in ALLOWED_TRANSITIONS.

    FAILED -> EVALUATING (admin retry) is only allowed once outreach was
    actually sent (CRM_SPEC §5.2)."""
    from_stage = request.status
    if not can_transition(from_stage, to_stage):
        raise InvalidTransitionError(from_stage, to_stage)
    if from_stage == Stage.FAILED and to_stage == Stage.EVALUATING and request.outreach_sent_at is None:
        raise InvalidTransitionError(from_stage, to_stage)

    request.status = to_stage
    if to_stage == Stage.NEEDS_REVIEW:
        request.review_reason = reason
    elif from_stage == Stage.NEEDS_REVIEW:
        request.review_reason = None
    if to_stage in CLOSING_STAGES:
        request.closed_at = utcnow()
    elif from_stage in CLOSING_STAGES:
        request.closed_at = None

    record_event(
        session,
        "STAGE_CHANGED",
        f"Stage {from_stage} → {to_stage}" + (f": {reason}" if reason else ""),
        actor_type=actor_type,
        actor_admin_id=actor_admin_id,
        request_id=request.request_id,
        contact_id=request.contact_id,
        data={"from": from_stage, "to": to_stage, "reason": reason},
    )
