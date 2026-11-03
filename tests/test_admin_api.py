"""P2: admin CRM API --- contacts, dealers, pipeline board, request detail, timeline, notes, cancel."""
from unittest.mock import AsyncMock, patch

from tests.helpers import add_dealer, add_request, open_window_request

DEALER = {"name": "Example Motors", "sales_email": "Quotes@Example-Motors.com", "makes": ["Toyota", " toyota ", "Honda"]}


async def test_dealer_crud_and_status_changes(admin_client):
    created = await admin_client.post("/api/admin/dealers", json=DEALER)
    assert created.status_code == 201, created.text
    d = created.json()
    assert d["sales_email"] == "quotes@example-motors.com" and d["status"] == "active"
    assert d["makes"] == ["Honda", "Toyota"]  # trimmed + de-duplicated (case kept)
    dup = await admin_client.post("/api/admin/dealers", json=DEALER)
    assert dup.status_code == 409

    patched = await admin_client.patch(f"/api/admin/dealers/{d['id']}", json={"phone": "+44 20 7946 0000"})
    assert patched.json()["phone"] == "+44 20 7946 0000"
    off = await admin_client.post(f"/api/admin/dealers/{d['id']}/deactivate")
    assert off.json()["status"] == "inactive"
    listed = (await admin_client.get("/api/admin/dealers?status=active")).json()
    assert listed["total"] == 0
    on = await admin_client.post(f"/api/admin/dealers/{d['id']}/reactivate")
    assert on.json()["status"] == "active"
    timeline = (await admin_client.get(f"/api/admin/dealers/{d['id']}/timeline")).json()
    assert [e["event_type"] for e in timeline] == ["DEALER_REACTIVATED", "DEALER_DEACTIVATED",
                                                    "DEALER_UPDATED", "DEALER_CREATED"]
    detail = (await admin_client.get(f"/api/admin/dealers/{d['id']}")).json()
    assert detail["dealer"]["name"] == "Example Motors" and detail["wins"] == 0
    assert (await admin_client.get("/api/admin/dealers/nope")).status_code == 404


async def test_dealer_validation(admin_client):
    r = await admin_client.post("/api/admin/dealers", json={"name": "", "sales_email": "bad"})
    assert r.status_code == 422


async def test_contacts_crud_search_and_timeline(admin_client):
    r = await admin_client.post("/api/admin/contacts", json={"full_name": "Sam Example", "email": "sam@example.com"})
    assert r.status_code == 201
    cid = r.json()["id"]
    assert (await admin_client.post("/api/admin/contacts",
                                    json={"full_name": "Sam Again", "email": "SAM@example.com"})).status_code == 409
    await admin_client.patch(f"/api/admin/contacts/{cid}", json={"phone": "+1 555 010 1111"})
    search = (await admin_client.get("/api/admin/contacts?q=sam")).json()
    assert search["total"] == 1 and search["items"][0]["phone"] == "+1 555 010 1111"
    assert (await admin_client.get("/api/admin/contacts?q=zzz")).json()["total"] == 0
    detail = (await admin_client.get(f"/api/admin/contacts/{cid}")).json()
    assert detail["contact"]["email"] == "sam@example.com" and detail["requests"] == []
    events = [e["event_type"] for e in (await admin_client.get(f"/api/admin/contacts/{cid}/timeline")).json()]
    assert events == ["CONTACT_UPDATED", "CONTACT_CREATED"]


async def test_pipeline_board_groups_requests_into_columns(admin_client):
    await add_request(email="a@example.com")
    await open_window_request(email="b@example.com")
    await add_request(email="c@example.com", stage="NEEDS_REVIEW")
    board = {c["key"]: c for c in (await admin_client.get("/api/admin/pipeline")).json()}
    assert [k for k in board] == ["new", "collecting", "evaluating", "needs_review",
                                  "winner_selected", "done", "closed"]
    assert board["new"]["count"] == 1 and board["collecting"]["count"] == 1 and board["needs_review"]["count"] == 1
    assert board["new"]["cards"][0]["vehicle"] == "Toyota Corolla 2023"
    stats = (await admin_client.get("/api/admin/stats")).json()
    assert stats["open_requests"] == 3 and stats["needs_review"] == 1


async def test_request_list_filters_and_detail(admin_client):
    rid = await add_request(email="d@example.com", make="Ford", model="Focus")
    await add_request(email="e@example.com")
    assert (await admin_client.get("/api/admin/requests?q=focus")).json()["total"] == 1
    assert (await admin_client.get("/api/admin/requests?stage=NEW")).json()["total"] == 2
    assert (await admin_client.get("/api/admin/requests?stage=NOTIFIED")).json()["total"] == 0
    detail = (await admin_client.get(f"/api/admin/requests/{rid}")).json()
    assert detail["vehicle"] == "Ford Focus 2023"
    assert set(detail["allowed_actions"]) == {"add_note", "cancel"}
    assert (await admin_client.get("/api/admin/requests/REQ-NOPE")).status_code == 404


async def test_notes_and_cancel_are_on_the_timeline(admin_client):
    rid = await add_request()
    note = await admin_client.post(f"/api/admin/requests/{rid}/notes", json={"text": "Customer prefers a call"})
    assert note.status_code == 201
    cancelled = await admin_client.post(f"/api/admin/requests/{rid}/cancel", json={"reason": "duplicate"})
    assert cancelled.json()["status"] == "CANCELLED"
    again = await admin_client.post(f"/api/admin/requests/{rid}/cancel", json={})
    assert again.status_code == 409
    events = [e["event_type"] for e in (await admin_client.get(f"/api/admin/requests/{rid}/timeline")).json()]
    assert events[:3] == ["STAGE_CHANGED", "REQUEST_CANCELLED", "NOTE_ADDED"]


async def test_admin_can_create_request_for_phone_customer(admin_client):
    with patch("app.api.admin.run_outreach", new=AsyncMock()) as outreach:
        r = await admin_client.post("/api/admin/requests", json={
            "full_name": "Walk In", "email": "walkin@example.com", "vehicle_make": "Kia",
            "vehicle_model": "Ceed", "vehicle_year": 2022, "vehicle_condition": "either", "consent": True})
    assert r.status_code == 201
    ref = r.json()["reference"]
    outreach.assert_called_once_with(ref)
    detail = (await admin_client.get(f"/api/admin/requests/{ref}")).json()
    assert detail["source"] == "admin"
    events = (await admin_client.get(f"/api/admin/requests/{ref}/timeline")).json()
    assert events[-1]["event_type"] == "REQUEST_CREATED" and events[-1]["actor_type"] == "admin"


async def test_unknown_dealer_lookup_helpers_are_case_insensitive():
    from app.db import get_session
    from app.services.crm_service import find_dealer_by_email, get_active_dealers

    await add_dealer("Example Motors", "quotes@example-motors.com")
    await add_dealer("Old Dealer", "old@example.com", status="inactive")
    async with get_session() as s:
        assert (await find_dealer_by_email(s, " QUOTES@Example-Motors.com ")).name == "Example Motors"
        assert await find_dealer_by_email(s, "nobody@example.com") is None
        assert [d.name for d in await get_active_dealers(s)] == ["Example Motors"]
