"""P3/P4: outreach failures, reply edge cases, evaluation outcomes and manual review."""
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from app.db import get_session, utcnow
from app.models import ActivityEvent, DealerQuote, DealerReply, QuoteRequest
from app.schemas.dealer_quote import DealerQuote as Q
from app.services.outreach_service import run_outreach
from app.services.quote_service import evaluate_request, handle_dealer_reply
from tests.helpers import add_dealer, add_request, get_request, open_window_request, raw_email

ABC = ("ABC Motors", "sales@abc.com")
XYZ = ("XYZ Cars", "quotes@xyz.com")


def q(email, price, currency="USD", **kw):
    return Q(dealer_name=email.split("@")[0], dealer_email=email, vehicle="Toyota Corolla 2023",
             price=price, currency=currency, **kw)


async def events(request_id):
    async with get_session() as s:
        return [e.event_type for e in (await s.execute(
            select(ActivityEvent).where(ActivityEvent.request_id == request_id).order_by(ActivityEvent.id))).scalars()]


async def reply(request_id, sender, n, extracted):
    with patch("app.services.quote_service.OpenAIService.extract_quote", new=AsyncMock(return_value=extracted)):
        await handle_dealer_reply(raw_email(sender, f"m{n}@x.com", "quote"), request_id)


async def close_and_evaluate(request_id, notify=None):
    async with get_session() as s:
        r = await s.get(QuoteRequest, request_id)
        r.deadline = utcnow() - timedelta(seconds=1)
        await s.commit()
    with patch("app.services.quote_service.SendGridService.send_winner_notification",
               new=notify or AsyncMock(return_value="sg")):
        await evaluate_request(request_id)
    return await get_request(request_id)


# ------------------------------------------------------------------ outreach
async def test_outreach_without_active_dealers_fails_with_reason(configured_env):
    rid = await add_request()
    await run_outreach(rid)
    r = await get_request(rid)
    assert r.status == "FAILED"
    assert "NO_ACTIVE_DEALERS" in await events(rid)


async def test_outreach_without_openai_key_fails_cleanly():
    await add_dealer(*ABC)
    rid = await add_request()
    await run_outreach(rid)  # no OPENAI_API_KEY set
    assert (await get_request(rid)).status == "FAILED"
    assert "OUTREACH_DRAFT_FAILED" in await events(rid)


async def test_outreach_partial_send_failure_still_opens_window(configured_env):
    await add_dealer(*ABC)
    await add_dealer(*XYZ)
    rid = await add_request()
    with patch("app.services.outreach_service.OpenAIService.generate_dealer_email",
               new=AsyncMock(return_value="Hi {{dealer_name}}")), \
         patch("app.services.outreach_service.SendGridService.send_email",
               new=AsyncMock(side_effect=[RuntimeError("smtp down"), "sg-2"])):
        await run_outreach(rid)
    r = await get_request(rid)
    assert r.status == "OUTREACH_SENT" and r.deadline is not None
    ev = await events(rid)
    assert ev.count("OUTREACH_FAILED") == 1 and ev.count("OUTREACH_SENT") == 1


async def test_outreach_all_sends_fail(configured_env):
    await add_dealer(*ABC)
    rid = await add_request()
    with patch("app.services.outreach_service.OpenAIService.generate_dealer_email", new=AsyncMock(return_value="x")), \
         patch("app.services.outreach_service.SendGridService.send_email", new=AsyncMock(side_effect=RuntimeError("x"))):
        await run_outreach(rid)
    assert (await get_request(rid)).status == "FAILED"


async def test_outreach_runs_only_once(configured_env):
    await add_dealer(*ABC)
    rid = await open_window_request()
    with patch("app.services.outreach_service.SendGridService.send_email", new=AsyncMock()) as send:
        await run_outreach(rid)
    send.assert_not_awaited()


# ------------------------------------------------------------------- replies
async def test_reply_to_unknown_request_is_ignored(configured_env):
    await handle_dealer_reply(raw_email("a@b.com", "m@x", "hi"), "REQ-DOES-NOT-EXIST")


async def test_reply_from_unknown_sender_is_stored_and_flagged_then_invalid(configured_env):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "stranger@example.org", 1, q("stranger@example.org", 100))
    assert "REPLY_FROM_UNKNOWN_SENDER" in await events(rid)
    r = await close_and_evaluate(rid)
    assert r.status == "NO_VALID_QUOTES"
    async with get_session() as s:
        quote = (await s.execute(select(DealerQuote))).scalars().one()
    assert quote.status == "INVALID" and "not an active dealer" in quote.invalid_reason


async def test_late_reply_is_stored_but_not_compared(configured_env):
    await add_dealer(*ABC)
    await add_dealer(*XYZ)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21500))
    async with get_session() as s:
        r = await s.get(QuoteRequest, rid)
        r.deadline = utcnow() - timedelta(seconds=1)
        await s.commit()
    await reply(rid, "quotes@xyz.com", 2, q("quotes@xyz.com", 100))  # cheaper but late
    async with get_session() as s:
        late = (await s.execute(select(DealerReply).where(DealerReply.sender_email == "quotes@xyz.com"))).scalars().one()
    assert late.is_late
    r = await close_and_evaluate(rid)
    assert r.status == "NOTIFIED" and r.winner_dealer_email == "sales@abc.com"
    assert "REPLY_LATE" in await events(rid)


async def test_first_reply_moves_request_to_collecting(configured_env):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21500))
    assert (await get_request(rid)).status == "COLLECTING"


# ---------------------------------------------------------------- evaluation
async def test_no_replies_ends_in_no_valid_quotes(configured_env):
    rid = await open_window_request()
    r = await close_and_evaluate(rid)
    assert r.status == "NO_VALID_QUOTES" and r.closed_at is not None


async def test_unsupported_currency_is_invalid(configured_env):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 3_000_000, currency="JPY"))
    r = await close_and_evaluate(rid)
    assert r.status == "NO_VALID_QUOTES"


async def test_currency_is_normalized_before_comparison(configured_env):
    await add_dealer(*ABC)
    await add_dealer(*XYZ)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 20000, currency="GBP"))
    await reply(rid, "quotes@xyz.com", 2, q("quotes@xyz.com", 21000, currency="USD"))

    async def fake_normalize(price, currency):
        return price * 1.25 if currency == "GBP" else price  # GBP 20000 = USD 25000

    with patch("app.services.quote_service.normalize_price", new=fake_normalize):
        r = await close_and_evaluate(rid)
    assert r.winner_dealer_email == "quotes@xyz.com"
    assert "CURRENCY_NORMALIZED" in await events(rid)


async def test_tie_goes_to_needs_review_then_admin_picks_winner(configured_env, admin_client):
    await add_dealer(*ABC)
    await add_dealer(*XYZ)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21000))
    await reply(rid, "quotes@xyz.com", 2, q("quotes@xyz.com", 21000))
    r = await close_and_evaluate(rid)
    assert r.status == "NEEDS_REVIEW" and "Tie" in r.review_reason
    assert "TIE_DETECTED" in await events(rid)

    detail = (await admin_client.get(f"/api/admin/requests/{rid}")).json()
    assert {"pick_winner", "close_no_winner", "re_evaluate"} <= set(detail["allowed_actions"])
    xyz = next(qq for qq in detail["quotes"] if qq["dealer_email"] == "quotes@xyz.com")
    with patch("app.services.quote_service.SendGridService.send_winner_notification",
               new=AsyncMock(return_value="sg")) as notify:
        resolved = await admin_client.post(f"/api/admin/requests/{rid}/resolve",
                                           json={"action": "pick_winner", "quote_id": xyz["id"]})
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "NOTIFIED"
    notify.assert_awaited_once()
    async with get_session() as s:
        ev = (await s.execute(select(ActivityEvent).where(
            ActivityEvent.request_id == rid, ActivityEvent.event_type == "WINNER_SELECTED"))).scalars().one()
    assert ev.actor_type == "admin" and "picked by admin" in ev.summary


async def test_pick_winner_rejects_invalid_quote_and_wrong_stage(configured_env, admin_client):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21000))
    detail = (await admin_client.get(f"/api/admin/requests/{rid}")).json()
    bad = await admin_client.post(f"/api/admin/requests/{rid}/resolve",
                                  json={"action": "pick_winner", "quote_id": detail["quotes"][0]["id"]})
    assert bad.status_code == 409  # not in NEEDS_REVIEW


async def test_needs_review_quote_approve_with_correction_then_re_evaluate(configured_env, admin_client):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", None, currency=None, needs_review=True,
                                            review_reason="price is ambiguous"))
    r = await close_and_evaluate(rid)
    assert r.status == "NEEDS_REVIEW" and "manual review" in r.review_reason

    queue = (await admin_client.get("/api/admin/review-queue")).json()
    assert len(queue["requests"]) == 1 and len(queue["quotes"]) == 1
    assert queue["quotes"][0]["request_vehicle"] == "Toyota Corolla 2023"
    assert queue["quotes"][0]["reply_text"] == "quote"  # the dealer's cleaned reply, for the reviewer
    qid = queue["quotes"][0]["id"]
    bad = await admin_client.post(f"/api/admin/quotes/{qid}/review",
                                  json={"action": "approve", "corrections": {"dealer_email": "x@y.z"}})
    assert bad.status_code == 422
    ok = await admin_client.post(f"/api/admin/quotes/{qid}/review",
                                 json={"action": "approve", "corrections": {"price": 20500, "currency": "usd"},
                                       "note": "Confirmed by phone"})
    assert ok.status_code == 200 and ok.json()["review_state"] == "approved"
    again = await admin_client.post(f"/api/admin/quotes/{qid}/review", json={"action": "reject"})
    assert again.status_code == 409

    with patch("app.services.quote_service.SendGridService.send_winner_notification",
               new=AsyncMock(return_value="sg")):
        done = await admin_client.post(f"/api/admin/requests/{rid}/re-evaluate")
    assert done.json()["status"] == "NOTIFIED"
    assert done.json()["quotes"][0]["status"] == "WINNER"


async def test_rejected_quote_then_close_without_winner(configured_env, admin_client):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", None, currency=None, needs_review=True))
    await close_and_evaluate(rid)
    qid = (await admin_client.get("/api/admin/review-queue")).json()["quotes"][0]["id"]
    await admin_client.post(f"/api/admin/quotes/{qid}/review", json={"action": "reject"})
    closed = await admin_client.post(f"/api/admin/requests/{rid}/resolve",
                                     json={"action": "close_no_winner", "note": "no usable quotes"})
    assert closed.json()["status"] == "NO_VALID_QUOTES"


async def test_winner_dealer_deactivated_before_lookup_goes_to_review(configured_env):
    """Stage 20: if the CRM record is gone/inactive at notification time,
    don't email --- route to review."""
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21000))
    with patch("app.services.quote_service.crm_service.find_dealer_by_email", new=AsyncMock(return_value=None)):
        r = await close_and_evaluate(rid)
    assert r.status == "NEEDS_REVIEW"
    assert "DEALER_LOOKUP_NOT_FOUND" in await events(rid)


async def test_notification_failure_goes_to_review(configured_env):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21000))
    r = await close_and_evaluate(rid, notify=AsyncMock(side_effect=RuntimeError("sendgrid 500")))
    assert r.status == "NEEDS_REVIEW" and "notification" in r.review_reason.lower()
    assert "NOTIFICATION_FAILED" in await events(rid)


async def test_unexpected_evaluation_error_marks_failed_and_logs(configured_env):
    await add_dealer(*ABC)
    rid = await open_window_request()
    await reply(rid, "sales@abc.com", 1, q("sales@abc.com", 21000))
    with patch("app.services.quote_service.select_winner", side_effect=RuntimeError("boom")):
        r = await close_and_evaluate(rid)
    assert r.status == "FAILED"
    assert "ERROR" in await events(rid)
