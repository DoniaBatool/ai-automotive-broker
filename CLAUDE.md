# CLAUDE.md — AI-Driven Automotive Broker

## Project Overview

Automated automotive dealer quote broker. Customer submits a vehicle
request in HubSpot → Python (FastAPI) backend pulls active dealers from
HubSpot → OpenAI drafts one outreach email → Mailgun broadcasts it to
matched dealers → dealer replies are collected via Mailgun's inbound
webhook for a fixed 24-hour window → replies are cleaned (email + regex +
BeautifulSoup4, PyMuPDF for PDFs) → OpenAI (Responses API) extracts a
structured `DealerQuote` per reply → Pydantic validates it → Python
applies deterministic business rules and selects the lowest valid quote
→ Python looks up the winning dealer in HubSpot → Mailgun sends a fixed,
non-AI notification to the winner.

Full spec: `AI_Automotive_Broker_Complete_Implementation_Guide.md` in
this folder --- read it before changing any stage's behavior. It documents
which decisions come from the client's original methodology vs. which
were refined during implementation (Section 57), and lists open
questions that must be confirmed with the client before finalizing
business rules (Section 58).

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
> (This project is a backend-only service with no UI yet --- not applicable until a UI is added.)

### 5. Always Use Latest Tech Stack
> Before choosing any library: WebSearch first.
> Search: "latest [framework] 2026 best practices" — never assume training data is current.
>
> Already applied for this project (August 2026): OpenAI **Responses API**
> (not Chat Completions/Assistants --- Assistants sunsets Aug 26, 2026),
> HMAC-signed Mailgun + HubSpot v3 webhook verification, SQLAlchemy 2.0
> async + aiosqlite for persistence, Frankfurter for currency conversion.

### 6. Skill vs Plugin vs MCP
> - Skill: reusable instructions, no external API
> - Plugin: bundle of skills + MCPs for a whole domain
> - MCP: calls an external service/API/filesystem

## Current Status

- [x] Project scaffolded (folder structure, CLAUDE.md, README, requirements.txt, .env.example, Dockerfile, git init)
- [x] Stage 1-3: HubSpot form + webhook + dealer pull (webhook + HubSpot API client scaffolded; exact form/object field names still TODO with client)
- [x] Stage 4-5: AI outreach email + Mailgun broadcast
- [x] Stage 6-9: Mailgun inbound + email/HTML/PDF cleaning
- [x] Stage 10-16: OpenAI extraction (strict-schema compliant) + Pydantic validation
- [x] Stage 17-19: currency normalization (Frankfurter API --- live call not network-verified from this sandbox, see README) + winner selection
- [x] Stage 20-21: HubSpot lookup + final notification
- [x] Background job for the 24-hour window (APScheduler, single-worker)
- [x] Persistent storage (SQLite via SQLAlchemy async --- swap DATABASE_URL for Postgres in production)
- [x] Configurable tie-break rule (default: manual_review, per guide Stage 54)
- [x] Tests (pytest --- 29 passing, incl. one full-pipeline integration test)

Client questions from guide Section 58 are **not yet answered** — several
stages below are built with safe defaults/TODOs until confirmed. See
README.md's "Status / what's still open" for the current list.
