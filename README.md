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
                    OpenAI (Responses API) --> structured DealerQuote
                                   |
                                   v
                         Pydantic validation
                                   |
                    (after 24h window closes, background job)
                                   |
                  Python: normalize currency, pick lowest valid quote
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
  main.py              FastAPI app + lifespan (starts the 24h window checker)
  api/webhooks.py       HubSpot + Mailgun inbound webhook receivers (signature-verified)
  services/
    hubspot_service.py  Active dealer pull, winner lookup
    mailgun_service.py  Outbound broadcast, winner notification, reply-to correlation
    openai_service.py   AI outreach email + structured quote extraction (Responses API)
    email_service.py    Orchestrates parsers into clean dealer-reply text
    quote_service.py    Ties extraction -> validation -> storage -> winner -> notify together
    currency_service.py Currency normalization (stub --- needs a real FX provider)
  parsers/               email MIME parsing, HTML cleaning, PDF text extraction
  business/              validation, duplicate detection, winner selection rules
  schemas/               CustomerRequest, DealerQuote (Pydantic)
  jobs/quote_window.py   Background job that evaluates requests after the 24h window
  utils/                 config, structured logging, webhook signature verification
  store.py               In-memory request/quote store (swap for a real DB before production)
tests/                    pytest suite (19 tests as of this scaffold)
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

- `GET /health` --- liveness check.
- `POST /webhooks/hubspot` --- HubSpot form-submission webhook (v3-signature verified).
- `POST /webhooks/mailgun/inbound` --- Mailgun inbound-route webhook (HMAC verified).

## Test

```bash
pytest
```

## Status / what's still open

This is a working scaffold covering the guide's full pipeline end to
end, built with safe defaults where the client hasn't confirmed a rule
yet. Before this goes to production, confirm the guide's Section 58
questions with the client and address:

- **Database**: `app/store.py` is in-memory only --- fine for a single
  local run, not for multiple workers or a real deployment. Swap in
  Postgres/SQLite per guide Section 31/49.
- **HubSpot schema**: `hubspot_service.py` and the webhook payload
  parsing in `api/webhooks.py` use placeholder property/field names ---
  replace with the client's actual custom-object schema (guide Stage 1,
  Section 43 checklist).
- **Currency conversion**: `currency_service.py` only handles
  same-currency; wire up a real exchange-rate API if multi-currency
  quoting is in scope (guide Stage 17, Section 58 Q6).
- **Tie-breaking rule**: `business/winner.py` raises `TieError` rather
  than guessing --- the client must confirm a rule (guide Stage 54,
  Section 58 Q12).
- **Background job**: `apscheduler` (in-process) is fine for one
  worker; for multi-worker/production, replace with a real task queue
  or cron-triggered worker backed by a shared database (guide Stage 8).
- **Model name**: confirm `gpt-4.1` (in `openai_service.py`) is still
  the right model choice at build time.

## Working style

See `CLAUDE.md` for the mandatory rules this project follows (auto-eval
after every feature, README kept current, latest-tech-stack checks,
etc.).
