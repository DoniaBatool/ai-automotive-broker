# AI-Driven Automotive Broker

Automated dealer-quote broker: a customer's vehicle request goes out to
matched dealers as one AI-drafted email; dealer replies are collected
for a fixed 24-hour window, extracted into structured quotes by AI,
validated and compared by deterministic Python logic, and the lowest
valid quote's dealer is notified as the winner.

Full functional spec: `AI_Automotive_Broker_Complete_Implementation_Guide.md`
in this folder. Working rules for changes to this project:
`CLAUDE.md`.

## Architecture

```
HubSpot (CRM/form) --webhook--> FastAPI --> HubSpot (dealer pull)
                                   |
                                   v
                          OpenAI (draft 1 email)
                                   |
                                   v
                          Mailgun --> all matched dealers
                                   |
                         (dealers reply over ~24h)
                                   |
                                   v
                    Mailgun inbound webhook --> FastAPI
                                   |
                  email/HTML/PDF cleaning (stdlib email, BeautifulSoup4, PyMuPDF)
                                   |
                                   v
                    OpenAI (Responses API) --> structured DealerQuote --> SQLite/Postgres
                                   |
                                   v
                         Pydantic validation
                                   |
                    (after 24h window closes, background job)
                                   |
                  Python: normalize currency (Frankfurter API), pick lowest valid quote
                                   |
                                   v
                          HubSpot (confirm winning dealer)
                                   |
                                   v
                    Mailgun --> fixed winner notification
```

AI is used at exactly two points (drafting the outreach email;
extracting structured data from a dealer reply) --- never for
selecting the winner or sending mail. See `CLAUDE.md` for the full rule.

## Project layout

```
app/
  main.py              FastAPI app + lifespan (initializes the DB, starts the 24h window checker)
  api/webhooks.py       HubSpot + Mailgun inbound webhook receivers (signature-verified)
  services/
    hubspot_service.py  Active dealer pull, winner lookup
    mailgun_service.py  Outbound broadcast, winner notification, reply-to correlation
    openai_service.py   AI outreach email + structured quote extraction (Responses API, strict schema)
    email_service.py    Orchestrates parsers into clean dealer-reply text
    quote_service.py    Ties extraction -> validation -> storage -> winner -> notify together
    currency_service.py Currency normalization via Frankfurter (free, no-key exchange-rate API)
  parsers/               email MIME parsing, HTML cleaning, PDF text extraction
  business/              validation, duplicate detection, winner selection rules
  schemas/               CustomerRequest, DealerQuote (Pydantic)
  jobs/quote_window.py   Background job that evaluates requests after the 24h window
  utils/                 config, structured logging, webhook signature verification
  db.py, models.py        SQLAlchemy async engine/session + ORM tables (SQLite by default)
  repository.py           Async DB-backed persistence (create/read requests & quotes)
tests/                    pytest suite (29 tests as of this update, incl. a full-pipeline integration test)
```

## Setup

```bash
cd automotive-broker
python3 -m venv .venv && source .venv/bin/activate   # or your preferred env manager
pip install -r requirements.txt
cp .env.example .env   # fill in real credentials
```

## Run

```bash
uvicorn app.main:app --reload
```

This creates `automotive_broker.db` (SQLite) next to the app on first
run --- no separate database server needed. Point `DATABASE_URL` at a
Postgres DSN for production; nothing else needs to change.

- `GET /health` --- liveness check.
- `POST /webhooks/hubspot` --- HubSpot form-submission webhook (v3-signature verified).
- `POST /webhooks/mailgun/inbound` --- Mailgun inbound-route webhook (HMAC verified).

## Test

```bash
pytest
```

Every test gets its own throwaway SQLite file (see `conftest.py`) ---
tests never touch `automotive_broker.db` or each other's data.

## Status / what's still open

This is a working scaffold covering the guide's full pipeline end to
end, verified by 29 passing tests (including one exercising the whole
pipeline together, not just each piece in isolation) plus a live
smoke-test of both webhook endpoints. Built with safe defaults where
the client hasn't confirmed a rule yet.

Addressed in this update:
- **Database**: persistent SQLite (via SQLAlchemy async + aiosqlite),
  not in-memory. `app/db.py` / `app/models.py` / `app/repository.py`.
  Swap `DATABASE_URL` for a Postgres DSN when moving beyond a single
  worker --- the ORM code does not need to change.
- **Currency conversion**: wired to Frankfurter (frankfurter.dev), a
  free, no-API-key exchange-rate API, confirmed active as of August
  2026. **Important**: the actual live HTTP call could not be verified
  from the sandboxed environment this project was scaffolded in
  (outbound network there is allowlisted and blocked that host) ---
  the parsing/error-handling logic is unit-tested against Frankfurter's
  documented response shape, but run one real request once this is
  deployed somewhere with normal internet access before relying on it:
  `curl "https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD"`.
- **Tie-breaking**: configurable via `TIE_BREAK_RULE` (`.env`). Default
  is `manual_review` (raises rather than guessing, per the guide's
  explicit caution); `earliest_reply` is available once the client has
  actually confirmed that rule.

Still open --- confirm with the client (guide Section 58) before this
goes to production:
- **HubSpot schema**: `hubspot_service.py` and the webhook payload
  parsing in `api/webhooks.py` use placeholder property/field names ---
  replace with the client's actual custom-object schema (guide Stage 1,
  Section 43 checklist).
- **Background job**: `apscheduler` (in-process) is fine for one
  worker; for multi-worker/production, replace with a real task queue
  or cron-triggered worker (the database itself is already shared/durable).
- **Model name**: confirm `gpt-4.1` (in `openai_service.py`) is still
  the right model choice at build time.
- **Alembic**: schema changes currently use `create_all` (fine for a
  first deploy); add Alembic migrations before the schema needs to
  evolve under real data.

## Working style

See `CLAUDE.md` for the mandatory rules this project follows (auto-eval
after every feature, README kept current, latest-tech-stack checks,
etc.).
