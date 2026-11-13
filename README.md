# AI-Driven Automotive Broker

A customer asks for a vehicle through a public form. The system emails
one AI-drafted request to every active dealer, collects their replies
for 24 hours, reads each reply with AI into a structured quote, and then
**Python** (not AI) validates the quotes and picks the lowest valid one.
The winning dealer gets a fixed notification. Everything is tracked in
our own HubSpot-like **CRM**: contacts, dealers, a pipeline board, an
activity timeline and a manual review queue.

- Pipeline rules, statuses and tests: `AI_Automotive_Broker_Complete_Implementation_Guide.md`
  (with two overrides: **SendGrid** instead of Mailgun, and our **custom CRM** instead of HubSpot).
- CRM design (entities, stages, endpoints, pages, auth): `CRM_SPEC.md` (v1.0, approved).
- Working rules for Claude + file index: `CLAUDE.md`. Phase status: `PROGRESS.md`.

## Architecture

```
Customer ──▶ web/  /request-a-quote  ──▶ POST /api/public/quote-requests
                                             │  (validation, honeypot, signed form token, rate limit)
                                             ▼
                                   CRM: contact + quote request (stage NEW)
                                             │  background task
                                             ▼
                         dealers table (all active) ─▶ OpenAI: ONE outreach draft
                                             │                 ({{dealer_name}} filled in by Python)
                                             ▼
                              SendGrid ─▶ every active dealer   (stage OUTREACH_SENT, 24h window)
                                             │
                    dealer replies ─▶ SendGrid Inbound Parse ─▶ POST /webhooks/sendgrid/inbound (ECDSA-verified)
                                  or Resend receiving ─▶ POST /webhooks/resend/inbound (Svix-verified)   [EMAIL_PROVIDER]
                                             │  clean (email / BeautifulSoup4 / PyMuPDF)
                                             ▼
                          OpenAI: extract DealerQuote ─▶ Pydantic ─▶ stored   (stage COLLECTING)
                                             │
                          24h job (APScheduler) — window closed ─▶ Python: validate, convert currency,
                                             │                   pick lowest valid quote (ties → review)
                                             ▼
                     CRM dealer lookup ─▶ SendGrid fixed winner email   (stage NOTIFIED)

Admin ──▶ web/ (pipeline board, requests, review queue, contacts, dealers)
             └─▶ /api/* (Next.js rewrite, same origin) ─▶ FastAPI /api/admin/*  (session cookie checked here)
```

Rules that never change: AI only drafts the outreach email and extracts
quotes from replies. Python makes every decision. AI never picks the winner
and never sends email. Every pipeline event goes on the timeline, and every
stage change goes through `app/services/pipeline.py::transition_stage()`.

## Project layout

```
app/                         FastAPI backend: all business logic, DB access, pipeline
  main.py                    app + lifespan (migrations, 24h checker), CORS, /health
  cli.py                     python -m app.cli migrate | create-admin | seed-demo
  db.py, models.py           SQLAlchemy 2.0 async engine + CRM tables (SQLite & Postgres)
  api/auth.py                /api/auth/login | logout | me
  api/admin.py               /api/admin/* — contacts, dealers, pipeline, requests, review, stats
  api/public.py              /api/public/form-token, /api/public/quote-requests
  api/webhooks.py            /webhooks/sendgrid/inbound, /webhooks/resend/inbound
  services/pipeline.py       stages + transition_stage() (the only stage writer)
  services/timeline.py       record_event() (the only timeline writer)
  services/crm_service.py    dealers (Stage 3/20), contacts, request creation
  services/outreach_service.py  Stage 3–5
  services/quote_service.py  Stage 6–21 + manual-review actions
  services/auth_service.py   pwdlib/Argon2 passwords, DB-backed sessions
  services/rate_limit.py     in-house rate limiter (DB)
  services/openai_service.py, sendgrid_service.py, resend_service.py, email_provider.py, currency_service.py, email_service.py
  business/                  validation + winner selection (pure Python)
  parsers/, schemas/, utils/, jobs/quote_window.py
migrations/                  Alembic (initial CRM schema)
tests/                       pytest — 102 tests (run on SQLite; optionally on Postgres)
web/                         Next.js 16 admin CRM + public intake form (calls the API only)
  src/app/(admin)/…          pipeline, requests, requests/[id], requests/new, review, contacts, dealers
  src/app/(public)/…         login, request-a-quote, request-a-quote/thanks
  src/proxy.ts               redirect to /login when the session cookie is missing
  src/lib/                   typed API client, types, formatters, form validation
  e2e/                       Playwright end-to-end tests
business/                    go-to-market docs (UK / US) — see business/README.md
```

## Setup

Requirements: Python 3.10+, Node.js 20.9+ (22 recommended), pnpm (`corepack enable` turns it on).

### Backend

```bash
cd automotive-broker
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in values (see below)
python -m app.cli migrate       # create/upgrade the database (Alembic)
python -m app.cli create-admin  # first admin from ADMIN_EMAIL / ADMIN_INITIAL_PASSWORD
python -m app.cli seed-demo     # optional: 3 clearly fake demo dealers (example.com)
uvicorn app.main:app --reload   # http://127.0.0.1:8000  (GET /health shows what is configured)
```

For local development over plain http set `COOKIE_SECURE=false` in `.env`
(keep it `true` everywhere else). The app starts without OpenAI/SendGrid
keys; those steps are then recorded as failed on the request timeline.

### Web (admin + public form)

```bash
cd web
corepack enable                 # once, provides pnpm
pnpm install
cp .env.example .env.local      # API_BASE_URL=http://127.0.0.1:8000
pnpm dev                        # http://localhost:3000
```

Open `http://localhost:3000/login` (admin) or `http://localhost:3000/request-a-quote` (public form).

## Environment variables

Backend `.env` (see `.env.example` for comments):

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Outreach draft + quote extraction (Responses API; default model `gpt-4.1`; `gpt-4.1-mini` verified with `scripts/check_openai.py`) |
| `SENDGRID_API_KEY`, `SENDGRID_FROM_EMAIL`, `SENDGRID_INBOUND_DOMAIN`, `SENDGRID_WEBHOOK_PUBLIC_KEY` | Outbound email, reply-to domain, signed inbound webhook |
| `EMAIL_PROVIDER` | `resend` (demo) or `sendgrid` (client deployments, default). See `docs/EMAIL_PROVIDERS.md` |
| `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `RESEND_INBOUND_DOMAIN`, `RESEND_WEBHOOK_SECRET` | Resend: send, reply-to subdomain, signed (Svix) inbound webhook |
| `OUTREACH_SENDER_NAME`, `OUTREACH_SENDER_BUSINESS`, `OUTREACH_SENDER_EMAIL` | Fixed signature Python appends to every outreach email (AI never writes it); email defaults to the active provider's from-address |
| `DATABASE_URL` | SQLite by default; Postgres/Neon `postgresql+asyncpg://…` at deployment |
| `RUN_MIGRATIONS_ON_STARTUP`, `RUN_SCHEDULER` | Apply migrations on start; run the 24h checker (one process only) |
| `ADMIN_EMAIL`, `ADMIN_INITIAL_PASSWORD` | First admin (used only by `create-admin`; password ≥ 12 chars) |
| `ADMIN_SESSION_HOURS`, `COOKIE_SECURE`, `WEB_ORIGIN` | Session length, cookie flag, allowed web origin (CORS + CSRF check) |
| `APP_SECRET_KEY` | Signs the intake form's anti-spam token |
| `INTAKE_RATE_LIMIT`, `LOGIN_RATE_LIMIT`, `INTAKE_MIN_FILL_SECONDS` | Spam / brute-force protection |
| `TIE_BREAK_RULE`, `QUOTE_WINDOW_HOURS`, `SUPPORTED_CURRENCIES`, `EXCHANGE_RATE_API_BASE_URL` | Business rules (safe defaults; guide §58 still open) |

Web `web/.env.local`: `API_BASE_URL` (where FastAPI runs; used server-side by the `/api` rewrite).

## Deployment (P8)

| Part | Where | Notes |
|---|---|---|
| Database | Neon Postgres | URL format `postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require`. Remove Neon's `channel_binding=require` option: asyncpg rejects it. |
| Backend (`app/`) | Railway, built from the root `Dockerfile` | Listens on Railway's `PORT`. Migrations run on startup (`RUN_MIGRATIONS_ON_STARTUP=true`); run the scheduler in one process only (`RUN_SCHEDULER=true`). Check `GET /health`. |
| Web (`web/`) | Vercel, root directory `web`, Next.js preset | Set `API_BASE_URL` to the Railway public URL. `/api/*` is proxied to the backend so the login cookie stays same-site. |

Backend variables to set on Railway (names only; see `.env.example`):
`DATABASE_URL`, `APP_SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_INITIAL_PASSWORD`,
`OPENAI_API_KEY`, `OPENAI_MODEL`, `COOKIE_SECURE=true`, `WEB_ORIGIN` (the
Vercel URL), `RUN_MIGRATIONS_ON_STARTUP`, `RUN_SCHEDULER`, `TIE_BREAK_RULE`,
`QUOTE_WINDOW_HOURS`, `SUPPORTED_CURRENCIES`, `ADMIN_SESSION_HOURS`,
`LOG_LEVEL`, and later the SendGrid set: `SENDGRID_API_KEY`,
`SENDGRID_FROM_EMAIL`, `SENDGRID_INBOUND_DOMAIN`,
`SENDGRID_WEBHOOK_PUBLIC_KEY`. Create the first admin once with
`python -m app.cli create-admin`.

SendGrid inbound (after a domain is bought): authenticate the sender domain
(SPF/DKIM), point an MX record of a `parse.` subdomain at SendGrid, add an
Inbound Parse route to the Railway backend URL `/webhooks/sendgrid/inbound` (not the Vercel URL), and enable the signed
webhook key.

## API endpoints

| Method | Path | Who |
|---|---|---|
| GET | `/health` | public — DB + which integrations are configured |
| GET | `/api/public/form-token` | public — signed timestamp for the intake form |
| POST | `/api/public/quote-requests` | public — intake (202 + reference) |
| POST | `/webhooks/sendgrid/inbound` | SendGrid (ECDSA signature required) |
| POST | `/webhooks/resend/inbound` | Resend `email.received` (Svix signature required) |
| POST | `/api/auth/login`, `/api/auth/logout` · GET `/api/auth/me` | admin session |
| GET/POST | `/api/admin/contacts` · GET/PATCH `/api/admin/contacts/{id}` · GET `…/{id}/timeline` | admin |
| GET/POST | `/api/admin/dealers` · GET/PATCH `/api/admin/dealers/{id}` · POST `…/deactivate`, `…/reactivate` · GET `…/timeline` | admin |
| GET | `/api/admin/pipeline`, `/api/admin/stats` | admin |
| GET/POST | `/api/admin/requests` · GET `/api/admin/requests/{id}`, `…/timeline` | admin |
| POST | `/api/admin/requests/{id}/notes`, `…/cancel`, `…/re-evaluate`, `…/resolve` | admin |
| GET | `/api/admin/review-queue` · POST `/api/admin/quotes/{id}/review` | admin |

Interactive docs while the backend runs: `http://127.0.0.1:8000/docs`.

## Tests

```bash
# backend (from the project root, venv active)
pytest                                   # 102 tests, throwaway SQLite DB per test
TEST_DATABASE_URL=postgresql+asyncpg://user@localhost/ab_test pytest   # same suite on Postgres (needs asyncpg)

# web (from web/)
pnpm test                                # Vitest + React Testing Library — 56 tests
pnpm typecheck && pnpm lint
pnpm e2e                                 # Playwright — 9 tests; starts the backend (venv active) + built web app
```

## Dependencies

Backend: FastAPI, Uvicorn, SQLAlchemy 2 (async) + aiosqlite, Alembic, Pydantic 2,
pwdlib[argon2], OpenAI SDK (Responses API), httpx, sendgrid (signature helper),
BeautifulSoup4, PyMuPDF, APScheduler, python-dotenv · tests: pytest, pytest-asyncio.
Postgres (Neon) uses `asyncpg`; SQLAlchemy is installed with its `asyncio` extra (pulls in `greenlet`).

Web: Next.js 16.4.3, React 19.3, TypeScript, Tailwind CSS 4, shadcn/ui
(Radix UI, lucide-react, class-variance-authority, clsx, tailwind-merge,
tw-animate-css, sonner) · tests: Vitest, React Testing Library, jsdom, Playwright.

## Status / still open

See `PROGRESS.md` for the live phase table. P0–P7 are built and tested.
P8 is in progress: the backend (Railway), web (Vercel) and database (Neon) are deployed and the admin login works. The real SendGrid inbound test waits for a domain.

Business rules from guide §58 are **not** decided and keep safe defaults:
ties → manual review, lowest = vehicle price only (fees shown, not added),
late replies stored but not compared, delivery time not used for selection.
Things to verify at deployment: the live Frankfurter currency call, the
OpenAI model choice, and SendGrid Inbound Parse + signed webhooks end to end.

## Docs index

| File | What it contains | When to use it |
|---|---|---|
| `README.md` | Setup, architecture, endpoints, how to run, dependencies | Setting up or running the project |
| `CLAUDE.md` | Working rules, P0 decisions, file index for Claude | Before changing anything |
| `AI_Automotive_Broker_Complete_Implementation_Guide.md` | Full functional spec of the pipeline (SendGrid replaces Mailgun; custom CRM replaces HubSpot) | Before changing any pipeline stage |
| `CRM_SPEC.md` | Custom CRM spec (v1.0, approved): entities, pipeline stages, timeline events, API endpoints, `web/` pages, intake form, admin auth | Before any CRM / `web/` work |
| `PROGRESS.md` | Phase table, Now/Next, blocked items, open business rules, test status, session log | To see where the project stands |
| `docs/EMAIL_PROVIDERS.md` | Resend (demo) and SendGrid (clients): how the `EMAIL_PROVIDER` switch works, env vars, step-by-step runbooks, new-client checklist | Setting up email for the demo or for a new client |
| `.env.example` | Backend env var names (no values) | Creating your `.env` |
| `web/.env.example` | Web env var names (no values) | Creating `web/.env.local` |
| `web/AGENTS.md` | Next.js's own note for AI agents (bundled docs in `node_modules/next/dist/docs/`); rewritten by `next dev` | Before changing Next.js code |
| `migrations/README` | Alembic's one-line template note | Rarely |
| `business/README.md` | Index of all go-to-market docs + shared sales rules | First stop for any sales/marketing work |
| `business/social-posts.md` | Launch posts for LinkedIn (profile, company page, groups), Facebook (page, groups), X (account, communities) and Instagram (page, group); honest status, `[LINK]` placeholders | Before posting about the project; ask Claude for one platform at a time |
| `business/uk/website-pilot-scan-2026-11-04.md` | Pilot scan of 5 UK lead websites (software signals from the homepage) and the batch plan for the rest | Before scanning more lead sites or pitching UK leads |
| `business/software-landscape-research.md` | Research (2026-10-27): software UK/US auto brokers and dealers already use (MotorComplete, Automotus, Jacit, Autobroker.io, DealerCenter...), what tier B dealers could be offered, and the layer-not-replace integration plan | Before sales calls, pricing or deciding which CRM integration to build |
| `business/uk/target-clients.md` | UK client types ranked by fit, target cities, 2-pilot plan, call times, first-call questions | Before a UK lead list or pitch |
| `business/uk/lead-sources.md` | Where to find UK leads + PECR cold-outreach rules | While prospecting in the UK |
| `business/uk/pricing-and-pilot.md` | UK prices in £ (pilot + normal) and reasoning | Before quoting a UK lead |
| `business/uk/leads/` | UK lead batches (`YYYY-MM-DD-<source>.md`) + template in its README | Adding / tracking UK leads |
| `business/uk/leads/2026-10-28-uk-autobrokers-master.csv` | MASTER UK list, ONE file (all sources, fit A + B): 70 leads. `status` column: 63 verified, 7 unverified (site unreachable). Outreach uses `status = verified` only. 20 rejected leads moved to `_to_delete/2026-10-29-uk-rejected-leads.csv`. Extra columns: `company_number, sic_code, incorporated, source, source_id`, plus scan columns (UK-VER-001 to 010 have the first scan from 2026-11-04; a deep scan with owners, socials and DM drafts was done for 001 to 010): `contact_email, whatsapp_number, site_platform, enquiry_method, scan_notes, scan_date, pages_scanned, facebook_url, instagram_url, company_linkedin_url, owner_name, owner_role, owner_source, linkedin_search, linkedin_url, offer_idea, other_gaps, dm_message`. Backups: `business/uk/leads/2026-10-28-uk-autobrokers-master.pre-scan-backup.csv` (before first scan) and `...pre-deepscan-backup.csv` (before deep scan). | Main UK list; filter `status = verified` for outreach |
| `business/uk/leads/first-10-enriched-export.csv` | Export of UK-VER-001 to 010 with all scan, owner, gap and DM columns (also in the Google Sheet "UK Leads – First 10"). | Reference or re-import into Sheets; the master CSV stays the source of truth. |
| `business/outreach/demo-video-script.md` | 60-second screen-recording script for the product demo video (scenes, voice-over, on-screen text, variants). | Before recording the demo video sent with LinkedIn DMs/InMails. |
| `business/outreach/infographic.png` | Single-image infographic: request to best supplier quote in 5 steps (1080x1350, [Your name]/[Demo link] placeholders). | Attach to the first LinkedIn DM/InMail; replace placeholders in the HTML and re-render if needed. |
| `business/outreach/infographic.html` | Editable source of infographic.png. | Edit text/placeholders, then re-export to PNG. |
| `business/website/showcase-site/README.md` | Showcase marketing site: run, edit content, deploy | Before changing or deploying the outreach website |
| `_to_delete/2026-10-29-uk-rejected-leads.csv` | 20 UK leads rejected on 2026-10-29 (finance-only, lease-only, out of area, closed or platform), with the reason in `notes`. Kept for reference, not for outreach. | 20 | Only if the rule changes |
| `business/us/target-clients.md` | US client types ranked by fit, target states/cities, 2-pilot plan, call times, California autobroker context | Before a US lead list or pitch |
| `business/us/lead-sources.md` | Where to find US leads + CAN-SPAM cold-outreach rules | While prospecting in the US |
| `business/us/pricing-and-pilot.md` | US prices in $ (pilot + normal) and reasoning | Before quoting a US lead |
| `business/us/leads/` | US lead batches (`YYYY-MM-DD-<source>.md`) + template in its README | Adding / tracking US leads |
| `business/us/leads/2026-10-27-verified-us-autobrokers-active.csv` | MASTER US list: 155 Active CA DMV-licensed (+ Google Maps tier A not found in DMV, marked dmv_status "Not verified") autobrokers (multi-location names removed), 84 of 202 have a website (Google Maps; 16 added 2026-10-28), 41 enriched with Google Maps rating/reviews; region column (San Diego 13, SF Bay 19, LA 54, other CA 69); DMV detail-page data added 2026-10-27 for all 155: owner_name/owner_type, licence issued/expires, wholesale_only flag, call_priority (A 126 / B 29 wholesale-flag / C 47 unverified) | Main list to call/email from; start here for US |

Sales/marketing docs live in `business/` (UK in `business/uk/`, US in `business/us/`); `business/README.md` is their index.

## Working style

See `CLAUDE.md` for the mandatory rules this project follows (auto-eval
after every feature, README kept current, latest-tech-stack checks,
etc.).
