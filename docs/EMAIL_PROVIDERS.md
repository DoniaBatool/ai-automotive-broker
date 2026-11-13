# Email providers: Resend (demo) and SendGrid (clients)

The backend can send and receive email through **Resend** or **SendGrid**.
One variable picks the provider; the pipeline code is the same for both.

| | Resend | SendGrid |
|---|---|---|
| Used for | The demo / our own testing | Paying-client deployments (the client's own account) |
| `EMAIL_PROVIDER` | `resend` | `sendgrid` (default) |
| Why | Free plan (3,000 emails/month, 100/day), no trial clock, signup works from Pakistan | The client methodology document names SendGrid; the client pays for it. Its trial is not available in Pakistan, so it is never on our own account |
| Send | `POST https://api.resend.com/emails` | `POST https://api.sendgrid.com/v3/mail/send` |
| Inbound | Receiving domain + `email.received` webhook (metadata only, body fetched through the API) | Inbound Parse route (full parsed form posted) |
| Webhook route | `POST /webhooks/resend/inbound` | `POST /webhooks/sendgrid/inbound` |
| Signature | Svix HMAC-SHA256 (`svix-id`, `svix-timestamp`, `svix-signature`; secret `whsec_...`) | ECDSA (`X-Twilio-Email-Event-Webhook-*` headers; public key) |
| Code | `app/services/resend_service.py` | `app/services/sendgrid_service.py` |

Pipeline code never names a provider: `outreach_service` and `quote_service` call
`get_email_service()` (`app/services/email_provider.py`). AI never sends email;
Python sends it through the active provider.

Switching provider changes only environment variables, never code. The reply
address is always `reply+<request_id>@<inbound domain>`, so a reply is matched to
its request the same way with either provider.

## Environment variables

| Variable | Provider | Meaning |
|---|---|---|
| `EMAIL_PROVIDER` | both | `resend` or `sendgrid`. Empty or unknown means `sendgrid` |
| `RESEND_API_KEY` | resend | API key (`re_...`). "Sending access" is enough to send. Fetching received emails needs a key that can read them: use "Full access" if the fetch returns 401/403 |
| `RESEND_FROM_EMAIL` | resend | e.g. `QuoteKeys <donia@getchairfill.co.uk>`; the domain must be verified in Resend |
| `RESEND_INBOUND_DOMAIN` | resend | Receiving subdomain, e.g. `parse.getchairfill.co.uk` |
| `RESEND_WEBHOOK_SECRET` | resend | Signing secret of the webhook (`whsec_...`) |
| `SENDGRID_API_KEY`, `SENDGRID_FROM_EMAIL`, `SENDGRID_INBOUND_DOMAIN`, `SENDGRID_WEBHOOK_PUBLIC_KEY` | sendgrid | See the SendGrid runbook below |
| `OUTREACH_SENDER_NAME`, `OUTREACH_SENDER_BUSINESS`, `OUTREACH_SENDER_EMAIL` | both | Fixed signature added by Python. The email defaults to the active provider's from-address |

`GET /health` shows `email_provider` and `email_configured` (true only when the
ACTIVE provider has all its variables). Never put keys in code, chat or git.

---

## Runbook A: Resend (demo)

Status for `getchairfill.co.uk` (2026-11-13): account created, domain added in
region Ireland (eu-west-1), sending records verified in Cloudflare. Receiving
and the webhook are still to do.

### A1. Account and domain
1. Sign up at resend.com with a permanent Gmail, free plan, no card, 2FA on.
2. Domains, Add Domain: name = the domain, region close to the backend (EU for UK dealers), custom return path `send`, **tracking off** (open/click tracking hurts cold outreach).
3. Choose **Manual setup** (not "Auto configure"). The domain also carries other records (Google Workspace mail, website), and a wrong automatic change can break them.
4. Add the records in DNS, all **DNS only** (no Cloudflare proxy):
   - TXT `resend._domainkey` (DKIM, copy the full value with the copy icon)
   - CNAME `rsend` and CNAME `send` (sending / SPF). These live on subdomains, so the root SPF and MX are untouched.
5. Wait until the domain shows **Verified** (took about 1 minute here).

### A2. API key
API keys, Create: name `broker-demo`, permission **Sending access** limited to the domain. Put it only in Railway variables as `RESEND_API_KEY`. If received-email fetching is refused (401/403), create a key with Full access instead.

### A3. Receiving (so dealer replies come back)
1. Domain page, **Enable receiving**. Resend shows one MX record.
2. **Use a subdomain only** (e.g. `parse`), never the root: the root MX belongs to the real mailbox (Google Workspace). Resend only receives when its MX has the lowest priority number on that name.
3. Add the MX record exactly as shown to DNS on the subdomain, DNS only.
4. If an old `parse` MX pointing at `mx.sendgrid.net` exists, delete it first (one name should point to one provider).
5. Set `RESEND_INBOUND_DOMAIN=parse.<domain>`.

### A4. Webhook
1. Webhooks, Add webhook. Endpoint: `https://<railway-backend-url>/webhooks/resend/inbound` (the Railway URL, not Vercel). Event: **email.received** only.
2. Copy the signing secret (`whsec_...`) into Railway as `RESEND_WEBHOOK_SECRET`.
3. The webhook has no email body. The backend fetches it with `GET /emails/receiving/{email_id}` and downloads the raw MIME (keeps PDF attachments). If the raw download fails it falls back to the parsed text/html; if the fetch fails, a placeholder reply goes to manual review. A reply is never dropped.
4. Resend delivers at least once, so the backend de-duplicates on `email_id` (in memory, one process; use Redis or the database if you run several workers).

### A5. Railway variables (demo)
`EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `RESEND_INBOUND_DOMAIN`, `RESEND_WEBHOOK_SECRET`, plus `OUTREACH_SENDER_*`. Redeploy and check `/health` shows `"email_provider": "resend", "email_configured": true`.

### A6. End-to-end test
Use only fake data and your own test inboxes. Add the test dealers (their emails are your own test inboxes), submit the intake form, wait for the outreach, reply from each inbox with a different price, then check the request timeline (replies, quotes, winner, notification). Shorten `QUOTE_WINDOW_HOURS` for the test (e.g. 0.05) and set it back after.

### Limits to remember
Free plan: 100 emails/day, 3,000/month, shared by sending and receiving. Cold outreach to real dealers should not go out from a domain used for another brand.

---

## Runbook B: SendGrid for a new client

Use this when a paying client gets their own deployment. **The client owns the SendGrid account** (their name, their card); we configure it. Do not use our own account: SendGrid has no free plan (a 60-day trial of 100 emails/day, not available in Pakistan; paid plans start around $19.95/month, check current pricing).

Whole-project checklist for a new client (same project, SendGrid):
1. Client's own accounts: Neon (database), Railway (backend), Vercel (web), OpenAI key, SendGrid, domain registrar/DNS.
2. Backend variables: `DATABASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` (verify with `python scripts/check_openai.py --model <model>`), `EMAIL_PROVIDER=sendgrid`, the `SENDGRID_*` set below, `OUTREACH_SENDER_*` (the client's name and business, never ours), `WEB_ORIGIN`, `APP_SECRET_KEY`, `ADMIN_EMAIL`, `COOKIE_SECURE=true`, `RUN_SCHEDULER=true` (one process only). Web: `API_BASE_URL`.
3. Create the first admin once (`create-admin` command), log in, add the client's real dealers in the CRM (never hard-coded).
4. SendGrid steps B1 to B5, then the end-to-end test (A6 steps, with the client's dealers replaced by test inboxes first).

### B1. Sender identity
Settings, Sender Authentication, **Authenticate Your Domain** (preferably a sending subdomain such as `mail.<client-domain>`). Add the 3 CNAME records it shows to DNS, **DNS only**, then Verify. Set `SENDGRID_FROM_EMAIL` to an address on that domain.

### B2. API key
Settings, API Keys, Create: **Restricted Access**, only Mail Send. Store it as `SENDGRID_API_KEY` in Railway.

### B3. Inbound domain
Pick a subdomain for replies, e.g. `parse.<client-domain>`. Add an MX record: name `parse`, value `mx.sendgrid.net`, priority 10, DNS only. Set `SENDGRID_INBOUND_DOMAIN=parse.<client-domain>`.

### B4. Inbound Parse route
Settings, Inbound Parse, Add Host & URL: receiving domain `parse.<client-domain>`, destination `https://<railway-backend-url>/webhooks/sendgrid/inbound`. Option "POST the raw, full MIME message" is better (keeps attachments) but not required.

### B5. Signed webhook (ECDSA)
The route rejects any request without a valid signature. For Inbound Parse, signing is switched on through SendGrid's API (check the current SendGrid docs before running): create a webhook security policy with signature enabled (`/v3/user/webhooks/security/policies`), then attach it to the parse host (`PATCH /v3/user/webhooks/parse/settings/{hostname}` with `security_policy`). Copy the public key it returns into `SENDGRID_WEBHOOK_PUBLIC_KEY`. Headers used: `X-Twilio-Email-Event-Webhook-Signature` and `-Timestamp`, verified over the raw body in `app/utils/webhook_security.py`.

### Switching a running deployment between providers
Change `EMAIL_PROVIDER` and the matching variables, redeploy, check `/health`. Requests already in their 24-hour window keep their original reply-to address, so switch only when no request is open, or the replies go to the old provider's domain.

## Tests
`tests/test_resend_provider.py` covers the switch, the Resend send payload, the Svix signature (valid, tampered, wrong secret, stale, several signatures, missing parts), the webhook (bad signature, other event types, no correlation, duplicate delivery, hand-off to the pipeline) and the fallbacks. The older SendGrid tests are unchanged. Real Resend/SendGrid calls are never made in tests.
