# PROGRESS.md — AI Automotive Broker (custom CRM build)

Last updated: 2026-11-13 (session 8)

## Overall: ~95% done (P0–P7 ✅ built and tested; P8 🔄 deployed; email now has a Resend demo path, the real inbound test waits for Resend receiving + webhook)

Weighting: each of the 9 phases counts equally (~11%).

## Phases

| Phase | What | Status |
|---|---|---|
| P0 | Decisions (admin auth, web test tools, Next.js version) + CRM_SPEC.md approved | ✅ done 2026-10-26 |
| P1 | CRM data model (contacts, dealers, quote_requests, dealer_replies, dealer_quotes, outbound_emails, activity_events, admin_users/sessions, rate_limit_hits) + Alembic migration + `transition_stage()` + `record_event()` | ✅ done 2026-10-27 — migration verified on SQLite **and Postgres 16** (upgrade/downgrade, no drift) |
| P2 | FastAPI CRM API: admin auth (pwdlib Argon2, DB sessions, httpOnly cookie, `create-admin` CLI), contacts/dealers CRUD, pipeline board, request list/detail, timelines, notes, cancel, review queue, quote review, re-evaluate, resolve (pick winner / close), stats; CORS + Origin check; in-house rate limiter | ✅ done 2026-10-27 |
| P3 | Public intake (`/api/public/quote-requests`): Pydantic validation, honeypot + signed form token, rate limit, contact dedupe (keep + flag), background outreach | ✅ done 2026-10-27 |
| P4 | `crm_service` replaces `hubspot_service` (Stage 3 dealer pull, Stage 20 lookup, result write-back); replies/quotes/outbound emails stored; every event on the timeline | ✅ done 2026-10-27 |
| P5 | `web/` scaffold: Next.js 16.4.3 + shadcn/ui + Tailwind 4, admin shell, login, `proxy.ts`, `/api` rewrite, typed API client, Vitest + Playwright | ✅ done 2026-10-27 |
| P6 | `web/` pages: pipeline board, requests table, request detail (quotes side by side, replies, sent emails, notes, timeline, actions), new request, review queue, contacts, dealers (list/new/detail), public intake form + thank-you | ✅ done 2026-10-27 |
| P7 | HubSpot code removed (moved to `_to_delete/`), HubSpot env vars and docs removed; end-to-end tests (backend integration + Playwright) | ✅ done 2026-10-27 |
| P8 | Deployment (backend + web, Postgres on Neon) + real SendGrid inbound test | 🔄 in progress — Neon Postgres, backend on Railway (`/health`: database true, OpenAI configured), web on Vercel, first admin created and login works. Still open: domain, SendGrid setup, real inbound test |

## Now

- P8: **real end-to-end test passed on 2026-11-14** (Resend demo): request REQ-0270CD5D3AB8, outreach to 4 real test inboxes, 4 replies received via the Resend webhook, 3 checked in the review queue, winner Test Dealer 3 (GBP 17,400) chosen by Python and the fixed winner notification arrived in its inbox. Fixes from the test are live: AI extraction retry + output/input caps, sidebar review badge auto-refresh, dealer name filled from the dealers table when the AI leaves it empty.

## Next (3 steps)

1. Set `QUOTE_WINDOW_HOURS` back to 24 on Railway; run one more short test to confirm no "AI extraction failed" with the retry fix.
2. Record the 60-second demo video (`business/outreach/demo-video-script.md`, "Preparing the sample data"); then post on LinkedIn (`business/social-posts.md`, updated 2026-11-14).
3. Docs: CRM_SPEC.md §14 sign-off; demo video + LinkedIn posts/groups, then pilot outreach (UK/US).

## Blocked / needs Donia

| Item | Needed for |
|---|---|
| Review CRM_SPEC.md §14 "implementation notes" (additive details decided during the build, incl. one bug fix in the outreach greeting) | sign-off |
| Resend API key, receiving MX on `parse.getchairfill.co.uk`, webhook secret; then `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `RESEND_INBOUND_DOMAIN`, `RESEND_WEBHOOK_SECRET` on Railway | P8 real inbound test (demo) |
| SendGrid: only when a paying client arrives, on the client's own account (runbook B in `docs/EMAIL_PROVIDERS.md`) | client deployments |
| Guide §58 business rules (below) — only if Donia wants to change the safe defaults | anytime |

## Business rules still open (guide §58) — safe defaults kept, not invented

| Rule | Current safe default |
|---|---|
| Q10 What is a "valid quote"? | Stage 16 checks only: required fields, price > 0, supported currency, known active dealer, not `needs_review` |
| Q11 Lowest = vehicle price only, or total incl. fees/shipping? | vehicle price only (`additional_fees` stored, not added) |
| Q12 Ties | `TIE_BREAK_RULE=manual_review` → request goes to review |
| Q12 Late replies | stored, flagged and extracted, but never compared |
| Q12 Duplicate replies | deduped by Message-ID per request |
| Q12 Missing price | quote → needs review / invalid, never guessed |
| Q12 No replies | → `NO_VALID_QUOTES` (or `NEEDS_REVIEW` if quotes are still waiting for review) |
| Q13 Delivery time / availability / condition affect winner? | no — stored only |
| Q6 Multiple currencies | `SUPPORTED_CURRENCIES=USD,EUR,GBP`, Frankfurter conversion (live call still unverified) |
| Q7 Human approval step | fully automated, except review for ties/ambiguous quotes |

## Test status

| Suite | Result | When |
|---|---|---|
| Backend `pytest` (SQLite, cloud copy, Python 3.13) | **156 passed** (127 + 29 Resend tests) | 2026-11-13 |
| Backend `pytest` (SQLite, fresh venv, Python 3.14) | 102 passed (older run) | 2026-11-04 |
| Backend `pytest` on Postgres 16 (`TEST_DATABASE_URL`) | **102 passed** | 2026-10-27 |
| Alembic migration | upgrade / downgrade / `alembic check` clean on SQLite + Postgres | 2026-10-27 |
| `web/` Vitest + React Testing Library | **57 passed** (new login show/hide password test) | 2026-11-04 |
| `web/` Playwright E2E (desktop + mobile, real backend) | **9 passed** | 2026-10-27 |
| `web/` `tsc --noEmit`, `eslint`, `next build` | clean | 2026-10-27 |

## Session log

| Date | What was built | Tests | What's left |
|---|---|---|---|
| 2026-10-18 | Session 1 (P0): read CLAUDE.md, README.md, guide (§1, §4, Stages 1–3, 20, §29–§32, §37, §43, §49, §58, §59) and all of `app/` + `tests/`. Checked current versions: Next.js latest stable **16.4.2** (npm, 0 audit findings), React 19.3.1, shadcn CLI 4.22.0, Tailwind 4.3.3, Vitest 5.0.5, Playwright 1.64.1, RTL 16.3.3; FastAPI docs recommend `pwdlib[argon2]` + `PyJWT`. Recorded P0 decisions in CLAUDE.md. Created `PROGRESS.md` and `CRM_SPEC.md` v0.1 (draft). Added both to CLAUDE.md file table (README Docs index did not save — re-added in session 2). **No app code changed.** | 31 passed (baseline) | Donia's approval of CRM_SPEC.md + answers to Q-1…Q-11; commit the pending SendGrid changes |
| 2026-10-26 | Session 2 (P0 close): explained and recorded Donia's answers to Q-1…Q-11 in CRM_SPEC.md (auth libs, in-house rate limiter, intake fields + condition/colour/needed-by + consent, outreach to all active dealers with `makes` kept for a later brand filter, keep-and-flag contact rule, budget currency, clean-text-only replies, admin-created requests, admin winner pick in review, Next.js rewrites). CRM_SPEC.md marked v1.0 APPROVED; CLAUDE.md, README.md (Roadmap + Docs index) updated. **No app code changed.** | 31 passed (code unchanged) | Start P1; commit pending SendGrid changes |
| 2026-10-27 | Session 3 (business docs): created `business/` with `uk/` and `us/` folders — target clients, lead sources + outreach rules (PECR / CAN-SPAM), pilot + normal pricing (working suggestion), lead-list templates; shared pilot rules in `business/README.md`. Indexed in CLAUDE.md + README.md. Planned repo name `ai-automotive-broker` (private). **No app code changed.** | 31 passed (code unchanged) | Donia: create repo + push; start P1 |
| 2026-10-27 | Session 3b: added the file-index rule to CLAUDE.md (every .md/.pdf/.csv/doc file gets a row); UK target cities + US target states/cities with pilot plans and call times; pilots set to 2 in the UK + 2 in the US. **No app code changed.** | 31 passed (code unchanged) | Donia: create repo + push; start P1 |
| 2026-10-27 | Session 4 (P1–P7, autonomous while Donia set up GitHub): CRM models + Alembic (SQLite + Postgres), pipeline/timeline single writers, admin auth + sessions + rate limiter + CLI, full admin API, public intake with spam checks, CRM replaces HubSpot end to end (HubSpot code → `_to_delete/`), outreach greeting bug fixed (`{{dealer_name}}`), `web/` built on Next 16.4.3 + shadcn (all 7 UI skills loaded; design system from ui-ux-pro-max), every CRM_SPEC §9 page, Vitest + Playwright suites, README rewritten, CLAUDE.md/CRM_SPEC.md updated. Visual check by screenshots (desktop + phone). | 102 pytest (SQLite + Postgres), 56 Vitest, 9 Playwright — all pass | Donia: commit/push, review CRM_SPEC §14, P8 accounts |
| 2026-10-27 | Session 5 (business leads): 6 lead CSVs via Composio Google Maps, chains/groups removed — US: San Diego 110, San Francisco 110, Los Angeles 102; UK: Birmingham 108, Leeds 108, Manchester 109. Tier A (name says broker) is small (SD 16, SF 19, LA 60, BHM 3, LDS 7, MAN 6); rest are tier B dealers to verify. Source docs + indexes updated. **No app code changed.** | 102 pytest, 56 Vitest, 9 Playwright (code unchanged) | Donia: BBB pull, verify tier B, decide on Apollo enrichment (credits), commit/push |
| 2026-10-27 | Session 5b (business leads, cont.): DMV licence lookup (224 CA autobroker records, 159 Active) + Companies House (5 UK Ltd) + software research doc; MASTER US CSV 202 rows (155 Active DMV, no chains + 47 Maps tier A marked Not verified); then DMV detail pages scraped for all 155 (owner, wholesale-only flag, expiry; 29 wholesale-flag, none suspended) and call_priority A/B/C added. **No app code changed.** | 102 pytest, 56 Vitest, 9 Playwright (code unchanged) | Donia: manual website check of 47 Not-verified rows, ask retail question on calls, commit/push |
| 2026-10-28 | Website lookup for the 134 master rows with no website (Google Maps text search, accepted only on phone match or exact name+city): 16 websites added (84 of 202 now have one), 3 rows flagged as permanently closed on Maps, 23 have a Maps listing with no website. Remaining ~92 had no Maps match (phone-call list). **No app code changed.** | code unchanged | Donia: call/verify rows without website, closed-flag rows |
| 2026-10-28 | UK master CSV built: 21 tier A leads (16 Google Maps + 5 Companies House); tier B and the 4 source CSVs moved to `_to_delete/uk-leads-2026-10-27/`. **No app code changed.** | code unchanged | Donia: verify the 21 (Ltd vs sole trader), London Maps list still to do |
| 2026-10-28 | London tier A added to UK master: 9 Google Maps leads (80 searches, 549 places, filtered by name and London address; excluded insurance, customs, EV chargers, car buyers and non-UK results). UK master now 30 rows. Owner names and emails still empty for all UK rows. | code unchanged | Donia: verify Ltd vs sole trader, Smart Leasing and Best Car Finder area |
| 2026-10-28 | UK master expanded to 71 rows: +25 Companies House target-area companies (SIC 45112/45111/77110 sweeps; London/Home Counties, Solihull, Greater Manchester, West Yorkshire; "group" names excluded) and +16 FCA Register car finance/leasing firms (fit B, Authorised only). Docs updated (CLAUDE.md, README.md, business/README.md, leads/README.md, lead-sources.md). A backup of the 30-row master is in `_to_delete/`. **No app code changed.** | code unchanged | Donia: pick Apollo/Vibe (credits) or Companies House directors for owner emails; verify the 25 new shared-address and very-new companies; check the Autotrader-named firm; BVRLA, Autotrader, Motors.co.uk and Trustpilot still to do |
| 2026-10-28 | BVRLA Leasing Broker directory checked (postcode search near London, Birmingham, Manchester, Leeds): +19 leads with phone and website (18 fit B, 1 fit A). UK master now 90 rows (39 websites, 43 phones). New `uk-tier-a-all-sources.csv` = 56 fit A leads from all sources. The old 30-row backup in `_to_delete/` is a subset of the master and was left there for Donia to delete. **No app code changed.** | code unchanged | Donia: delete the old backup file; choose Apollo/Vibe or Companies House directors for owner emails; Autotrader, Motors.co.uk and Trustpilot still to check |
| 2026-10-29 | Verified the 34 fit-B UK rows (16 FCA + 18 BVRLA) via website, FCA and search checks. Result: 62 verified, 18 rejected, 10 unverified (7 sites unreachable: 403, 522 or DNS; 3 need a manual check). Single UK master kept (90 rows, `status` column); `uk-tier-a-all-sources.csv` moved to `_to_delete/`. Verification rule drafted and documented in `business/uk/lead-sources.md` (not yet confirmed by Donia). | No app code changed. | Donia: confirm the verification rule; decide lease-only brokers (currently rejected); delete `_to_delete/` copies and the project copy of tier A. Retry 10 unverified rows later. |
| 2026-10-29 | Recheck: Streamline verified; Car Finance R Us and Moto rejected; 20 rejected leads moved out of the master to `_to_delete/2026-10-29-uk-rejected-leads.csv`. UK master now 70 leads: 63 verified, 7 unverified (unreachable sites; Mac browser also blocked for 4). | No app code changed. | Donia: confirm the verification rule and lease-only rule; retry the 7 unverified sites later; delete the project copy of tier A and `_to_delete/` backups. |
| 2026-11-03 – 2026-11-04 | Session 6 (P8 deployment): private GitHub repo `ai-automotive-broker` (Donia pushed from her Mac); `business/` and `*.bundle` gitignored. Neon Postgres (asyncpg; the `channel_binding=require` option must be removed from the URL), backend on Railway via Dockerfile (`sqlalchemy[asyncio]` for greenlet; `${PORT}` honored), web on Vercel (root directory `web`, `API_BASE_URL`), `WEB_ORIGIN` set, first admin created, login works. Login form got a show/hide password button. OpenAI key set; account lists `gpt-6.1-sol`, `gpt-6-astra`, `gpt-6.1-terra`, `gpt-6-luna`, `gpt-4.1`. SendGrid not yet configured (no domain). | 102 pytest, 57 Vitest (run 2026-11-04) | Domain → SendGrid → real end-to-end test; docs; CRM_SPEC §14 sign-off |
| 2026-11-04 | Business: pilot website scan of 5 UK lead sites (homepage software signals; `business/uk/website-pilot-scan-2026-11-04.md`), social launch posts for LinkedIn, Facebook, X and Instagram (`business/social-posts.md`). README, CLAUDE.md, business/README.md updated. **No app code changed.** | code unchanged | Scan the 18 remaining UK sites in batches of 10, then the US list |
| 2026-11-10 | Session 7 (P8 prep): `scripts/check_openai.py` (real OpenAI call, fake data) confirmed gpt-4.1-mini works with the strict schema; `gpt-6.1-sol` is NOT on the key. Found and fixed two issues: (1) dealer currency written as "pounds"/"£" was rejected as unsupported -> extraction prompt now asks for ISO codes + Python `normalize_currency_code` (symbols/words -> GBP/USD/EUR; "$" read as USD); (2) outreach emails had no sender identity -> Python appends a fixed signature from `OUTREACH_SENDER_NAME/BUSINESS/EMAIL` and strips any AI sign-off. One existing test (integration happy path) updated on purpose: it compared the exact email body, which now includes the signature. Finding: SendGrid Inbound Parse signing is enabled through the SendGrid API (security policy), not the Event Webhook toggle. `OPENAI_MODEL=gpt-4.1-mini` set on Railway; 4 test dealers added in the CRM. | 127 pytest pass (SQLite, cloud copy; 102 old + 25 new) | Run `pytest` on the Mac; SendGrid trial + domain auth on `getchairfill.co.uk` (Cloudflare DNS), Inbound Parse on a `parse.` subdomain, real end-to-end test |
| 2026-11-13 | Session 8 (email provider): SendGrid trial is unavailable in Pakistan, so added **Resend** next to SendGrid behind `EMAIL_PROVIDER=resend\|sendgrid` (`get_email_service()`; same methods, pipeline untouched). New: `resend_service.py` (POST /emails, fetch received email, raw download), `email_provider.py`, Svix HMAC verifier, `POST /webhooks/resend/inbound` (verify -> ignore other events -> dedupe on `email_id` -> background fetch -> existing reply pipeline; never drops a reply: raw MIME, then parsed fields, then a placeholder to manual review), health shows `email_provider`/`email_configured`. Reply-to is `reply+<request_id>@RESEND_INBOUND_DOMAIN`. Winner text shared by both providers. Runbook `docs/EMAIL_PROVIDERS.md` (Resend demo + SendGrid new-client checklist). Resend domain `getchairfill.co.uk` Verified (Ireland), DNS added manually in Cloudflare. Existing SendGrid tests untouched. | 156 pytest pass (SQLite, cloud copy; 127 old + 29 new) | Run `pytest` on the Mac; Resend API key, receiving MX on `parse.` (replace SendGrid MX), webhook, Railway variables, real end-to-end test |
| 2026-11-14 | Session 9 (real E2E test, Resend): Resend API key (full access), receiving on `parse.getchairfill.co.uk` (MX receive-euw1), webhook `email.received`, Railway variables, `QUOTE_WINDOW_HOURS=1` for the test. Test passed end to end (see Now). Bugs found and fixed: (1) gpt-4.1-mini sometimes produced runaway, truncated JSON -> `extract_quote` now caps output (1000 tokens) and input (20,000 chars) and retries up to 3 times before manual review; (2) sidebar review badge was fetched once -> refreshes every 30 s; (3) empty AI dealer name -> filled from the dealers table by sender email. Commits `17a6bb5`, `be0f51d` (+ dealer-name fix). | 159 pytest pass (cloud + Mac), 57 Vitest, typecheck clean | `QUOTE_WINDOW_HOURS` back to 24; DKIM on `parse` still pending (non-blocking) |
| 2026-11-14 | Winner notification now ends with the same fixed signature as outreach (`app/utils/signature.py`, from `OUTREACH_SENDER_*`, fallback "Automotive Broker"). Business docs: social posts and demo video script updated to the live-test status (test dealer inboxes only) + a no-wait recording plan. | 161 pytest pass (2 new) | Record demo video; LinkedIn groups |
| 2026-11-15 | Admin CRM redesign ("Modern SaaS" look, Donia's request): new tokens in `globals.css` (indigo primary, soft canvas, layered card shadows, deep-ink sidebar), restyled shadcn primitives (button, card, table, input), new shared components (`StatCard`, `Avatar`, `StageProgress` 5-step bar), restyled shell, pipeline board, request detail, review queue, tables and login. No API, text, test id or behaviour changed; public intake form untouched. E2E helper fix: `getByLabel("Password", { exact: true })` (the show-password button from 2026-11-04 had made the old selector ambiguous). | web: 60 Vitest (3 new), typecheck, lint, build, 9 Playwright all pass (cloud); backend unchanged (161 pytest) | Donia: run web tests on the Mac, commit, push; say what to adjust in the look |
