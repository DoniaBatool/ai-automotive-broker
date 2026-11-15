# CLAUDE.md — AI-Driven Automotive Broker

## Project Overview

Automated automotive dealer quote broker with its own HubSpot-like CRM.
Customer submits a vehicle request on our public form (`web/`
`/request-a-quote`) → FastAPI stores the contact + request in the CRM →
Python pulls all active dealers from the CRM `dealers` table → OpenAI
drafts ONE outreach email (Python fills in each dealer's name) →
SendGrid sends it to every active dealer → replies come back through
SendGrid's Inbound Parse webhook for a fixed 24-hour window → replies
are cleaned (email + regex + BeautifulSoup4, PyMuPDF for PDFs) → OpenAI
(Responses API) extracts a structured `DealerQuote` per reply →
Pydantic validates it → Python applies deterministic business rules and
selects the lowest valid quote → Python confirms the winning dealer in
the CRM → SendGrid sends a fixed, non-AI notification to the winner.
Everything is visible in the admin CRM (`web/`): pipeline board, request
detail with quotes side by side + timeline, review queue, contacts,
dealers.

Full spec: `AI_Automotive_Broker_Complete_Implementation_Guide.md` in
this folder --- read it before changing any stage's behavior. It documents
which decisions come from the client's original methodology vs. which
were refined during implementation (Section 57), and lists open
questions that must be confirmed with the client before finalizing
business rules (Section 58).

> **HubSpot is gone (P7, Oct 2026).** The custom CRM replaced it; the old
> HubSpot code lives in git history and `_to_delete/`. The CRM design is
> `CRM_SPEC.md`; phase status is `PROGRESS.md`.

## Overrides on the guide (apply everywhere)

1. **Email provider = SendGrid**, not Mailgun. Wherever the guide says
   Mailgun, use SendGrid. **Demo exception (2026-11-13):** SendGrid's trial is
   unavailable in Pakistan, so the demo runs on **Resend** (`EMAIL_PROVIDER=resend`);
   client deployments use SendGrid with the client's own account. Both are
   implemented behind `get_email_service()`; see `docs/EMAIL_PROVIDERS.md`.
2. **HubSpot is replaced by the custom CRM.** Wherever the guide says
   HubSpot (form, webhook, dealer custom object, dealer lookup,
   write-back), use the custom CRM instead (see `CRM_SPEC.md` §0 for the
   section-by-section mapping).

## P0 Decisions (decided by Donia, 2026-10-18)

- **Frontend:** Next.js **16** (Active LTS), App Router + TypeScript +
  shadcn/ui + Tailwind, in `web/` inside this repo. Pinned **16.4.3**
  (npm `latest` on 2026-10-27, when `web/` was scaffolded). Next 16 uses
  `proxy.ts` (renamed from `middleware.ts`) and has **Cache Components**
  on: client hooks that read the URL (`usePathname`, `useSearchParams`,
  `useParams`) and `new Date()` must sit behind `<Suspense>` or run after
  mount, or `next build` fails. This Next version differs from training
  data --- read `web/node_modules/next/dist/docs/` (see `web/AGENTS.md`)
  before changing Next.js code. `ui.shadcn.com` and Google Fonts are
  blocked in Claude's cloud container: shadcn components were taken from
  the official `shadcn-ui/ui` GitHub sources, and the UI uses the system
  font stack.
- **`web/` rules:** only calls the FastAPI REST API --- never the
  database, OpenAI or SendGrid. Python is the only place decisions are
  made.
- **Admin auth: owned by FastAPI.** `admin_users` table, hashed
  passwords, first admin created from `.env` (`ADMIN_EMAIL`,
  `ADMIN_INITIAL_PASSWORD`) via a CLI/seed command, login sets an
  httpOnly + Secure + SameSite cookie, every admin API route checks it.
  Next.js only redirects to `/login` when the cookie is missing; the
  real check is always in FastAPI. **No Auth.js / Clerk / Supabase Auth.**
  Libraries (approved 2026-10-26): `pwdlib[argon2]` for hashing;
  opaque random-token sessions stored hashed in `admin_sessions` (no
  `PyJWT`). Rate limiting = small in-house DB limiter (no `slowapi`).
  In production `web/` proxies `/api/*` to FastAPI with Next.js
  `rewrites()` so the cookie stays same-site --- see `CRM_SPEC.md` §7.
- **Tests:** `web/` → Vitest + React Testing Library (components,
  utils) and Playwright (E2E: login, intake form, pipeline board,
  request detail). Backend stays on pytest.
- **Database:** SQLite for development and tests; Postgres (Neon) at
  deployment (P8). Models and Alembic migrations must work on both (no
  dialect-specific types; `render_as_batch=True` for SQLite).
- **Pipeline rules for the CRM:** every pipeline event goes to the
  activity timeline; every request stage change goes through one
  backend function (`transition_stage()`, `CRM_SPEC.md` §5.3).

## Project files (keep this table current)

**File index rule (Donia, 2026-10-27):** EVERY document file created
anywhere in this project --- `.md`, `.pdf`, `.csv` (and any other
doc/data file such as `.docx`, `.xlsx`) --- gets a row in this table the
moment it is created: path | what it contains | when to use it. Update the
row if the file's purpose changes; if a file is moved to `_to_delete/`,
remove its row. The same row also goes in README.md's Docs index (and in
`business/README.md` for files under `business/`). Code files (`.py`,
`.ts`, `.tsx`, config) are not listed here.


| File | What it contains | When to use it |
|---|---|---|
| `CLAUDE.md` | Rules, decisions, file index for Claude | Every session, before any work |
| `AI_Automotive_Broker_Complete_Implementation_Guide.md` | The guide: pipeline, business rules, statuses, tests (source of truth, with the two overrides above) | Before changing any pipeline stage |
| `CRM_SPEC.md` | Custom CRM spec (v1.0, approved 2026-10-26): entities, fields, pipeline stages, timeline events, API endpoints, `web/` pages, intake form, admin auth --- mapped to the guide sections it replaces | Before any CRM work (P1--P7); **source of truth for the CRM** |
| `PROGRESS.md` | Phase table P0--P8, Now/Next, blocked items, open business rules, test status, session log | Start and end of every session/step |
| `README.md` | Setup, architecture, API endpoints, how to run, dependencies, Docs index | Humans setting up / running the project |
| `docs/EMAIL_PROVIDERS.md` | Resend (demo) vs SendGrid (clients): `EMAIL_PROVIDER` switch, env vars, runbooks A (Resend) and B (SendGrid, new-client checklist) | Any email setup, or when Donia says "SendGrid setup for a new client" |
| `.env.example` | Backend env var names (no values) | Setting up `.env` |
| `web/.env.example` | Web env var names (no values) | Setting up `web/.env.local` |
| `web/AGENTS.md` | Next.js's own note for AI agents: read the bundled docs in `web/node_modules/next/dist/docs/` before writing Next code (rewritten by `next dev`) | Before changing anything in `web/` |
| `migrations/README` | Alembic's one-line template note | Rarely |
| `business/README.md` | Index of all go-to-market docs + shared sales rules (pilot offer, product readiness, who pays third-party costs) | First stop for any sales/marketing work |
| `business/social-posts.md` | Launch posts for LinkedIn, Facebook, X and Instagram (profile/page/group versions); honest status, `[LINK]` placeholders | Before posting about the project; give one platform at a time when Donia asks |
| `business/uk/website-pilot-scan-2026-11-04.md` | Pilot scan of 5 UK lead websites (homepage software signals) + batch plan | Before scanning more lead sites |
| `business/software-landscape-research.md` | Research (2026-10-27): software UK/US auto brokers and dealers already use (MotorComplete, Automotus, Jacit, Autobroker.io, DealerCenter...), what tier B dealers could be offered, and the layer-not-replace integration plan | Before sales calls, pricing or deciding which CRM integration to build |
| `business/uk/target-clients.md` | UK client types ranked by fit, target cities (London, Manchester, Birmingham, Leeds first), 2-pilot plan, call times, first-call questions | Before a UK lead list or pitch |
| `business/uk/lead-sources.md` | Where to find UK leads + PECR cold-outreach rules | While prospecting in the UK |
| `business/uk/pricing-and-pilot.md` | UK prices in £ (pilot + normal) and reasoning | Before quoting a UK lead |
| `business/uk/leads/` | UK lead batches (`YYYY-MM-DD-<source>.md`) + template in its README | Adding / tracking UK leads |
| `business/uk/leads/2026-10-28-uk-autobrokers-master.csv` | MASTER UK list, ONE file (all sources, fit A + B): 70 leads. `status` column: 63 verified, 7 unverified (site unreachable). Outreach uses `status = verified` only. 20 rejected leads moved to `_to_delete/2026-10-29-uk-rejected-leads.csv`. Extra columns: `company_number, sic_code, incorporated, source, source_id`, plus scan columns (UK-VER-001 to 010 have the first scan from 2026-11-04; a deep scan with owners, socials and DM drafts was done for 001 to 010): `contact_email, whatsapp_number, site_platform, enquiry_method, scan_notes, scan_date, pages_scanned, facebook_url, instagram_url, company_linkedin_url, owner_name, owner_role, owner_source, linkedin_search, linkedin_url, offer_idea, other_gaps, dm_message`. Backups: `business/uk/leads/2026-10-28-uk-autobrokers-master.pre-scan-backup.csv` (before first scan) and `...pre-deepscan-backup.csv` (before deep scan). | Main UK list; filter `status = verified` for outreach |
| `business/uk/leads/first-10-enriched-export.csv` | Export of UK-VER-001 to 010 with all scan, owner, gap and DM columns (also in the Google Sheet "UK Leads – First 10"). | Reference or re-import into Sheets; the master CSV stays the source of truth. |
| `business/outreach/demo-video-script.md` | 60-second screen-recording script for the product demo video (scenes, voice-over, on-screen text, variants). | Before recording the demo video sent with LinkedIn DMs/InMails. |
| `business/outreach/infographic.png` | Single-image infographic: request to best supplier quote in 5 steps (1080x1350, [Your name]/[Demo link] placeholders). | Attach to the first LinkedIn DM/InMail; replace placeholders in the HTML and re-render if needed. |
| `business/outreach/infographic.html` | Editable source of infographic.png. | Edit text/placeholders, then re-export to PNG. |
| `business/website/showcase-site/README.md` | Showcase marketing site (Next.js 16 + Tailwind 4), separate from `web/` | Update products or WhatsApp number, deploy to Vercel |
| `_to_delete/2026-10-29-uk-rejected-leads.csv` | 20 UK leads rejected on 2026-10-29 (finance-only, lease-only, out of area, closed or platform), with the reason in `notes`. Kept for reference, not for outreach. | 20 | Only if the rule changes |
| `business/us/target-clients.md` | US client types ranked by fit, target states/cities (CA, TX, FL, NY first), 2-pilot plan, call times, California autobroker context | Before a US lead list or pitch |
| `business/us/lead-sources.md` | Where to find US leads + CAN-SPAM cold-outreach rules | While prospecting in the US |
| `business/us/pricing-and-pilot.md` | US prices in $ (pilot + normal) and reasoning | Before quoting a US lead |
| `business/us/leads/` | US lead batches (`YYYY-MM-DD-<source>.md`) + template in its README | Adding / tracking US leads |
| `business/us/leads/2026-10-27-verified-us-autobrokers-active.csv` | MASTER US list: 155 Active CA DMV-licensed (+ Google Maps tier A not found in DMV, marked dmv_status "Not verified") autobrokers (multi-location names removed), 84 of 202 have a website (Google Maps; 16 added 2026-10-28), 41 enriched with Google Maps rating/reviews; region column (San Diego 13, SF Bay 19, LA 54, other CA 69); DMV detail-page data added 2026-10-27 for all 155: owner_name/owner_type, licence issued/expires, wholesale_only flag, call_priority (A 126 / B 29 wholesale-flag / C 47 unverified) | Main list to call/email from; start here for US |

**Go-to-market docs rule:** anything about selling in the **UK** goes in
`business/uk/`, anything about the **US** goes in `business/us/`, anything
for both goes in `business/`. Lead lists Donia brings go in
`business/<uk|us>/leads/` as `YYYY-MM-DD-<source>.md` and are added to that
folder's README table. Every new file gets a row here, in
`business/README.md` and in README.md's Docs index.

**GitHub repo:** `DoniaBatool/ai-automotive-broker`, private (created 2026-11-03). `business/` is gitignored (lead data stays out of the repo).

## Architecture Rule (do not violate)

- **AI** (OpenAI, Responses API) is used only for: (1) drafting the
  outreach email, (2) extracting structured data from a dealer's reply.
- **Python** owns every deterministic decision: validation, duplicate
  detection, currency normalization, comparing prices, selecting the
  winner, managing the 24-hour window, and error handling.
- AI never selects the winning quote and never sends email directly.
- Every OpenAI Structured Outputs schema sent with `strict: true` MUST
  list every property in "required" and set
  `"additionalProperties": false` --- use
  `app.services.openai_service._strict_json_schema()`, never
  `Model.model_json_schema()` directly. A plain pydantic schema is
  NOT strict-mode compliant (optional fields are simply absent from
  "required") and OpenAI will reject the request.

## ⚙️ DONIA'S WORKING STYLE — Follow These Rules Always

### 1. After Every Feature → Run Auto-Eval
> ⚠️ Har module/feature complete hone ke baad `/auto-eval` skill ZAROOR run karo. No exceptions.

### 2. Repeated Pattern → Create Skill
> Agar koi kaam 2+ bar repeat ho raha ho, immediately `/skill-creator` use karo aur ek reusable skill banao.

### 3. README.md Auto-Update — Har Change Ke Baad
> Har significant feature, fix, ya architecture change ke baad README.md update karo.
> Keep current: Setup instructions · Architecture · API endpoints · How to run · Dependencies

### 4. UI Stack — Always Use These Together
> ⚠️ UI se related koi bhi kaam — ek component bhi — toh ye SAARI 7 skills load karo pehle:
> `/cinematic-ui` · `/css-scroll-effects` · `/josh-comeau-ui` · `/lets-scroll`
> `/ui-motion-craft` · `/ui-ux-pro-max` · `/shadcn-ui-blocks`
>
> `web/` (Next.js admin CRM + public intake form) exists: ALL 7 skills
> apply to any work in `web/`. It is an admin CRM used every day: data
> tables, pipeline board, forms and readability come first; motion stays
> minimal (no scroll/cinematic effects); use shadcn components before
> writing custom ones. Design system v2 ("Modern SaaS", 2026-11-15, asked for by
> Donia): deep-ink sidebar with an indigo glow, indigo (#4F46E5) actions on
> a soft #F5F6FB canvas, white cards (rounded-2xl, `shadow-card`), stat
> cards with tinted icons, stage badges with a dot, a 5-step progress bar
> on request detail, system UI font, tabular numbers. Tokens and helper
> classes live in `web/src/app/globals.css`; shared pieces in
> `web/src/components/crm/` (`StatCard`, `Avatar`, `StageProgress`).

### 5. Always Use Latest Tech Stack
> Before choosing any library: WebSearch first.
> Search: "latest [framework] 2026 best practices" — never assume training data is current.
>
> Already applied for this project (August/September 2026): OpenAI
> **Responses API** (not Chat Completions/Assistants --- Assistants
> sunsets Aug 26, 2026), SendGrid for outreach/inbound (ECDSA-signed
> webhooks --- see below), SQLAlchemy 2.0 async + aiosqlite + Alembic
> for persistence, Frankfurter for currency conversion; Oct 2026:
> Next.js 16.4.3, pwdlib[argon2] (per FastAPI's current security docs).
>
> **SendGrid vs Mailgun (Sept 2026 decision, learning-project scope):**
> both have a free, no-time-limit tier around 100 emails/day; SendGrid
> was picked because the original client methodology document names it
> throughout, so this build stays aligned with what that document
> describes. SendGrid signs webhooks with ECDSA (public/private key),
> not Mailgun's HMAC shared secret --- see `verify_sendgrid_signature`
> in `app/utils/webhook_security.py`.

### 6. Skill vs Plugin vs MCP
> - Skill: reusable instructions, no external API
> - Plugin: bundle of skills + MCPs for a whole domain
> - MCP: calls an external service/API/filesystem

## Current Status

`PROGRESS.md` is the live status (phase table, tests, what needs Donia).
In short (2026-11-04): P0--P7 built and tested --- backend 102 pytest,
web 57 Vitest (+ 9 Playwright at last full run). P8 is in progress:
backend on Railway (Dockerfile), web on Vercel, database on Neon, first
admin created. Still open: a domain, SendGrid setup (outbound + Inbound
Parse) and the real end-to-end test with 4 test inboxes. OpenAI model:
`gpt-4.1-mini` (checked 2026-11-10 with `scripts/check_openai.py`; `gpt-6.1-sol` was NOT available on the key). Currency words/symbols are mapped to ISO codes in Python (`normalize_currency_code`); outreach emails get a fixed Python signature (`OUTREACH_SENDER_*`).

Guide §58 business rules are **still not decided** --- safe defaults
stay (see `PROGRESS.md`). Don't invent a rule.

## How to run / test (quick reference)

- Backend: `python -m app.cli migrate && python -m app.cli create-admin && uvicorn app.main:app --reload`
- Web: `cd web && pnpm dev` (needs `API_BASE_URL`)
- Tests: `pytest` · `cd web && pnpm test && pnpm typecheck && pnpm lint && pnpm e2e`
- Optional Postgres run of the backend suite: `TEST_DATABASE_URL=postgresql+asyncpg://… pytest`
