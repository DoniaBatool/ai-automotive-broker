# CRM_SPEC.md — Custom CRM Specification (v1.0 — APPROVED)

> **Status:** ✅ **APPROVED by Donia on 2026-10-26** (closes phase P0).
> All 11 questions in §13 are answered. Any change to this spec from now
> on must be agreed with Donia first and noted in §14 (change log).
> Once approved, this file is the source of truth for the CRM part of the
> project. The implementation guide
> (`AI_Automotive_Broker_Complete_Implementation_Guide.md`) stays the
> source of truth for the pipeline, business rules, statuses and tests.
>
> **Overrides on the guide (apply everywhere):**
> 1. Email provider = **SendGrid** (not Mailgun).
> 2. **HubSpot is replaced by this custom CRM** — the form, webhook,
>    dealer custom object, dealer lookup and result write-back all move
>    into our own database + FastAPI API + `web/` dashboard.
>
> Items marked **✅ Q-n** were decided by Donia (answers in §13).
> Items marked **⚠ §58** are unresolved business rules — they keep their
> current safe defaults and are NOT invented here.

Last updated: 2026-10-18 (session 1)

---

## 0. What this spec replaces in the guide

| Guide section | What the guide says (HubSpot/Mailgun version) | Replaced by (this spec) |
|---|---|---|
| §1 Project goal, steps 2, 3, 4, 14, 16 | Request captured in HubSpot; webhook to Python; dealers pulled from HubSpot; winner looked up in HubSpot; result written back to HubSpot | §6 public intake endpoint creates `contacts` + `quote_requests` rows directly; dealers read from `dealers` table; winner looked up in `dealers` table; result stored on `quote_requests` + timeline (§3, §4, §5) |
| §4 "HubSpot" system role | HubSpot = CRM + source of truth for intake, dealers, dealer status, result | Our DB (via `app/`) is the source of truth; `web/` is the admin UI over the FastAPI API |
| Stage 1 — Lead capture (HubSpot-hosted form) | Customer fills a HubSpot form | §8 public intake form at `web/` `/request-a-quote` → `POST /api/public/quote-requests` |
| Stage 2 — HubSpot webhook | HubSpot calls `POST /webhooks/hubspot` (v3 HMAC signature) | No webhook needed: the intake endpoint *is* the entry point (§6.4). Same "respond fast, do outreach in background" rule still applies. `/webhooks/hubspot` is removed in P7. |
| Stage 3 — Dealer data pull (HubSpot custom object) | Python searches HubSpot for active dealers | `crm_service.get_active_dealers()` → `SELECT … FROM dealers WHERE status='active'` (§3.3). Dealers stay editable by the admin, never hard-coded. |
| Stage 20 — HubSpot dealer lookup / verification | Search HubSpot dealer object by winner email | `crm_service.find_dealer_by_email()` on the `dealers` table (§3.3) |
| §29 — Identity rule (Mailgun message ID, sender, recipient, headers, request ID, dealer ID) | Preserve these per reply | Stored on `dealer_replies` (§3.6), with `message_id` from SendGrid's MIME |
| §31 — Data storage (QuoteRequest, Dealer, OutboundEmail, DealerReply, DealerQuote, Status, Winner, Error) | "Decide whether persistent storage is required" | Decided: yes. Tables in §3; errors go to the timeline (§4) |
| §32 — Quote + request statuses | Suggested status lists | §5 pipeline stages (request) + §3.7 quote statuses, kept to the guide's names |
| §43 — HubSpot integration checklist | Account, scopes, objects, form, webhook, result properties | Replaced by the P1–P6 checklist in `PROGRESS.md`; "winning dealer result properties" = `quote_requests.winner_*` columns |
| §49 — Suggested DB entities (`quote_requests`, `dealers`, `dealer_replies`, `dealer_quotes`) | Field lists | §3, extended with `contacts`, `outbound_emails`, `activity_events`, `admin_users`, `admin_sessions`; `dealers.hubspot_id` dropped |
| §37 — Security (HubSpot token, HubSpot signature) | Protect HubSpot token, verify HubSpot v3 signature | Admin auth (§7), intake validation + rate limit + spam protection (§8.3), CORS allow-list. SendGrid inbound stays ECDSA-verified (unchanged). |
| §59 — Definition of done, "HubSpot" block | Form works, webhook reaches Python, dealer object works, active dealers retrievable, winner lookup works | "CRM" block: intake form works, request + contact created, dealers CRUD works, active dealers retrievable, winner lookup works, every pipeline event visible on the timeline |

Not changed by this spec: Stages 4–19 and 21 (AI outreach draft, SendGrid
broadcast + inbound, 24h window, cleaning, extraction, validation,
currency, winner selection, fixed notification) — they keep working as
built, only their data source/sink changes from HubSpot to the CRM.

---

## 1. Architecture rules this spec must respect

- `app/` (FastAPI) owns **all** business logic, DB access and pipeline.
  `web/` only calls the FastAPI REST API — never the DB, OpenAI or SendGrid.
- AI is used only to (1) draft the outreach email and (2) extract a
  `DealerQuote`. Python owns validation, duplicates, currency, comparison,
  winner choice, the 24h window and errors. AI never picks the winner and
  never sends email.
- Every OpenAI strict schema goes through
  `app.services.openai_service._strict_json_schema()`.
- Dealers are never hard-coded — the `dealers` table is the editable source of truth.
- **Every** pipeline event is written to `activity_events` (§4).
- **Every** request stage change goes through **one** function:
  `app/services/pipeline.py::transition_stage()` (§5.3). No direct
  `status = …` writes anywhere else.
- Models + Alembic migrations must run on **SQLite** (dev/tests) and
  **Postgres/Neon** (P8): no SQLite-only or Postgres-only column types;
  use `sqlalchemy.JSON`, `DateTime(timezone=True)`, `Numeric`, `String(n)`,
  and named constraints (Alembic `render_as_batch=True` for SQLite).

---

## 2. Glossary

| Term | Meaning |
|---|---|
| Contact | The customer (person) who asked for a vehicle. One contact → many requests. |
| Dealer | A car dealer who receives outreach and may reply with a quote. |
| Quote request ("request", "deal") | One customer's vehicle request moving through the pipeline. ID format `REQ-XXXXXXXXXXXX` (kept from current code). |
| Dealer reply | One inbound email from a dealer for one request. |
| Dealer quote | Structured data extracted (by AI) from one reply, then validated by Python. |
| Timeline / activity event | An append-only log row describing something that happened. |
| Stage | The request's current pipeline position (§5). Stored in `quote_requests.status`. |

---

## 3. Entities and fields

Conventions: every table has `created_at` / `updated_at`
(`DateTime(timezone=True)`, UTC). Emails are stored **lower-cased and
trimmed**. Money is `Numeric(12, 2)`. IDs are `String(36)` UUID4 text unless
noted (works on both SQLite and Postgres).

### 3.1 `admin_users` (new — replaces HubSpot user access)

| Field | Type | Notes |
|---|---|---|
| id | str (uuid) PK | |
| email | str(320), unique | login name |
| full_name | str(200) | |
| password_hash | str(255) | Argon2id via pwdlib (proposed, §7.5) — never the plain password |
| is_active | bool, default true | inactive users cannot log in |
| last_login_at | datetime, null | |
| created_at / updated_at | datetime | |

### 3.2 `admin_sessions` (new)

| Field | Type | Notes |
|---|---|---|
| id | str (uuid) PK | |
| admin_user_id | FK → admin_users.id | |
| token_hash | str(64), unique | SHA-256 of the random cookie token; the raw token is only ever in the cookie |
| expires_at | datetime | `created_at + ADMIN_SESSION_HOURS` |
| revoked_at | datetime, null | set on logout |
| user_agent | str(300), null | for the admin's own audit |
| created_at | datetime | |

(Only needed if the server-side session option in §7.5 is approved.)

### 3.3 `dealers` (replaces HubSpot dealer custom object — Stage 3, Stage 20, §49)

| Field | Type | Notes |
|---|---|---|
| id | str (uuid) PK | |
| name | str(200) | "Dealer Name" (Stage 3) |
| sales_email | str(320), **unique** | "Sales Email"; the identity key for replies and Stage 20 lookup (§29) |
| contact_name | str(200), null | "Contact Name" |
| phone | str(50), null | |
| address | str(500), null | "Address" |
| status | str: `active` / `inactive`, default `active` | "Status". Only `active` dealers get outreach and can win. No hard delete — deactivate instead. |
| makes | JSON list[str], null | Optional "other matching properties" (e.g. brands sold). **Not used for matching** (✅ Q-4: all active dealers get outreach). Kept so a brand filter can be switched on later |
| notes | text, null | admin notes |
| created_at / updated_at | datetime | |

Service functions (in `app/services/crm_service.py`, replacing `hubspot_service.py` in P4):
- `get_active_dealers() -> list[Dealer]` — Stage 3. Default matching rule: **all active dealers** (same as the current HubSpot filter `status = active`).
- `find_dealer_by_email(email) -> Dealer | None` — Stage 20, case-insensitive.

The existing Pydantic `Dealer` schema keeps `id`, `name`, `email`, `status`;
`hubspot_id` is removed in P4 (tests updated, not deleted).

### 3.4 `contacts` (new — replaces HubSpot contact)

| Field | Type | Notes |
|---|---|---|
| id | str (uuid) PK | |
| full_name | str(200) | Stage 1 "Customer Name" |
| email | str(320), **unique** | Stage 1 "Customer Email"; dedupe key |
| phone | str(50), null | Stage 1 "Phone" |
| source | str: `intake_form` / `admin`, default `intake_form` | |
| notes | text, null | |
| created_at / updated_at | datetime | |

Dedupe rule: the intake endpoint looks up the contact by email. If found,
the new request is linked to the existing contact. ✅ Q-5 (approved
2026-10-26): a new submission does **not overwrite** name/phone on an
existing contact; record the submitted values on the request and add a
`CONTACT_DETAILS_DIFFER` note to the timeline for the admin.

### 3.5 `quote_requests` (extends existing table — Stage 1, §30, §49)

Existing columns kept: `request_id` (PK, `REQ-…`), `customer_name`,
`customer_email`, `vehicle`, `created_at`, `deadline`, `status`,
`winner_dealer_email`. New columns:

| Field | Type | Notes |
|---|---|---|
| contact_id | FK → contacts.id | (backfilled for any old rows in the migration) |
| vehicle_make | str(100) | Stage 1 |
| vehicle_model | str(100) | Stage 1 |
| vehicle_year | int | Stage 1 "Year" |
| trim | str(100), null | Stage 1 |
| vehicle_condition | str: `new` / `used` / `either` | added by Donia (Q-3) |
| preferred_colour | str(50), null | added by Donia (Q-3) |
| needed_by | date, null | added by Donia (Q-3) — "kab tak chahiye" |
| required_features | text, null | Stage 1 |
| budget | Numeric(12,2), null | Stage 1 "Budget (if applicable)" |
| budget_currency | str(3), null | ✅ Q-6 — required when budget is given, one of `SUPPORTED_CURRENCIES` |
| other_requirements | text, null | Stage 1 "Other Requirements" |
| consent_given_at | datetime | ✅ Q-11 — time the customer ticked the consent box |
| customer_phone | str(50), null | snapshot of what was submitted |
| source | str: `intake_form` / `admin`, default `intake_form` | |
| outreach_sent_at | datetime, null | start of the 24h window |
| status | str — the **pipeline stage** (§5) | existing column, values now restricted to §5 |
| review_reason | text, null | why it is in `NEEDS_REVIEW` (tie, all quotes need review, lookup failed…) |
| winner_quote_id | FK → dealer_quotes.id, null | result write-back (guide §1 step 16) |
| winner_dealer_id | FK → dealers.id, null | result write-back |
| winner_dealer_email | (existing) | kept for audit even if dealer email later changes |
| closed_at | datetime, null | set on NOTIFIED / NO_VALID_QUOTES / CANCELLED / FAILED |
| updated_at | datetime | |

`vehicle` (display string, e.g. "Toyota Corolla 2023") stays — the AI
prompt and notification already use it.
The new fields (condition, colour, needed-by) are passed to the AI
outreach prompt so dealers see them; they are NOT used to pick the winner.

### 3.6 `dealer_replies` (new — guide §49, §29; split out of `dealer_quotes`)

| Field | Type | Notes |
|---|---|---|
| id | str (uuid) PK | |
| request_id | FK → quote_requests.request_id | from the `reply+REQ-…@` correlation address (§30) |
| dealer_id | FK → dealers.id, **null** | null when the sender is not a known dealer |
| message_id | str(998), null | MIME Message-ID (§29 — "Mailgun message ID" → SendGrid/MIME) |
| sender_email | str(320) | verified envelope sender |
| recipient | str(320) | the `reply+REQ-…@` address |
| subject | str(998), null | |
| received_at | datetime | |
| clean_text | text | output of the existing parsers |
| had_pdf | bool | PDF attachment found (Stage 10) |
| is_late | bool, default false | arrived after `deadline` (⚠ §58 Q12 — stored, rule not applied) |
| status | str — §3.7 reply/quote status | |
| error | text, null | parse/extraction error message |

Unique constraint `(request_id, message_id)` moves here from `dealer_quotes`
(duplicate detection, Stage 16.4). Raw MIME is **not** stored
(size + privacy) — ✅ Q-7 approved 2026-10-26.

### 3.7 `dealer_quotes` (extends existing table — Stage 12, §49, §32)

Existing columns kept: `id`, `request_id`, `message_id`, `received_at`,
`dealer_name`, `dealer_email`, `vehicle`, `price`, `currency`,
`delivery_time`, `availability`, `additional_fees`, `needs_review`,
`review_reason`. New columns:

| Field | Type | Notes |
|---|---|---|
| reply_id | FK → dealer_replies.id | one quote per reply |
| dealer_id | FK → dealers.id, null | |
| normalized_price | Numeric(12,2), null | Stage 17 result |
| normalized_currency | str(3), null | |
| status | str — guide §32 quote statuses: `EXTRACTED`, `VALIDATED`, `INVALID`, `DUPLICATE`, `NEEDS_REVIEW`, `WINNER`, `NOT_WINNER`, `ERROR` | `NEEDS_REVIEW` added for the guide's `needs_review` flag (Stage 12 decision) |
| invalid_reason | text, null | which Stage 16 check failed |
| review_state | str: `none` / `pending` / `approved` / `rejected`, default `none` | manual-review queue (§6.3) |
| reviewed_by | FK → admin_users.id, null | |
| reviewed_at | datetime, null | |
| review_note | text, null | |

Reply-side statuses (`dealer_replies.status`) use the guide's earlier
ones: `RECEIVED`, `PARSING`, `EXTRACTED`, `DUPLICATE`, `ERROR`.

### 3.8 `outbound_emails` (new — guide §31 "OutboundEmail")

| Field | Type | Notes |
|---|---|---|
| id | str (uuid) PK | |
| request_id | FK → quote_requests.request_id | |
| dealer_id | FK → dealers.id, null | |
| kind | str: `OUTREACH` / `WINNER_NOTIFICATION` | |
| to_email | str(320) | |
| reply_to | str(320), null | the `reply+REQ-…@` address for outreach |
| subject | str(998) | |
| body | text | exactly what was sent (AI draft or fixed template) |
| provider_message_id | str(255), null | SendGrid `X-Message-Id` |
| status | str: `QUEUED` / `SENT` / `FAILED` | |
| error | text, null | |
| sent_at | datetime, null | |

### 3.9 `activity_events` — the timeline (new)

| Field | Type | Notes |
|---|---|---|
| id | int autoincrement PK | ordering |
| occurred_at | datetime | |
| event_type | str(50) — §4 | |
| request_id | FK, null | |
| contact_id | FK, null | |
| dealer_id | FK, null | |
| reply_id | FK, null | |
| quote_id | FK, null | |
| actor_type | str: `system` / `ai` / `admin` / `customer` / `dealer` | |
| actor_admin_id | FK → admin_users.id, null | when `actor_type = admin` |
| summary | str(500) | one human-readable line for the UI |
| data | JSON, null | structured details (e.g. `{"from": "COLLECTING", "to": "EVALUATING"}`). **Never** secrets, API keys or full email bodies. |

Append-only: no update/delete endpoints. Written by **one** helper,
`app/services/timeline.py::record_event(...)`, called from the pipeline
and the admin API. Indexes: `(request_id, occurred_at)`, `(contact_id, occurred_at)`, `(dealer_id, occurred_at)`.

---

## 4. Timeline event types

| Event type | Actor | Written when | Guide stage |
|---|---|---|---|
| `CONTACT_CREATED` | customer/admin | new contact from intake or admin | Stage 1 |
| `CONTACT_UPDATED` | admin | admin edits a contact | — |
| `CONTACT_DETAILS_DIFFER` | system | intake submitted different name/phone for an existing email | Stage 1 (✅ Q-5) |
| `REQUEST_CREATED` | customer/admin | request row created | Stage 1–2 |
| `STAGE_CHANGED` | system/admin | **every** call to `transition_stage()` (from, to, reason) | §32 |
| `DEALERS_MATCHED` | system | active dealers selected for outreach (count + ids) | Stage 3 |
| `NO_ACTIVE_DEALERS` | system | dealer pull returned none | Stage 3 / §33 |
| `OUTREACH_DRAFTED` | ai | AI outreach template generated | Stage 4 |
| `OUTREACH_DRAFT_FAILED` | system | OpenAI call failed | §33 |
| `OUTREACH_SENT` | system | one per dealer email sent | Stage 5 |
| `OUTREACH_FAILED` | system | SendGrid send failed for a dealer | §33 |
| `REPLY_RECEIVED` | dealer | inbound reply stored and correlated | Stage 6–7 |
| `REPLY_FROM_UNKNOWN_SENDER` | system | sender is not a known dealer | Stage 16.5 / §29 |
| `REPLY_LATE` | system | reply after deadline (stored; rule ⚠ §58) | Stage 8 |
| `REPLY_DUPLICATE` | system | same Message-ID seen again | Stage 16.4 |
| `REPLY_PARSE_FAILED` | system | cleaning/PDF parse failed | Stage 9–10 / §33 |
| `QUOTE_EXTRACTED` | ai | DealerQuote produced | Stage 11–14 |
| `QUOTE_EXTRACTION_FAILED` | system | schema validation failed → routed to review | Stage 13 / §33 |
| `QUOTE_VALIDATED` | system | passed Stage 16 checks | Stage 16 |
| `QUOTE_INVALID` | system | failed a Stage 16 check (reason in data) | Stage 16 |
| `QUOTE_NEEDS_REVIEW` | system | `needs_review = true` | Stage 12 decision |
| `QUOTE_REVIEWED` | admin | admin approved/rejected a needs-review quote | §59 "manual review path" |
| `CURRENCY_NORMALIZED` | system | conversion done (rate in data) | Stage 17 |
| `CURRENCY_FAILED` | system | conversion failed → quote excluded | Stage 17 / §33 |
| `WINDOW_CLOSED` | system | deadline reached, evaluation starts | Stage 8 |
| `WINNER_SELECTED` | system/admin | Python (or admin, in review) picked the winner | Stage 18 |
| `TIE_DETECTED` | system | tie under `TIE_BREAK_RULE=manual_review` | Stage 54 |
| `NO_VALID_QUOTES` | system | nothing valid to compare | Test case 12 |
| `DEALER_LOOKUP_OK` / `DEALER_LOOKUP_NOT_FOUND` | system | Stage 20 lookup result | Stage 20 |
| `WINNER_NOTIFIED` | system | fixed notification sent | Stage 21 |
| `NOTIFICATION_FAILED` | system | SendGrid failed on the winner email | §33 |
| `NOTE_ADDED` | admin | free-text note on request/contact/dealer | — |
| `DEALER_CREATED` / `DEALER_UPDATED` / `DEALER_DEACTIVATED` / `DEALER_REACTIVATED` | admin | dealer management | Stage 3 "editable source of truth" |
| `REQUEST_CANCELLED` | admin | admin cancels a request | — |
| `ERROR` | system | any unexpected exception in the pipeline (message only, no stack trace in UI) | §33 |

Admin login/logout are **not** timeline events — they go to the structured log.

---

## 5. Pipeline stages (request status)

### 5.1 Stages

Values stay as close as possible to guide §32's request statuses. Two are
added because the current code already needs them (tie and no-valid-quote
outcomes), plus `CANCELLED` for the admin.

| # | Stage (stored value) | Board column | Meaning | From guide §32 |
|---|---|---|---|---|
| 1 | `NEW` | New | Request + contact created; outreach not yet sent | NEW |
| 2 | `OUTREACH_SENT` | Collecting | Outreach emails sent; 24h window running | OUTREACH_SENT |
| 3 | `COLLECTING` | Collecting | At least one reply received; window still open | COLLECTING |
| 4 | `WINDOW_CLOSED` | Evaluating | Deadline passed; queued for evaluation | WINDOW_CLOSED |
| 5 | `EVALUATING` | Evaluating | Validation / currency / winner selection running | EVALUATING |
| 6 | `NEEDS_REVIEW` | Needs review | Tie, all quotes need review, dealer lookup failed, etc. (`review_reason`) | *added* (replaces current `TIE_NEEDS_MANUAL_REVIEW`) |
| 7 | `WINNER_SELECTED` | Winner selected | Winner chosen, notification pending | WINNER_SELECTED |
| 8 | `NOTIFIED` | Done | Winner notified | NOTIFIED |
| 9 | `NO_VALID_QUOTES` | Closed | Window closed with nothing valid (incl. no replies) | *added* (already in code) |
| 10 | `CANCELLED` | Closed | Cancelled by admin | *added* |
| 11 | `FAILED` | Closed | Unrecoverable error (current code writes `ERROR` → renamed `FAILED` per guide) | FAILED |

### 5.2 Allowed transitions

```
NEW            -> OUTREACH_SENT | FAILED | CANCELLED
OUTREACH_SENT  -> COLLECTING | WINDOW_CLOSED | FAILED | CANCELLED
COLLECTING     -> WINDOW_CLOSED | FAILED | CANCELLED
WINDOW_CLOSED  -> EVALUATING
EVALUATING     -> WINNER_SELECTED | NEEDS_REVIEW | NO_VALID_QUOTES | FAILED
NEEDS_REVIEW   -> WINNER_SELECTED | NO_VALID_QUOTES | EVALUATING (re-run) | CANCELLED
WINNER_SELECTED-> NOTIFIED | NEEDS_REVIEW (notification/lookup failed) | FAILED
FAILED         -> EVALUATING (admin retry, only if outreach was sent) | CANCELLED
```
Terminal: `NOTIFIED`, `NO_VALID_QUOTES`, `CANCELLED`.

### 5.3 One function for stage changes

```python
# app/services/pipeline.py
async def transition_stage(
    session, request_id: str, to_stage: Stage, *,
    actor_type: str, actor_admin_id: str | None = None,
    reason: str | None = None,
) -> None:
    """Validates the transition against ALLOWED_TRANSITIONS, updates
    quote_requests.status (+ closed_at / review_reason), and writes a
    STAGE_CHANGED activity event in the same DB transaction.
    Raises InvalidTransitionError otherwise."""
```
`repository.update_status()` and every direct `record.status = …` in
`quote_service.py` / `quote_window.py` are replaced by this in P1/P4.
A test asserts there are no other writers of `quote_requests.status`.

The 24h job (`jobs/quote_window.py`) changes its query from
`status == OUTREACH_SENT` to `status IN (OUTREACH_SENT, COLLECTING) AND deadline <= now`.

---

## 6. FastAPI endpoints

All JSON. Admin routes: prefix `/api/admin`, every route depends on
`require_admin` (§7). Public routes: prefix `/api/public`. List endpoints
use `?page=&page_size=` (max 100) and return `{items, total, page, page_size}`.

### 6.1 Auth (`/api/auth`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | public, rate-limited | `{email, password}` → sets session cookie, returns `{admin}` |
| POST | `/api/auth/logout` | admin | revokes session, clears cookie |
| GET | `/api/auth/me` | admin | current admin (used by `web/` to show the user) |

### 6.2 CRM CRUD (`/api/admin`)

| Method | Path | Purpose | Replaces |
|---|---|---|---|
| GET | `/contacts?q=` | list/search contacts | HubSpot contacts view |
| POST | `/contacts` | create contact (admin) | — |
| GET | `/contacts/{id}` | contact + their requests | — |
| PATCH | `/contacts/{id}` | edit contact | — |
| GET | `/contacts/{id}/timeline` | timeline for a contact | — |
| GET | `/dealers?status=&q=` | list dealers | HubSpot dealer object (Stage 3) |
| POST | `/dealers` | create dealer | " |
| GET | `/dealers/{id}` | dealer + recent quotes/wins | " |
| PATCH | `/dealers/{id}` | edit dealer | " |
| POST | `/dealers/{id}/deactivate` · `/dealers/{id}/reactivate` | change status (no delete) | " |
| GET | `/dealers/{id}/timeline` | dealer activity | — |

### 6.3 Pipeline, requests, manual review (`/api/admin`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/pipeline` | board data: columns (§5.1) with request cards (id, contact name, vehicle, stage, deadline, #replies, best valid price) |
| GET | `/requests?stage=&q=&from=&to=` | table view |
| GET | `/requests/{id}` | detail: request, contact, outbound emails, replies, quotes side by side (raw values + normalized price + status + reason), winner |
| GET | `/requests/{id}/timeline` | request timeline |
| POST | `/requests` | create a request on behalf of a customer (same service as intake, `source=admin`) — ✅ Q-8 |
| POST | `/requests/{id}/notes` | add `NOTE_ADDED` |
| POST | `/requests/{id}/cancel` | → `CANCELLED` |
| GET | `/review-queue` | requests in `NEEDS_REVIEW` + quotes with `review_state = pending` |
| POST | `/quotes/{id}/review` | `{action: approve \| reject, corrections?: {price, currency, …}, note}` — admin corrects/approves an AI extraction; Python re-validates |
| POST | `/requests/{id}/re-evaluate` | `NEEDS_REVIEW`/`FAILED` → `EVALUATING` (runs the same Python rules again) |
| POST | `/requests/{id}/resolve` | `{action: pick_winner, quote_id}` or `{action: close_no_winner}` — **only** from `NEEDS_REVIEW`; the chosen quote must be `VALIDATED`; notification still sent by the same fixed Python function — ✅ Q-9 |
| GET | `/stats` | counts per stage, replies last 24h (dashboard header) |

### 6.4 Public intake (`/api/public`) — replaces Stage 1 form + Stage 2 webhook

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/public/form-token` | signed form-render timestamp the intake page fetches when it loads (spam check, §8.3) |
| POST | `/api/public/quote-requests` | validate (Pydantic) → spam checks (§8.3) → upsert contact → create request (`NEW`) → timeline events → return `202 {reference: "REQ-…"}` fast → background task runs Stage 3–5 (dealer pull → AI draft → SendGrid broadcast → `OUTREACH_SENT`) |

### 6.5 Kept / removed

| Path | Status |
|---|---|
| `GET /health` | kept (extend with DB check) |
| `POST /webhooks/sendgrid/inbound` | kept, ECDSA verification unchanged; now writes `dealer_replies` + timeline |
| `POST /webhooks/hubspot` | kept working until P4, **removed in P7** |

---

## 7. Admin auth flow (FastAPI-owned)

### 7.1 Principles
- FastAPI is the only place that checks a session. Next.js `proxy.ts`
  (Next 16's renamed middleware) only checks that the cookie **exists**
  and redirects to `/login` if not — it never decides access.
- No Auth.js / Clerk / Supabase Auth.

### 7.2 First admin (seed)
- `.env`: `ADMIN_EMAIL`, `ADMIN_INITIAL_PASSWORD` (never committed).
- Command: `python -m app.cli create-admin` — idempotent: creates the
  admin if missing, does nothing if the email exists, never prints the
  password. Optional `--reset-password` flag for recovery.

### 7.3 Login
1. `web/` `/login` posts `{email, password}` to `POST /api/auth/login`.
2. FastAPI loads the user, verifies the hash (dummy-hash verify when the
   user is missing, to avoid timing leaks — as in FastAPI's own docs),
   checks `is_active`.
3. On success: create session, set cookie
   `ab_admin_session=<token>; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=ADMIN_SESSION_HOURS*3600`.
4. On failure: generic `401 "Invalid email or password"`; failed attempts
   are rate-limited per IP + per email (§8.3 mechanism).

### 7.4 Every admin request
- Dependency `require_admin` reads the cookie, validates the session
  (§7.5), loads the active admin, else `401`.
- State-changing admin requests (POST/PATCH) also require the `Origin`
  header to equal `WEB_ORIGIN` (extra CSRF guard on top of SameSite=Lax).
- `web/` treats any `401` from the API as "logged out" → `/login`.
- Logout revokes the session and clears the cookie.

### 7.5 Libraries — ✅ **Approved by Donia 2026-10-26 (Q-1): `pwdlib[argon2]` + Option A (opaque DB session, no extra library). `PyJWT` NOT used.**
| Need | Proposed | Why |
|---|---|---|
| Password hashing | **`pwdlib[argon2]`** (0.3.x) | It is what FastAPI's current official security tutorial uses; Argon2id is the recommended algorithm; `passlib` is unmaintained. |
| Session token | **Option A (recommended): no extra library** — opaque random token (`secrets.token_urlsafe(32)`), SHA-256 hash stored in `admin_sessions` | Single backend, so we don't need a stateless token; logout and "kill all sessions" are instant; one less dependency. |
| | Option B: **`PyJWT`** (2.x) — short-lived signed JWT in the same cookie | Also used in FastAPI's docs; no DB lookup per request, but logout before expiry needs a deny-list. |

### 7.6 Same-site cookie in production (✅ Q-10 approved 2026-10-26: Next.js rewrites)
The cookie is `SameSite=Lax`, so the browser must see `web/` and the API as
the **same site**. Proposed: `web/` forwards `/api/*` to FastAPI with a
Next.js `rewrites()` rule, so the browser only ever talks to the `web/`
origin (dev: `localhost:3000` → `localhost:8000`). CORS is still set to
allow only `WEB_ORIGIN`, as required.

---

## 8. Public intake form

### 8.1 Fields (guide Stage 1 list + 3 fields added by Donia — ✅ Q-3 approved 2026-10-26)

| Field | Required | Validation (backend Pydantic + frontend, same rules) |
|---|---|---|
| Full name | ✅ | 2–200 chars, trimmed |
| Email | ✅ | valid email (`EmailStr`), lower-cased |
| Phone | — | 6–30 chars, digits/space/+/-/() only |
| Vehicle make | ✅ | 1–100 chars |
| Vehicle model | ✅ | 1–100 chars |
| Year | ✅ | integer, 1900 … current year + 1 |
| Trim | — | ≤100 chars |
| Condition (new or used) | ✅ | one of `new` / `used` / `either` (added by Donia) |
| Colour | — | ≤50 chars, free text (added by Donia) |
| Needed by ("kab tak chahiye") | — | a date, today or later (added by Donia) |
| Required features | — | ≤2000 chars |
| Budget | — | number > 0, ≤ 10,000,000 |
| Budget currency | ✅ when budget is filled | one of `SUPPORTED_CURRENCIES` (✅ Q-6) |
| Other requirements | — | ≤2000 chars |
| Consent checkbox ("you may contact me about this request") | ✅ (Q-11) | must be ticked; stored as `consent_given_at` on the request |
| Hidden honeypot field (`company_website`) | must be empty | spam check |
| Hidden form-render timestamp (signed) | — | spam check |

### 8.2 After submit
Thank-you page shows the reference (`REQ-…`). No price or dealer data is
shown to the customer. (Customer notifications are out of scope — the
guide only notifies the winning dealer.)

### 8.3 Spam protection + rate limiting (✅ Q-2 approved 2026-10-26: in-house DB rate limiter, no `slowapi`; Turnstile maybe later)
- Honeypot field must be empty; submissions faster than ~3 s after form
  render are rejected (signed timestamp). Both silently return `202` with
  no request created, and log `INTAKE_SPAM_REJECTED`.
- Rate limit per client IP on `POST /api/public/quote-requests` and
  `POST /api/auth/login` (e.g. 5/min, 30/day — configurable).
  Options: (a) small in-house limiter stored in the DB (no new library,
  works across workers on Postgres), or (b) `slowapi` (new library).
- Optional later: Cloudflare Turnstile captcha (needs a free account + key).

---

## 9. `web/` pages (Next.js App Router)

| Route | Group | Purpose | API used |
|---|---|---|---|
| `/login` | public | admin login | `/api/auth/login` |
| `/request-a-quote` | public | intake form | `/api/public/quote-requests` |
| `/request-a-quote/thanks` | public | confirmation + reference | — |
| `/` | admin | redirects to `/pipeline` | — |
| `/pipeline` | admin | Kanban board by stage (§5.1 columns), stage counts | `/pipeline`, `/stats` |
| `/requests` | admin | sortable/filterable table | `/requests` |
| `/requests/[id]` | admin | request detail: customer + vehicle card, outreach sent, **quotes side by side** (dealer, price, currency, normalized price, fees, delivery, status, reason, winner badge), replies (clean text), timeline, notes, actions (cancel, re-evaluate, resolve) | `/requests/{id}`, `/timeline`, actions |
| `/review` | admin | manual review queue: needs-review quotes (approve/correct/reject) + requests in `NEEDS_REVIEW` | `/review-queue`, `/quotes/{id}/review`, `/requests/{id}/resolve` |
| `/contacts` · `/contacts/[id]` | admin | list + detail with requests and timeline | `/contacts…` |
| `/dealers` · `/dealers/new` · `/dealers/[id]` | admin | dealer management (create, edit, activate/deactivate) | `/dealers…` |

Admin layout: sidebar (Pipeline, Requests, Review queue with count badge,
Contacts, Dealers), top bar with admin name + logout. The board is
**read-only for stage moves** (no drag-and-drop to change stage) — stages
move only through pipeline events or explicit, allowed actions.
`web/proxy.ts` redirects admin routes to `/login` when the cookie is missing.
Typed API client generated from FastAPI's OpenAPI schema or hand-written
types (decided in P5).

---

## 10. Configuration (new env vars)

Backend `.env.example` additions (no values): `ADMIN_EMAIL`,
`ADMIN_INITIAL_PASSWORD`, `ADMIN_SESSION_HOURS` (default 12),
`COOKIE_SECURE` (default true; `false` allowed only for local HTTP dev),
`WEB_ORIGIN` (CORS + Origin check), `INTAKE_RATE_LIMIT`, `LOGIN_RATE_LIMIT`.
Removed in P7: `HUBSPOT_ACCESS_TOKEN`, `HUBSPOT_APP_CLIENT_SECRET`, `HUBSPOT_DEALER_OBJECT_TYPE`.

Also added during the build (P1–P3): `APP_SECRET_KEY` (signs the form
token), `INTAKE_MIN_FILL_SECONDS`, `OPENAI_MODEL`, `RUN_MIGRATIONS_ON_STARTUP`,
`RUN_SCHEDULER`, `SESSION_COOKIE_NAME`.

`web/.env.example`: `API_BASE_URL` (server-side, used by rewrites).

---

## 11. Migration of the existing code (how P1/P4 change it)

| Existing | Change |
|---|---|
| `models.py` (2 tables) | add tables/columns in §3; `dealer_quotes` unique constraint moves to `dealer_replies` |
| `db.py::init_db` `create_all` | replaced by **Alembic** (`alembic upgrade head`); tests keep a fast `create_all` fixture *or* run migrations — decided in P1 |
| `repository.update_status` | replaced by `pipeline.transition_stage` |
| `hubspot_service.py` | replaced by `crm_service.py` (P4), file moved to `_to_delete/` in P7 |
| `api/webhooks.py::_run_outreach` | moved to a service so intake (P3) and the old webhook share it |
| Tests mocking `HubSpotService` | switched to CRM DB fixtures (`Example Motors`, `example.com` emails); no test deleted without telling Donia |

---

## 12. Out of scope (for now)

Customer-facing portal/login, customer email notifications, multiple admin
roles/permissions, drag-and-drop stage changes, email templates editor,
analytics dashboards beyond stage counts, importing data from HubSpot.

---

## 13. Questions for Donia (must be answered before/at P1)

| # | Question | Proposed default |
|---|---|---|
| Q-1 | Approve `pwdlib[argon2]` + session option A (opaque DB session, no extra lib) — or option B (`PyJWT`)? | ✅ **Approved 2026-10-26:** `pwdlib[argon2]` + option A |
| Q-2 | Rate limiting: in-house DB limiter (no new lib) or `slowapi`? Turnstile later? | ✅ **Approved 2026-10-26:** in-house DB limiter; Turnstile later (optional) |
| Q-3 | Are the intake fields in §8.1 right (add/remove any)? | ✅ **Approved 2026-10-26:** list kept + added condition (new/used), colour, needed-by date |
| Q-4 | Dealer matching: send to **all active dealers**, or filter by make/brand (`dealers.makes`)? | ✅ **Approved 2026-10-26:** all active dealers. `makes` field kept so a brand filter can be added later |
| Q-5 | Same email submits again with a different name/phone: overwrite contact or keep + flag? | ✅ **Approved 2026-10-26:** keep existing contact + flag on timeline (`CONTACT_DETAILS_DIFFER`) |
| Q-6 | Budget currency field needed? | ✅ **Approved 2026-10-26:** yes — shown only when a budget is entered, choices from `SUPPORTED_CURRENCIES` |
| Q-7 | Store full raw MIME of dealer replies (bigger DB, full audit) or only clean text? | ✅ **Approved 2026-10-26:** clean text only (+ sender, subject, Message-ID, time, had_pdf) |
| Q-8 | Can the admin create requests manually (phone/walk-in customers)? | ✅ **Approved 2026-10-26:** yes — same form + validation, same pipeline, `source = admin` |
| Q-9 | In `NEEDS_REVIEW`, may the admin pick the winner manually (e.g. on a tie)? Guide Stage 22 calls human approval "additional scope". | ✅ **Approved 2026-10-26:** yes — only from `NEEDS_REVIEW`, only among `VALIDATED` quotes, same fixed notification, logged on the timeline; admin can also close with no winner. Accepted as additional scope beyond the guide. |
| Q-10 | Production hosting plan for `web/` + API: OK to proxy `/api/*` through Next.js rewrites so the cookie stays same-site? | ✅ **Approved 2026-10-26:** yes (Next.js `rewrites()`; no `SameSite=None`) |
| Q-11 | Consent checkbox on the intake form? | ✅ **Approved 2026-10-26:** yes, required |

Unresolved business rules (⚠ guide §58) — **not** decided here, safe
defaults stay: valid-quote definition (Q10), price vs total cost incl. fees
(Q11), ties → `TIE_BREAK_RULE=manual_review`, late replies (stored + flagged,
not compared), duplicate replies (Message-ID dedupe), missing prices (→
review), no replies (→ `NO_VALID_QUOTES`), delivery time/condition (Q13 —
not used in selection).

---

## 14. Change log

| Date | Change | Agreed by |
|---|---|---|
| 2026-10-18 | v0.1 draft created (session 1) | — |
| 2026-10-26 | Q-1…Q-11 answered; intake form gets 3 extra fields (condition new/used/either, colour, needed-by date) + consent; spec approved as v1.0 | Donia |
| 2026-10-27 | **Implementation notes (P1–P7 build) — additive details, no rule changed; listed for Donia's review:** (1) extra table `rate_limit_hits` for the approved in-house limiter; (2) `GET /api/public/form-token` added for the signed timestamp; (3) API responses add `request_id` on quotes and `reply_text` + `request_vehicle` on review-queue items; (4) outreach draft now uses a `{{dealer_name}}` placeholder that Python fills per dealer — the old code drafted for the first dealer and sent that same greeting to everyone (bug fix); (5) no active dealers / AI draft failure / no email could be sent → stage `FAILED` with the reason on the timeline; (6) when the window closes with no valid quotes but some quotes still waiting for review → `NEEDS_REVIEW` (per §5.1), otherwise `NO_VALID_QUOTES`; (7) Stage 20: if the winner's CRM dealer is missing or inactive at notification time, no email is sent → `NEEDS_REVIEW`; (8) admin password minimum 12 characters; `python -m app.cli seed-demo` adds 3 fake example.com dealers; (9) env vars listed in §10. | Claude (for review) |
