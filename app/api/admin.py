"""
Admin CRM API (CRM_SPEC.md §6.2, §6.3). Every route requires an admin
session (require_admin). web/ only ever talks to these endpoints.
"""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db import get_db, utcnow
from app.models import (
    ActivityEvent,
    AdminUser,
    Contact,
    Dealer,
    DealerQuote,
    DealerReply,
    OutboundEmail,
    QuoteRequest,
)
from app.schemas.crm import (
    BoardColumn,
    CancelIn,
    ContactIn,
    ContactOut,
    ContactPatch,
    DealerIn,
    DealerOut,
    DealerPatch,
    EventOut,
    IntakeAccepted,
    IntakeRequestIn,
    NoteIn,
    OutboundEmailOut,
    ReplyOut,
    Page,
    QuoteOut,
    QuoteReviewIn,
    RequestDetail,
    RequestSummary,
    ResolveIn,
    ReviewQueue,
    ReviewQuoteOut,
    Stats,
)
from app.services import crm_service, quote_service
from app.services.outreach_service import run_outreach
from app.services.pipeline import ALL_STAGES, BOARD_COLUMNS, InvalidTransitionError, Stage, can_transition, transition_stage
from app.services.timeline import record_event

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

MAX_PAGE_SIZE = 100


def _like(q: str) -> str:
    return f"%{q.strip().lower()}%"


# ---------------------------------------------------------------- helpers
async def _summaries(session: AsyncSession, requests: list[QuoteRequest]) -> list[RequestSummary]:
    if not requests:
        return []
    ids = [r.request_id for r in requests]
    reply_counts = dict((await session.execute(
        select(DealerReply.request_id, func.count()).where(DealerReply.request_id.in_(ids))
        .group_by(DealerReply.request_id)
    )).all())
    best: dict[str, tuple[float, str | None]] = {}
    rows = await session.execute(
        select(DealerQuote.request_id, DealerQuote.price, DealerQuote.currency, DealerQuote.normalized_price)
        .where(DealerQuote.request_id.in_(ids), DealerQuote.price.is_not(None),
               DealerQuote.status.in_(("EXTRACTED", "VALIDATED", "WINNER", "NOT_WINNER")))
    )
    for request_id, price, currency, normalized in rows.all():
        key = normalized if normalized is not None else price
        if request_id not in best or key < best[request_id][2]:
            best[request_id] = (price, currency, key)  # type: ignore[assignment]
    return [
        RequestSummary(
            request_id=r.request_id, contact_id=r.contact_id, customer_name=r.customer_name,
            vehicle=r.vehicle, status=r.status, source=r.source, created_at=r.created_at,
            deadline=r.deadline, reply_count=reply_counts.get(r.request_id, 0),
            best_price=best[r.request_id][0] if r.request_id in best else None,
            best_currency=best[r.request_id][1] if r.request_id in best else None,
            review_reason=r.review_reason,
        )
        for r in requests
    ]


def _allowed_actions(r: QuoteRequest) -> list[str]:
    actions = ["add_note"]
    if can_transition(r.status, Stage.CANCELLED):
        actions.append("cancel")
    if r.status == Stage.NEEDS_REVIEW or (r.status == Stage.FAILED and r.outreach_sent_at is not None):
        actions.append("re_evaluate")
    if r.status == Stage.NEEDS_REVIEW:
        actions += ["pick_winner", "close_no_winner"]
    return actions


async def _get_request(session: AsyncSession, request_id: str) -> QuoteRequest:
    r = await session.get(QuoteRequest, request_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return r


def _events_query(**where):
    stmt = select(ActivityEvent)
    for col, value in where.items():
        stmt = stmt.where(getattr(ActivityEvent, col) == value)
    return stmt.order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id.desc())


async def _page(session, stmt, page: int, page_size: int):
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = (await session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return list(rows), total or 0


# --------------------------------------------------------------- contacts
async def _contact_out(session, c: Contact) -> ContactOut:
    count = await session.scalar(select(func.count()).where(QuoteRequest.contact_id == c.id))
    out = ContactOut.model_validate(c)
    out.request_count = count or 0
    return out


@router.get("/contacts", response_model=Page[ContactOut])
async def list_contacts(q: str | None = None, page: int = Query(1, ge=1),
                        page_size: int = Query(25, ge=1, le=MAX_PAGE_SIZE),
                        session: AsyncSession = Depends(get_db)):
    stmt = select(Contact).order_by(Contact.created_at.desc())
    if q:
        stmt = stmt.where(or_(func.lower(Contact.full_name).like(_like(q)),
                              func.lower(Contact.email).like(_like(q)),
                              Contact.phone.like(f"%{q.strip()}%")))
    rows, total = await _page(session, stmt, page, page_size)
    return Page(items=[await _contact_out(session, c) for c in rows], total=total, page=page, page_size=page_size)


@router.post("/contacts", response_model=ContactOut, status_code=201)
async def create_contact(body: ContactIn, admin: AdminUser = Depends(require_admin),
                         session: AsyncSession = Depends(get_db)):
    contact = Contact(full_name=body.full_name.strip(), email=body.email.lower(), phone=body.phone,
                      notes=body.notes, source="admin")
    session.add(contact)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A contact with this email already exists")
    record_event(session, "CONTACT_CREATED", f"Contact created: {contact.full_name}", actor_type="admin",
                 actor_admin_id=admin.id, contact_id=contact.id, data={"source": "admin"})
    await session.commit()
    return await _contact_out(session, contact)


@router.get("/contacts/{contact_id}")
async def get_contact(contact_id: str, session: AsyncSession = Depends(get_db)):
    c = await session.get(Contact, contact_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contact not found")
    reqs = (await session.execute(
        select(QuoteRequest).where(QuoteRequest.contact_id == c.id).order_by(QuoteRequest.created_at.desc())
    )).scalars().all()
    return {"contact": await _contact_out(session, c), "requests": await _summaries(session, list(reqs))}


@router.patch("/contacts/{contact_id}", response_model=ContactOut)
async def update_contact(contact_id: str, body: ContactPatch, admin: AdminUser = Depends(require_admin),
                         session: AsyncSession = Depends(get_db)):
    c = await session.get(Contact, contact_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contact not found")
    changes = body.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    changed = {}
    for field, value in changes.items():
        if value is not None and getattr(c, field) != value:
            changed[field] = {"from": getattr(c, field), "to": value}
            setattr(c, field, value)
    if changed:
        record_event(session, "CONTACT_UPDATED", f"Contact updated: {', '.join(changed)}", actor_type="admin",
                     actor_admin_id=admin.id, contact_id=c.id,
                     data={k: v for k, v in changed.items() if k != "notes"})
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A contact with this email already exists")
    return await _contact_out(session, c)


@router.get("/contacts/{contact_id}/timeline", response_model=list[EventOut])
async def contact_timeline(contact_id: str, session: AsyncSession = Depends(get_db)):
    req_ids = select(QuoteRequest.request_id).where(QuoteRequest.contact_id == contact_id)
    stmt = select(ActivityEvent).where(or_(ActivityEvent.contact_id == contact_id,
                                           ActivityEvent.request_id.in_(req_ids)))
    stmt = stmt.order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id.desc()).limit(500)
    return (await session.execute(stmt)).scalars().all()


# ---------------------------------------------------------------- dealers
@router.get("/dealers", response_model=Page[DealerOut])
async def list_dealers(q: str | None = None, status_: str | None = Query(None, alias="status"),
                       page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=MAX_PAGE_SIZE),
                       session: AsyncSession = Depends(get_db)):
    stmt = select(Dealer).order_by(Dealer.name)
    if status_ in ("active", "inactive"):
        stmt = stmt.where(Dealer.status == status_)
    if q:
        stmt = stmt.where(or_(func.lower(Dealer.name).like(_like(q)), func.lower(Dealer.sales_email).like(_like(q))))
    rows, total = await _page(session, stmt, page, page_size)
    return Page(items=[DealerOut.model_validate(d) for d in rows], total=total, page=page, page_size=page_size)


def _clean_makes(makes):
    if makes is None:
        return None
    seen: dict[str, str] = {}
    for m in makes:
        m = (m or "").strip()
        if m and m.lower() not in seen:
            seen[m.lower()] = m  # first spelling wins
    return sorted(seen.values(), key=str.lower) or None


@router.post("/dealers", response_model=DealerOut, status_code=201)
async def create_dealer(body: DealerIn, admin: AdminUser = Depends(require_admin),
                        session: AsyncSession = Depends(get_db)):
    dealer = Dealer(name=body.name.strip(), sales_email=body.sales_email.lower(), contact_name=body.contact_name,
                    phone=body.phone, address=body.address, makes=_clean_makes(body.makes), notes=body.notes)
    session.add(dealer)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A dealer with this sales email already exists")
    record_event(session, "DEALER_CREATED", f"Dealer added: {dealer.name}", actor_type="admin",
                 actor_admin_id=admin.id, dealer_id=dealer.id)
    await session.commit()
    return dealer


@router.get("/dealers/{dealer_id}")
async def get_dealer(dealer_id: str, session: AsyncSession = Depends(get_db)):
    d = await session.get(Dealer, dealer_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dealer not found")
    quotes = (await session.execute(
        select(DealerQuote).where(DealerQuote.dealer_id == d.id).order_by(DealerQuote.id.desc()).limit(50)
    )).scalars().all()
    wins = await session.scalar(select(func.count()).where(QuoteRequest.winner_dealer_id == d.id))
    return {"dealer": DealerOut.model_validate(d), "recent_quotes": [QuoteOut.model_validate(q) for q in quotes],
            "wins": wins or 0, "quote_count": len(quotes)}


@router.patch("/dealers/{dealer_id}", response_model=DealerOut)
async def update_dealer(dealer_id: str, body: DealerPatch, admin: AdminUser = Depends(require_admin),
                        session: AsyncSession = Depends(get_db)):
    d = await session.get(Dealer, dealer_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dealer not found")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("sales_email"):
        changes["sales_email"] = changes["sales_email"].lower()
    if "makes" in changes:
        changes["makes"] = _clean_makes(changes["makes"])
    changed = []
    for field, value in changes.items():
        if field in ("name", "sales_email") and value is None:
            continue
        if getattr(d, field) != value:
            setattr(d, field, value)
            changed.append(field)
    if changed:
        record_event(session, "DEALER_UPDATED", f"Dealer updated: {', '.join(changed)}", actor_type="admin",
                     actor_admin_id=admin.id, dealer_id=d.id, data={"fields": changed})
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A dealer with this sales email already exists")
    return d


async def _set_dealer_status(dealer_id: str, new_status: str, admin: AdminUser, session: AsyncSession):
    d = await session.get(Dealer, dealer_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dealer not found")
    if d.status != new_status:
        d.status = new_status
        event = "DEALER_DEACTIVATED" if new_status == "inactive" else "DEALER_REACTIVATED"
        record_event(session, event, f"{d.name} is now {new_status}", actor_type="admin",
                     actor_admin_id=admin.id, dealer_id=d.id)
        await session.commit()
    return d


@router.post("/dealers/{dealer_id}/deactivate", response_model=DealerOut)
async def deactivate_dealer(dealer_id: str, admin: AdminUser = Depends(require_admin),
                            session: AsyncSession = Depends(get_db)):
    return await _set_dealer_status(dealer_id, "inactive", admin, session)


@router.post("/dealers/{dealer_id}/reactivate", response_model=DealerOut)
async def reactivate_dealer(dealer_id: str, admin: AdminUser = Depends(require_admin),
                            session: AsyncSession = Depends(get_db)):
    return await _set_dealer_status(dealer_id, "active", admin, session)


@router.get("/dealers/{dealer_id}/timeline", response_model=list[EventOut])
async def dealer_timeline(dealer_id: str, session: AsyncSession = Depends(get_db)):
    return (await session.execute(_events_query(dealer_id=dealer_id).limit(500))).scalars().all()


# --------------------------------------------------------------- pipeline
@router.get("/pipeline", response_model=list[BoardColumn])
async def pipeline_board(per_column: int = Query(50, ge=1, le=200), session: AsyncSession = Depends(get_db)):
    columns = []
    for key, title, stages in BOARD_COLUMNS:
        base = select(QuoteRequest).where(QuoteRequest.status.in_(stages))
        count = await session.scalar(select(func.count()).select_from(base.subquery()))
        order = QuoteRequest.updated_at.desc() if key in ("done", "closed") else QuoteRequest.created_at.asc()
        rows = (await session.execute(base.order_by(order).limit(per_column))).scalars().all()
        columns.append(BoardColumn(key=key, title=title, stages=list(stages), count=count or 0,
                                   cards=await _summaries(session, list(rows))))
    return columns


@router.get("/requests", response_model=Page[RequestSummary])
async def list_requests(stage: str | None = None, q: str | None = None, page: int = Query(1, ge=1),
                        page_size: int = Query(25, ge=1, le=MAX_PAGE_SIZE), session: AsyncSession = Depends(get_db)):
    stmt = select(QuoteRequest).order_by(QuoteRequest.created_at.desc())
    if stage:
        stages = [s for s in stage.split(",") if s in ALL_STAGES]
        stmt = stmt.where(QuoteRequest.status.in_(stages))
    if q:
        stmt = stmt.where(or_(func.lower(QuoteRequest.request_id).like(_like(q)),
                              func.lower(QuoteRequest.customer_name).like(_like(q)),
                              func.lower(QuoteRequest.customer_email).like(_like(q)),
                              func.lower(QuoteRequest.vehicle).like(_like(q))))
    rows, total = await _page(session, stmt, page, page_size)
    return Page(items=await _summaries(session, rows), total=total, page=page, page_size=page_size)


@router.post("/requests", response_model=IntakeAccepted, status_code=201)
async def admin_create_request(body: IntakeRequestIn, background_tasks: BackgroundTasks,
                               admin: AdminUser = Depends(require_admin), session: AsyncSession = Depends(get_db)):
    """Q-8: admin creates a request for a phone/walk-in customer --- same
    validation and the same pipeline as the public form."""
    r = await crm_service.create_quote_request(
        session, full_name=body.full_name, email=body.email, phone=body.phone,
        vehicle_make=body.vehicle_make, vehicle_model=body.vehicle_model, vehicle_year=body.vehicle_year,
        trim=body.trim, vehicle_condition=body.vehicle_condition, preferred_colour=body.preferred_colour,
        needed_by=body.needed_by, required_features=body.required_features, budget=body.budget,
        budget_currency=body.budget_currency, other_requirements=body.other_requirements,
        consent=body.consent, source="admin", actor_admin_id=admin.id,
    )
    await session.commit()
    background_tasks.add_task(run_outreach, r.request_id)
    return IntakeAccepted(reference=r.request_id)


@router.get("/requests/{request_id}", response_model=RequestDetail)
async def request_detail(request_id: str, session: AsyncSession = Depends(get_db)):
    r = await _get_request(session, request_id)
    detail = RequestDetail.model_validate(r)
    detail.allowed_actions = _allowed_actions(r)
    detail.outbound_emails = [OutboundEmailOut.model_validate(x) for x in (await session.execute(
        select(OutboundEmail).where(OutboundEmail.request_id == request_id).order_by(OutboundEmail.created_at)
    )).scalars().all()]
    detail.replies = [ReplyOut.model_validate(x) for x in (await session.execute(
        select(DealerReply).where(DealerReply.request_id == request_id).order_by(DealerReply.received_at)
    )).scalars().all()]
    detail.quotes = [QuoteOut.model_validate(x) for x in (await session.execute(
        select(DealerQuote).where(DealerQuote.request_id == request_id).order_by(DealerQuote.id)
    )).scalars().all()]
    return detail


@router.get("/requests/{request_id}/timeline", response_model=list[EventOut])
async def request_timeline(request_id: str, session: AsyncSession = Depends(get_db)):
    await _get_request(session, request_id)
    return (await session.execute(_events_query(request_id=request_id).limit(500))).scalars().all()


@router.post("/requests/{request_id}/notes", response_model=EventOut, status_code=201)
async def add_note(request_id: str, body: NoteIn, admin: AdminUser = Depends(require_admin),
                   session: AsyncSession = Depends(get_db)):
    r = await _get_request(session, request_id)
    event = record_event(session, "NOTE_ADDED", body.text.strip()[:500], actor_type="admin", actor_admin_id=admin.id,
                         request_id=r.request_id, contact_id=r.contact_id, data={"text": body.text.strip()})
    await session.commit()
    return event


@router.post("/requests/{request_id}/cancel", response_model=RequestDetail)
async def cancel_request(request_id: str, body: CancelIn, admin: AdminUser = Depends(require_admin),
                         session: AsyncSession = Depends(get_db)):
    r = await _get_request(session, request_id)
    try:
        record_event(session, "REQUEST_CANCELLED", "Request cancelled" + (f": {body.reason}" if body.reason else ""),
                     actor_type="admin", actor_admin_id=admin.id, request_id=r.request_id, contact_id=r.contact_id)
        await transition_stage(session, r, Stage.CANCELLED, actor_type="admin", actor_admin_id=admin.id,
                               reason=body.reason)
    except InvalidTransitionError as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    await session.commit()
    return await request_detail(request_id, session)


@router.post("/requests/{request_id}/re-evaluate", response_model=RequestDetail)
async def re_evaluate(request_id: str, admin: AdminUser = Depends(require_admin),
                      session: AsyncSession = Depends(get_db)):
    await _get_request(session, request_id)
    try:
        await quote_service.re_evaluate(request_id, admin_id=admin.id)
    except (InvalidTransitionError, quote_service.ReviewActionError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    session.expire_all()
    return await request_detail(request_id, session)


@router.post("/requests/{request_id}/resolve", response_model=RequestDetail)
async def resolve(request_id: str, body: ResolveIn, admin: AdminUser = Depends(require_admin),
                  session: AsyncSession = Depends(get_db)):
    r = await _get_request(session, request_id)
    try:
        if body.action == "pick_winner":
            if body.quote_id is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "quote_id is required")
            await quote_service.resolve_pick_winner(request_id, body.quote_id, admin_id=admin.id)
        else:
            await quote_service.resolve_close_no_winner(session, r, admin_id=admin.id, note=body.note)
            await session.commit()
    except (InvalidTransitionError, quote_service.ReviewActionError) as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    session.expire_all()
    return await request_detail(request_id, session)


# ---------------------------------------------------------- manual review
@router.get("/review-queue", response_model=ReviewQueue)
async def review_queue(session: AsyncSession = Depends(get_db)):
    reqs = (await session.execute(
        select(QuoteRequest).where(QuoteRequest.status == Stage.NEEDS_REVIEW).order_by(QuoteRequest.updated_at)
    )).scalars().all()
    rows = (await session.execute(
        select(DealerQuote, QuoteRequest.vehicle, DealerReply.clean_text)
        .join(QuoteRequest, QuoteRequest.request_id == DealerQuote.request_id)
        .outerjoin(DealerReply, DealerReply.id == DealerQuote.reply_id)
        .where(DealerQuote.review_state == "pending").order_by(DealerQuote.id)
    )).all()
    quotes = []
    for q, vehicle, text in rows:
        item = ReviewQuoteOut.model_validate(q)
        item.request_vehicle = vehicle
        item.reply_text = text
        quotes.append(item)
    return ReviewQueue(requests=await _summaries(session, list(reqs)), quotes=quotes)


@router.post("/quotes/{quote_id}/review", response_model=QuoteOut)
async def review_quote(quote_id: int, body: QuoteReviewIn, admin: AdminUser = Depends(require_admin),
                       session: AsyncSession = Depends(get_db)):
    try:
        quote = await quote_service.review_quote(session, quote_id, action=body.action, admin_id=admin.id,
                                                 corrections=body.corrections, note=body.note)
    except quote_service.ReviewActionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    await session.commit()
    return quote


@router.get("/stats", response_model=Stats)
async def stats(session: AsyncSession = Depends(get_db)):
    rows = (await session.execute(select(QuoteRequest.status, func.count()).group_by(QuoteRequest.status))).all()
    by_stage = {s: 0 for s in ALL_STAGES}
    by_stage.update(dict(rows))
    open_stages = (Stage.NEW, Stage.OUTREACH_SENT, Stage.COLLECTING, Stage.WINDOW_CLOSED, Stage.EVALUATING,
                   Stage.NEEDS_REVIEW, Stage.WINNER_SELECTED)
    pending = await session.scalar(select(func.count()).where(DealerQuote.review_state == "pending"))
    replies = await session.scalar(select(func.count()).where(DealerReply.received_at >= utcnow() - timedelta(hours=24)))
    return Stats(by_stage=by_stage, open_requests=sum(by_stage[s] for s in open_stages),
                 needs_review=by_stage[Stage.NEEDS_REVIEW], pending_quote_reviews=pending or 0,
                 replies_last_24h=replies or 0)
