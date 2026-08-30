# AI-Driven Automotive Broker --- Complete Implementation Guide

> **Purpose:** This document is a practical, step-by-step implementation
> reference for the automotive dealer quote automation project discussed
> in this conversation.
>
> **Important:** The original methodology document defines the core
> business flow. During our discussion, we refined the implementation
> approach---most importantly, replacing SendGrid with Mailgun and using
> OpenAI Structured Outputs + Pydantic for reliable quote extraction.
> Where this guide adds an implementation recommendation beyond the
> original methodology, it is marked as a **Recommended Implementation
> Decision**.
>
> **2026 update:** Three sections were revised to match current (2026)
> industry practice: Stage 13/27 now target the OpenAI **Responses API**
> instead of the legacy Chat Completions pattern (OpenAI's Assistants API
> is being fully sunset on **August 26, 2026**, and Responses is the
> officially recommended interface for all new projects, including
> Structured Outputs); Section 37 now includes concrete Mailgun and
> HubSpot webhook signature-verification code instead of a generic
> instruction; and the `DealerQuote` schema (Stage 12 / Section 26) adds a
> `needs_review` field so ambiguous extractions are routed to manual
> review instead of being silently rejected.

------------------------------------------------------------------------

## 1. Project Goal

Build an automated automotive broker workflow in which:

1.  A customer submits a vehicle request.
2.  The request is captured in HubSpot.
3.  The Python backend receives the request through a webhook.
4.  Python retrieves the active dealer records from HubSpot.
5.  OpenAI generates one professional dealer-outreach email.
6.  Mailgun sends that email to all matched dealers.
7.  Dealers reply with their quotes.
8.  Mailgun receives those replies and sends them to the Python backend
    through an inbound webhook.
9.  Python keeps collecting replies for a fixed **24-hour bidding
    window**.
10. Dealer replies are parsed and cleaned.
11. OpenAI converts the cleaned dealer response into structured quote
    data.
12. Pydantic validates the structured data.
13. Python applies deterministic business rules and identifies the
    lowest valid quote.
14. Python looks up the winning dealer in HubSpot to confirm the correct
    CRM record/recipient.
15. Mailgun sends the final fixed notification to the winning dealer.
16. The final result can be written back to HubSpot if required by the
    final implementation.

The original methodology specifically defines HubSpot as the
customer-facing CRM/intake form and system of record for dealer data,
while a custom Python backend performs the processing. It also specifies
a fixed 24-hour response window and a post-selection HubSpot dealer
lookup. \[Source: project methodology document.\]

------------------------------------------------------------------------

# 2. Core Architecture

``` text
                         CUSTOMER
                            |
                            v
                  +-------------------+
                  |   HubSpot Form    |
                  +-------------------+
                            |
                            | Webhook
                            v
                  +-------------------+
                  |  Python Backend   |
                  |     FastAPI       |
                  +-------------------+
                     |            |
          HubSpot API|            |OpenAI API
                     v            v
             +-------------+   +---------+
             | Active      |   | OpenAI  |
             | Dealers     |   |   LLM   |
             | in HubSpot  |   +---------+
             +-------------+       |
                                    v
                              Dealer Email
                                    |
                                    v
                              +-----------+
                              |  Mailgun  |
                              +-----------+
                                    |
                         Sends to all matched
                              dealers
                                    |
                                    v
                         +------------------+
                         | Dealer Replies   |
                         +------------------+
                                    |
                                    | Mailgun Inbound Webhook
                                    v
                              Python Backend
                                    |
                                    v
                         Email Parse + Cleaning
                                    |
                                    v
                              Clean Text
                                    |
                                    v
                             OpenAI Structured
                                Output
                                    |
                                    v
                              Pydantic Model
                                    |
                                    v
                          Python Business Rules
                         /       |        \
                  validation   compare   currency
                                    |
                                    v
                             Winning Dealer
                                    |
                                    v
                             HubSpot Lookup
                                    |
                                    v
                         Verified CRM Record
                                    |
                                    v
                               Mailgun
                                    |
                                    v
                         Winner Notification
```

------------------------------------------------------------------------

# 3. Technology Stack

## Core

  -----------------------------------------------------------------------
  Component               Technology              Purpose
  ----------------------- ----------------------- -----------------------
  CRM                     HubSpot                 Customer intake +
                                                  dealer records

  Backend                 Python                  Main
                                                  application/business
                                                  logic

  API Framework           FastAPI                 Webhooks and backend
                                                  API

  Email Provider          Mailgun                 Outbound + inbound
                                                  email

  LLM                     OpenAI                  Email generation +
                                                  quote understanding

  LLM Client              OpenAI Python SDK       Calls OpenAI models

  Validation              Pydantic                Structured data/schema
                                                  validation

  Email Parsing           Python `email`          Parse MIME messages

  HTML Cleaning           BeautifulSoup4          Convert HTML email to
                                                  readable text

  Text Cleaning           Python `re`             Regex-based cleanup

  PDF Extraction          PyMuPDF                 Extract text from PDF
                                                  quotations

  HTTP                    `httpx`                 API calls when direct
                                                  REST requests are
                                                  preferred

  Configuration           `python-dotenv` /       Secrets/configuration
                          environment variables   

  Testing                 `pytest`                Unit/integration
                                                  testing

  Logging                 Python `logging`        Application
                                                  observability
  -----------------------------------------------------------------------

## Important

`email` and `re` are part of Python's standard library. They do **not**
need to be installed with pip.

Suggested install:

``` bash
pip install fastapi uvicorn openai pydantic pydantic[email] beautifulsoup4 pymupdf httpx python-dotenv pytest
```

Depending on the final implementation, additional packages may be added.

------------------------------------------------------------------------

# 4. What Each System Does

## HubSpot

HubSpot is the CRM and source of truth for:

-   Customer request/intake
-   Dealer records
-   Dealer contact information
-   Dealer status
-   Relevant custom properties
-   Potential final winning-dealer result

The original methodology specifies dealer records as a **custom object**
in HubSpot.

## Python Backend

Python controls the workflow:

-   Receive HubSpot webhook
-   Validate customer request
-   Query HubSpot
-   Prepare AI input
-   Call OpenAI
-   Send through Mailgun
-   Receive dealer replies
-   Parse/clean emails
-   Extract quote data
-   Validate quotes
-   Apply business rules
-   Select winner
-   Look up winner in HubSpot
-   Send final Mailgun notification
-   Log errors and events

## OpenAI

AI should be limited to tasks that genuinely require language
understanding.

Recommended AI responsibilities:

1.  Generate dealer outreach email.
2.  Extract structured quote information from messy dealer replies.

The original methodology describes the second AI point as **AI Quote
Selection**. In our refined implementation, the safer design is to use
AI primarily for understanding/extracting the replies and let
deterministic Python logic perform the numeric/business-rule comparison.

## Mailgun

Mailgun handles:

-   Outbound dealer email
-   Inbound dealer replies
-   Inbound webhook to Python
-   Final winner notification

------------------------------------------------------------------------

# 5. Important Architecture Principle

## AI should not control everything.

Use AI where natural-language understanding is required.

Use Python where deterministic logic is required.

### AI

-   Understand customer requirements.
-   Generate dealer outreach email.
-   Understand messy dealer replies.
-   Extract quote information.

### Python

-   Validate input.
-   Parse email.
-   Clean HTML.
-   Remove unwanted text.
-   Validate quote data.
-   Check duplicate quotes.
-   Validate allowed dealer.
-   Normalize currency.
-   Compare prices.
-   Select lowest valid quote.
-   Look up dealer in HubSpot.
-   Send emails through Mailgun.
-   Manage the 24-hour window.
-   Handle errors/retries/logging.

This separation makes the system easier to debug and reduces unnecessary
AI calls.

------------------------------------------------------------------------

# 6. Stage-by-Stage Implementation

# Stage 1 --- Lead Capture

## Business flow

Customer fills a HubSpot-hosted form.

Example information:

``` text
Customer Name
Customer Email
Phone
Vehicle Make
Vehicle Model
Year
Trim
Required Features
Budget (if applicable)
Other Requirements
```

The exact fields must be confirmed with the client.

## Output

HubSpot stores the request.

------------------------------------------------------------------------

# Stage 2 --- HubSpot Webhook

HubSpot triggers the Python backend.

Example conceptual payload:

``` json
{
  "customer_id": "12345",
  "customer_name": "John Doe",
  "customer_email": "john@example.com",
  "vehicle_make": "Toyota",
  "vehicle_model": "Corolla",
  "year": 2023,
  "requirements": "GLI, automatic"
}
```

Python endpoint:

``` python
@app.post("/webhooks/hubspot")
async def hubspot_webhook(payload: dict):
    # validate payload
    # create/process quote request
    return {"status": "received"}
```

## Production considerations

-   Validate webhook payload.
-   Authenticate/verify webhook requests where supported --- verify the
    HubSpot v3 signature before parsing the payload (see the Webhook
    signature verification decision in Section 37).
-   Return a quick HTTP response.
-   Avoid doing a very long process inside the webhook request.
-   Use background processing/job execution for longer work if
    necessary.
-   Log the HubSpot event/request ID.

------------------------------------------------------------------------

# Stage 3 --- Dealer Data Pull

Python calls the HubSpot API.

The original methodology specifies that active dealer records are stored
as a HubSpot custom object.

Expected dealer information:

``` text
Dealer ID
Dealer Name
Sales Email
Contact Name
Address
Status
Other matching properties
```

Python should retrieve only active/matched dealers.

Example conceptual result:

``` python
dealers = [
    {
        "id": "dealer_001",
        "name": "ABC Motors",
        "email": "sales@abc.com",
        "status": "active"
    },
    {
        "id": "dealer_002",
        "name": "XYZ Cars",
        "email": "quotes@xyz.com",
        "status": "active"
    }
]
```

## Important

Do not hard-code dealers into Python.

HubSpot should remain the editable source of truth so the client can
add/remove/update dealers without changing application code.

------------------------------------------------------------------------

# Stage 4 --- AI Email Template Generation

Customer request + relevant dealer information are sent to OpenAI.

The AI generates **one outreach email template**.

Example:

``` text
Subject:
Quote Request — Toyota Corolla GLI 2023

Hello,

We are looking for a Toyota Corolla GLI 2023 meeting the
customer's specified requirements.

Please provide your best available quote, including:

- Vehicle price
- Currency
- Availability
- Delivery time
- Any additional mandatory fees

Please reply to this email with your quotation.

Thank you.
```

## Important design decision

Generate **one template**, then personalize/send it through Mailgun as
needed.

Do not call the LLM separately for every dealer unless personalization
genuinely requires it.

This saves:

-   API cost
-   Latency
-   Complexity

------------------------------------------------------------------------

# Stage 5 --- Dealer Broadcast

Python sends the generated email through Mailgun.

``` text
Python
   |
   v
Mailgun
   |
   +----> Dealer A
   |
   +----> Dealer B
   |
   +----> Dealer C
   |
   +----> Dealer D
```

AI is **not** involved in sending.

Mailgun handles delivery.

## Deliverability

Use a dedicated/isolated sending domain for dealer outreach where
appropriate.

This helps protect the client's primary domain reputation from outreach
volume.

------------------------------------------------------------------------

# Stage 6 --- Dealer Replies

Dealers reply by email.

Examples:

### Simple text reply

``` text
Hi,

Toyota Corolla GLI 2023:
USD 21,500

Delivery: 3 weeks.

Regards,
ABC Motors
```

### Messy HTML reply

``` html
<div>
  <p>Hello,</p>
  <p>Our best price is <b>USD 21,500</b>.</p>
  <p>Delivery: 3 weeks.</p>
</div>
```

### Reply with PDF

``` text
Please find our quotation attached.

quotation.pdf
```

The system should be designed for all supported formats agreed with the
client.

------------------------------------------------------------------------

# Stage 7 --- Mailgun Inbound Webhook

Mailgun receives the dealer reply and forwards the message to Python.

Conceptual flow:

``` text
Dealer
  |
  v
Mailgun
  |
  | POST inbound webhook
  v
FastAPI
  |
  v
Email Processing Service
```

Python receives information such as:

``` text
From
To
Subject
Body
HTML body
Plain-text body
Attachments
Message ID
Headers
```

Verify the Mailgun signature (`timestamp` / `token` / `signature`)
before parsing any of this --- see the Webhook signature verification
decision in Section 37.

------------------------------------------------------------------------

# Stage 8 --- 24-Hour Collection Window

The original methodology specifies a fixed **24-hour bidding window**.

The system should not immediately select a winner when the first reply
arrives.

Instead:

``` text
Request Created
      |
      +---- Dealer Reply 1
      |
      +---- Dealer Reply 2
      |
      +---- Dealer Reply 3
      |
      +---- Dealer Reply 4
      |
      v
24-HOUR CUTOFF
      |
      v
Evaluate collected quotes
```

## Recommended implementation

Store a request record containing:

``` text
request_id
created_at
collection_deadline
status
```

Example:

``` python
collection_deadline = created_at + timedelta(hours=24)
```

A scheduler/background job can process requests whose deadline has
passed.

## Important

Do not rely on the webhook itself to "sleep for 24 hours."

A webhook request should finish quickly.

Use:

-   Background job
-   Scheduler
-   Task queue
-   Cron-triggered worker
-   Database status + periodic worker

depending on the deployment architecture.

------------------------------------------------------------------------

# Stage 9 --- Email Parsing and Cleaning

This is one of the most important technical areas.

A dealer email can contain:

-   HTML
-   Signatures
-   Confidentiality notices
-   Previous messages
-   Forwarded content
-   Tracking text
-   Images
-   Attachments

The LLM should receive the useful content rather than the entire noisy
MIME email whenever possible.

------------------------------------------------------------------------

## 9.1 Python `email` module

Use the built-in Python email parser first.

Purpose:

-   Parse MIME structure
-   Read sender
-   Read subject
-   Extract plain text
-   Extract HTML
-   Identify attachments

Conceptually:

``` python
from email import policy
from email.parser import BytesParser

message = BytesParser(policy=policy.default).parsebytes(raw_email)
```

------------------------------------------------------------------------

## 9.2 BeautifulSoup4

If the dealer reply is HTML:

``` python
from bs4 import BeautifulSoup

soup = BeautifulSoup(html_body, "html.parser")
clean_text = soup.get_text("\n", strip=True)
```

This converts:

``` html
<p>Our price is <b>USD 21,500</b></p>
```

into something like:

``` text
Our price is USD 21,500
```

------------------------------------------------------------------------

## 9.3 Regex (`re`)

Use regex for predictable cleanup tasks such as:

-   Repeated blank lines
-   Separators
-   Known disclaimer patterns
-   Known reply markers
-   Formatting noise

Example:

``` python
import re

text = re.sub(r"\n\s*\n+", "\n\n", text)
text = text.strip()
```

Be careful with aggressive regex rules. Do not accidentally remove the
actual quotation.

------------------------------------------------------------------------

## 9.4 Signature and Previous Reply Removal

This requires careful testing because signatures differ between dealers.

Potential markers:

``` text
Best regards
Regards
Thanks
Sincerely
On ... wrote:
-----Original Message-----
From:
Sent:
To:
Subject:
```

A production cleaner should use conservative rules and preserve the main
message.

Do not assume one regex works for every email.

------------------------------------------------------------------------

# Stage 10 --- PDF Quotation Processing

If PDF quotations are in scope:

``` text
Mailgun
   |
   v
Python email parser
   |
   v
Attachment detected
   |
   v
PyMuPDF
   |
   v
Extract PDF text
   |
   v
OpenAI
```

Example:

``` python
import fitz

doc = fitz.open(pdf_path)

text = "\n".join(page.get_text() for page in doc)
```

## Important

PyMuPDF is **optional** if the client says dealers will only send
plain-text/HTML replies.

Confirm PDF support before treating it as mandatory scope.

------------------------------------------------------------------------

# Stage 11 --- OpenAI Structured Quote Extraction

After cleaning, the useful dealer response is sent to OpenAI.

Example cleaned input:

``` text
We can offer Toyota Corolla GLI 2023.

Best price: USD 21,500.

Delivery: 3 weeks.

Regards,
ABC Motors
```

The goal is to turn unstructured natural language into structured data.

------------------------------------------------------------------------

# Stage 12 --- Pydantic Schema

Define the expected structure.

Example:

``` python
from pydantic import BaseModel, EmailStr, Field
from typing import Optional


class DealerQuote(BaseModel):
    dealer_name: str
    dealer_email: EmailStr
    vehicle: str
    price: float = Field(gt=0)
    currency: str
    delivery_time: Optional[str] = None
```

Possible additional fields:

``` python
class DealerQuote(BaseModel):
    dealer_name: str
    dealer_email: EmailStr
    vehicle: str
    price: float = Field(gt=0)
    currency: str
    delivery_time: str | None = None
    availability: str | None = None
    additional_fees: float | None = None
```

## Recommended Implementation Decision --- `needs_review` flag

Section 51 ("Example Failure Flow") already describes what should happen
when the model cannot confidently find a price: today the guide treats
that as an outright validation failure. In 2026-style extraction
pipelines, the more reliable pattern is to let the model say so
explicitly rather than forcing Pydantic to guess from a missing/invalid
value:

``` python
class DealerQuote(BaseModel):
    dealer_name: str
    dealer_email: EmailStr
    vehicle: str
    price: float | None = Field(default=None, gt=0)
    currency: str | None = None
    delivery_time: str | None = None
    availability: str | None = None
    additional_fees: float | None = None
    needs_review: bool = False
    review_reason: str | None = None
```

The extraction prompt should instruct the model to set `needs_review =
true` (with a short `review_reason`) whenever the price, currency, or
vehicle match is ambiguous, missing, or contradictory --- instead of
inventing a value or leaving the application to infer failure from a
null field. Python then routes `needs_review` quotes to the manual
review queue (Stage 51) instead of silently dropping them from the
comparison set.

The exact schema must match the client's business requirements.

------------------------------------------------------------------------

# Stage 13 --- OpenAI SDK + Pydantic Flow

The correct mental model is:

``` text
Cleaned Email
     |
     v
OpenAI SDK
     |
     | cleaned email + expected structured schema
     v
OpenAI Model
     |
     v
Structured Output
     |
     v
Pydantic model / validation
     |
     v
DealerQuote Python object
```

### Important clarification

The OpenAI SDK is the client used to make the model request.

Pydantic defines/represents the application's data model and validates
the resulting data.

Do not think:

> "OpenAI SDK itself performs Pydantic validation."

Instead:

> OpenAI is instructed to produce structured data matching the required
> schema, and Pydantic provides application-level validation/type
> safety.

## Recommended Implementation Decision --- Use the Responses API, not Chat Completions

OpenAI's Assistants API (beta) is being fully retired on **August 26,
2026**, and OpenAI now recommends the **Responses API** as the default
entry point for all new projects --- including Structured Outputs. Chat
Completions still works and is not being removed, but it is the legacy
path; Responses gets OpenAI's newer features first (better caching,
native agentic/tool-use support) and uses `text.format` instead of
`response_format` for schema-constrained output.

Example --- quote extraction with the Responses API:

``` python
from openai import OpenAI

client = OpenAI()

response = client.responses.create(
    model="gpt-4.1",  # confirm current recommended model at build time
    input=[
        {
            "role": "system",
            "content": (
                "Extract only information explicitly supported by the "
                "dealer's message. Do not invent missing values."
            ),
        },
        {"role": "user", "content": cleaned_dealer_reply_text},
    ],
    text={
        "format": {
            "type": "json_schema",
            "name": "dealer_quote",
            "schema": DealerQuote.model_json_schema(),
            "strict": True,
        }
    },
)

quote = DealerQuote.model_validate_json(response.output_text)
```

The same applies to Stage 4's outreach-email generation call --- use
`client.responses.create(...)` rather than
`client.chat.completions.create(...)`.

------------------------------------------------------------------------

# Stage 14 --- Example Structured Result

Input:

``` text
Hi,

Our best offer for the Toyota Corolla GLI 2023 is USD 21,500.
Delivery is approximately 3 weeks.

Regards,
ABC Motors
```

Expected structured data:

``` json
{
  "dealer_name": "ABC Motors",
  "dealer_email": "sales@abc.com",
  "vehicle": "Toyota Corolla GLI 2023",
  "price": 21500,
  "currency": "USD",
  "delivery_time": "3 weeks"
}
```

Python receives/creates:

``` python
DealerQuote(
    dealer_name="ABC Motors",
    dealer_email="sales@abc.com",
    vehicle="Toyota Corolla GLI 2023",
    price=21500,
    currency="USD",
    delivery_time="3 weeks"
)
```

------------------------------------------------------------------------

# Stage 15 --- What Happens After Pydantic Validation?

This is where the AI extraction phase ends.

Once the quote passes validation:

``` text
Pydantic PASS
      |
      v
Python Business Logic
```

Python then performs deterministic checks.

------------------------------------------------------------------------

# Stage 16 --- Quote Validation

## 16.1 Required fields

Check that required information exists:

``` text
dealer_email
price
currency
vehicle
```

------------------------------------------------------------------------

## 16.2 Price \> 0

Pydantic can enforce:

``` python
price: float = Field(gt=0)
```

You can also apply additional business rules in Python.

------------------------------------------------------------------------

## 16.3 Email validation

Use:

``` python
from pydantic import EmailStr
```

Example:

``` python
dealer_email: EmailStr
```

------------------------------------------------------------------------

## 16.4 Duplicate quote detection

No special library is required.

Python can use:

``` python
seen = set()
```

Possible duplicate key:

``` text
request_id + dealer_id
```

or another business-appropriate identifier.

Be careful: a dealer may legitimately send more than one message.
Duplicate handling should use Message-ID and request/dealer identity
where possible rather than simply treating every second email as a
duplicate.

------------------------------------------------------------------------

## 16.5 Allowed dealer check

Python should verify that the sender/dealer belongs to the dealer set
retrieved from HubSpot.

Preferred matching strategy:

``` text
Dealer email
     |
     v
HubSpot dealer record
```

Email is generally more reliable than trying to match names.

------------------------------------------------------------------------

## 16.6 Currency validation

Check:

``` text
Is the currency supported?
```

Example:

``` python
SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP"}
```

The actual allowed currencies must come from the client requirements.

------------------------------------------------------------------------

# Stage 17 --- Currency Conversion

Currency conversion is only required if dealers can quote in different
currencies.

Example:

``` text
Dealer A → USD 21,500
Dealer B → EUR 19,000
Dealer C → GBP 17,000
```

These cannot be compared directly.

Normalize them into a common currency:

``` text
USD
```

Conceptual flow:

``` text
Dealer Quote
    |
    v
Currency Check
    |
    v
Exchange Rate API
    |
    v
Normalized Price
    |
    v
Comparison
```

## Important

Do not hard-code exchange rates unless the client explicitly wants fixed
rates.

For live/updated conversion, use an appropriate exchange-rate API.

------------------------------------------------------------------------

# Stage 18 --- Lowest Quote Selection

After validation and normalization, Python can select the lowest valid
quote.

Example:

``` python
winner = min(valid_quotes, key=lambda quote: quote.price)
```

Example data:

``` text
ABC Motors      USD 21,500
XYZ Cars        USD 21,200
Car World       USD 22,000
```

Winner:

``` text
XYZ Cars
USD 21,200
```

## Why Python instead of AI?

If the rule is simply:

> "Choose the lowest valid numeric price."

Python is preferable because it is:

-   Deterministic
-   Fast
-   Cheap
-   Easy to test
-   Easy to debug
-   Not subject to LLM hallucination

------------------------------------------------------------------------

# Stage 19 --- When AI Might Still Be Needed for Winner Selection

The original methodology states that AI Quote Selection reads all dealer
replies and identifies the lowest quote.

If the business requirement later becomes more complex, AI can still be
used for interpretation.

For example:

``` text
Choose the best dealer considering:

Price
+
Delivery time
+
Availability
+
Vehicle condition
+
Required features
```

In that case, AI can help interpret qualitative information, but the
final business rules should still be explicit and testable.

A robust approach is:

``` text
Raw Dealer Replies
       |
       v
AI Extraction
       |
       v
Structured Quotes
       |
       v
Python Rules
       |
       v
Winner
```

------------------------------------------------------------------------

# Stage 20 --- HubSpot Dealer Lookup / Verification

After Python identifies the winner, it should confirm the correct dealer
record in HubSpot.

Example winner:

``` json
{
  "dealer_name": "XYZ Cars",
  "dealer_email": "quotes@xyz.com",
  "price": 21200
}
```

Python queries HubSpot using the dealer email or another stable
identifier.

Conceptual flow:

``` text
Winning dealer email
        |
        v
HubSpot API
        |
        v
Search dealer custom object
        |
        v
Matching record
```

Example response:

``` json
{
  "id": "5821",
  "name": "XYZ Cars",
  "email": "quotes@xyz.com",
  "status": "active"
}
```

This is what the methodology calls **Dealer Lookup**.

### Important clarification

"HubSpot verification" does not mean HubSpot independently decides who
won.

Python has already selected the winner.

HubSpot is used to confirm/retrieve the authoritative CRM dealer record
and correct recipient information.

------------------------------------------------------------------------

# Stage 21 --- Final Winner Notification

The final notification should be a fixed template.

Example:

``` text
Subject:
Customer Quote Request — Winning Dealer

Hello XYZ Cars,

Thank you for your quotation.

The customer has selected your quote for the requested vehicle.

Customer details:
Name: John Doe
Email: john@example.com

Vehicle:
Toyota Corolla GLI 2023

Please proceed with the next step.

Regards,
Automotive Broker
```

The original methodology specifically recommends a fixed, non-AI final
notification because the content is consistent.

------------------------------------------------------------------------

# Stage 22 --- Human-in-the-Loop

The original methodology does **not** specify a human approval step.

Therefore, the base version should be treated as automated unless the
client requests otherwise.

Possible future option:

``` text
AI + Python
     |
     v
Winner Candidate
     |
     v
Human Approval
     |
     v
Mailgun
```

A configurable design could use:

``` python
AUTO_APPROVE = True
```

or

``` python
AUTO_APPROVE = False
```

If human approval is added, it should be treated as additional scope
unless already agreed.

------------------------------------------------------------------------

# 23. Complete End-to-End Sequence

``` text
1. Customer submits HubSpot form
              |
              v
2. HubSpot stores request
              |
              v
3. HubSpot webhook
              |
              v
4. FastAPI receives request
              |
              v
5. Python validates request
              |
              v
6. Python calls HubSpot API
              |
              v
7. Get active dealer records
              |
              v
8. OpenAI generates outreach email
              |
              v
9. Python sends email via Mailgun
              |
              v
10. Dealers receive email
              |
              v
11. Dealers reply
              |
              v
12. Mailgun receives replies
              |
              v
13. Mailgun inbound webhook
              |
              v
14. FastAPI receives email
              |
              v
15. Python email parser extracts content
              |
              v
16. BeautifulSoup cleans HTML
              |
              v
17. Regex performs conservative cleanup
              |
              v
18. PyMuPDF extracts PDF text if required
              |
              v
19. OpenAI extracts structured quote
              |
              v
20. Pydantic validates quote
              |
              v
21. Python stores valid quote
              |
              v
22. Wait until 24-hour cutoff
              |
              v
23. Normalize currencies if required
              |
              v
24. Validate business rules
              |
              v
25. Python selects lowest valid quote
              |
              v
26. Python searches HubSpot
              |
              v
27. Confirm winning dealer record
              |
              v
28. Python sends fixed notification via Mailgun
              |
              v
29. Update HubSpot with final result if required
```

------------------------------------------------------------------------

# 24. Recommended Backend Architecture

Suggested folders:

``` text
automotive-broker/
│
├── app/
│   ├── main.py
│   │
│   ├── api/
│   │   └── webhooks.py
│   │
│   ├── services/
│   │   ├── hubspot_service.py
│   │   ├── mailgun_service.py
│   │   ├── openai_service.py
│   │   ├── email_service.py
│   │   ├── quote_service.py
│   │   └── currency_service.py
│   │
│   ├── schemas/
│   │   ├── customer_request.py
│   │   └── dealer_quote.py
│   │
│   ├── parsers/
│   │   ├── email_parser.py
│   │   ├── html_cleaner.py
│   │   └── pdf_parser.py
│   │
│   ├── business/
│   │   ├── validation.py
│   │   ├── duplicate.py
│   │   └── winner.py
│   │
│   ├── jobs/
│   │   └── quote_window.py
│   │
│   └── utils/
│       ├── logging.py
│       └── config.py
│
├── tests/
│   ├── test_email_parser.py
│   ├── test_quote_extraction.py
│   ├── test_validation.py
│   └── test_winner.py
│
├── .env
├── .env.example
├── requirements.txt
├── README.md
└── Dockerfile
```

This structure can be simplified for an MVP.

------------------------------------------------------------------------

# 25. Environment Variables

Never hard-code secrets.

Example `.env`:

``` text
OPENAI_API_KEY=...
HUBSPOT_ACCESS_TOKEN=...
MAILGUN_API_KEY=...
MAILGUN_DOMAIN=...
MAILGUN_FROM_EMAIL=...
MAILGUN_WEBHOOK_SECRET=...
```

Use environment variables in production.

Do not commit `.env` to Git.

Add:

``` text
.env
```

to `.gitignore`.

------------------------------------------------------------------------

# 26. Core Pydantic Models

## Customer Request

``` python
from pydantic import BaseModel, EmailStr


class CustomerRequest(BaseModel):
    customer_name: str
    customer_email: EmailStr
    vehicle_make: str
    vehicle_model: str
    year: int
    requirements: str | None = None
```

## Dealer Quote

``` python
from pydantic import BaseModel, EmailStr, Field


class DealerQuote(BaseModel):
    dealer_name: str
    dealer_email: EmailStr
    vehicle: str
    price: float | None = Field(default=None, gt=0)
    currency: str | None = None
    delivery_time: str | None = None
    needs_review: bool = False
    review_reason: str | None = None
```

`needs_review` / `review_reason` implement the Recommended
Implementation Decision under Stage 12 --- see that section for the
rationale and the full field set.

Do not blindly copy these fields into the final product. Confirm the
exact business data requirements first.

------------------------------------------------------------------------

# 27. OpenAI Service Responsibilities

Create one service dedicated to AI.

Example conceptual methods (built on the **Responses API** --- see the
Recommended Implementation Decision under Stage 13):

``` python
class OpenAIService:

    def __init__(self, client: OpenAI):
        self.client = client

    async def generate_dealer_email(self, customer_request, dealer) -> str:
        response = await self.client.responses.create(
            model="gpt-4.1",
            input=[
                {"role": "system", "content": OUTREACH_SYSTEM_PROMPT},
                {"role": "user", "content": build_outreach_input(customer_request, dealer)},
            ],
        )
        return response.output_text

    async def extract_quote(self, cleaned_email: str) -> DealerQuote:
        response = await self.client.responses.create(
            model="gpt-4.1",
            input=[
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": cleaned_email},
            ],
            text={
                "format": {
                    "type": "json_schema",
                    "name": "dealer_quote",
                    "schema": DealerQuote.model_json_schema(),
                    "strict": True,
                }
            },
        )
        return DealerQuote.model_validate_json(response.output_text)
```

Keep AI calls isolated from business logic.

This makes it easier to:

-   Change models
-   Test prompts
-   Mock AI during testing
-   Track AI costs
-   Handle retries

------------------------------------------------------------------------

# 28. Email Parser Responsibilities

Create an `EmailParser`.

It should:

1.  Parse MIME.
2.  Identify sender.
3.  Extract plain text.
4.  Extract HTML.
5.  Extract attachments.
6.  Select useful body content.
7.  Pass HTML through BeautifulSoup.
8.  Apply conservative cleanup.
9.  Return normalized text.

Conceptual output:

``` python
{
    "sender_email": "sales@abc.com",
    "subject": "Re: Toyota Corolla Quote",
    "clean_text": "Our best price is USD 21,500...",
    "attachments": [...]
}
```

------------------------------------------------------------------------

# 29. Important Identity Rule

Use the sender email as an important identity signal.

Example:

``` text
quotes@xyz.com
```

Then search HubSpot for the corresponding dealer.

However, do not rely on sender email alone without considering spoofing,
webhook authenticity, and the actual business/security requirements.

A robust system should preserve:

-   Mailgun message ID
-   Sender
-   Recipient
-   Original headers where appropriate
-   Request ID
-   Dealer ID when known

------------------------------------------------------------------------

# 30. Request Correlation

This is extremely important.

The system needs to know:

> Which dealer reply belongs to which customer request?

Possible correlation strategies:

-   Unique reply-to address
-   Request-specific token
-   Unique email header
-   Subject token
-   Mailgun metadata
-   Stored message ID/thread mapping

Recommended conceptual approach:

``` text
Request ID = REQ-2026-000123
```

The outbound email contains a correlation mechanism.

When the dealer replies:

``` text
Reply
  |
  v
Correlation
  |
  v
REQ-2026-000123
```

Then the quote is stored against that request.

Do not rely only on the subject line if a more reliable mechanism can be
implemented.

------------------------------------------------------------------------

# 31. Data Storage

The original methodology does not specify a separate database.

For production, you should decide whether persistent storage is
required.

A database can store:

``` text
QuoteRequest
Dealer
OutboundEmail
DealerReply
DealerQuote
ProcessingStatus
Winner
Error
```

Example conceptual relationships:

``` text
QuoteRequest
    |
    +---- DealerReply
    |        |
    |        +---- DealerQuote
    |
    +---- Winner
```

A database is especially useful for:

-   24-hour windows
-   retries
-   duplicate detection
-   auditing
-   debugging
-   historical quotes
-   status tracking

If the client expects a very small MVP, this can be kept simple, but the
persistence requirement should be clarified.

------------------------------------------------------------------------

# 32. Quote Statuses

Useful status values:

``` text
RECEIVED
PARSING
EXTRACTED
VALIDATED
INVALID
DUPLICATE
WAITING
EVALUATED
WINNER
NOT_WINNER
ERROR
```

Request statuses could be:

``` text
NEW
OUTREACH_SENT
COLLECTING
WINDOW_CLOSED
EVALUATING
WINNER_SELECTED
NOTIFIED
FAILED
```

------------------------------------------------------------------------

# 33. Error Handling

Every external system can fail.

### HubSpot failure

``` text
API unavailable
Token invalid
Rate limit
Object/property mismatch
```

### Mailgun failure

``` text
Delivery failure
Webhook failure
Invalid domain
Authentication issue
```

### OpenAI failure

``` text
API error
Timeout
Rate limit
Invalid structured output
```

### Email parsing failure

``` text
Malformed MIME
Unsupported attachment
Unreadable PDF
No useful text
```

The application should:

-   Log the error.
-   Preserve the original event/message ID.
-   Avoid silently losing the quote.
-   Retry where appropriate.
-   Mark the request/quote as failed when necessary.
-   Provide a manual recovery path for critical failures.

------------------------------------------------------------------------

# 34. Retry Strategy

Do not blindly retry everything.

Good candidates for retry:

-   Temporary network error
-   5xx API error
-   Rate limit after appropriate delay

Bad candidates for automatic repeated retry:

-   Invalid API key
-   Invalid HubSpot object
-   Invalid schema/business data
-   Permanently rejected email

Use bounded retries with backoff.

------------------------------------------------------------------------

# 35. Testing Strategy

Testing is essential because dealer replies will not all look the same.

## Test Case 1 --- Plain text

``` text
Price: USD 21,500
```

Expected:

``` text
price = 21500
currency = USD
```

## Test Case 2 --- HTML email

``` html
<p>Best price: <b>USD 21,500</b></p>
```

Expected same structured quote.

## Test Case 3 --- Signature

Ensure signature does not become part of the quote.

## Test Case 4 --- Long disclaimer

Ensure disclaimer does not confuse extraction.

## Test Case 5 --- Quoted previous email

Ensure the previous email does not become the current dealer quote.

## Test Case 6 --- PDF attachment

Extract PDF text and identify quote.

## Test Case 7 --- Invalid price

``` text
Price: 0
```

Expected:

``` text
Validation failure
```

## Test Case 8 --- Missing price

``` text
We can supply the vehicle.
```

Expected:

``` text
Needs review / invalid quote
```

## Test Case 9 --- Different currency

``` text
EUR 19,000
```

Expected:

``` text
Currency normalization if enabled
```

## Test Case 10 --- Duplicate reply

Ensure the same message is not counted twice.

## Test Case 11 --- Unknown dealer

Sender does not match an allowed HubSpot dealer.

Expected:

``` text
Reject or manual review
```

## Test Case 12 --- No replies

After 24 hours:

``` text
No valid quotes
```

The system should have a defined business response.

## Test Case 13 --- Tie

Two dealers have the same lowest price.

The client must define the tie-breaking rule.

------------------------------------------------------------------------

# 36. Edge Cases That Must Be Clarified

Ask the client about:

1.  What happens if no dealer replies?
2.  What happens if only one dealer replies?
3.  What happens if two dealers have the same lowest price?
4.  What happens if a dealer sends multiple quotes?
5.  What happens if a dealer changes their quote?
6.  What happens if the quote has additional fees?
7.  What happens if currency is missing?
8.  What happens if price is ambiguous?
9.  What happens if the dealer says "price negotiable"?
10. What happens if the dealer does not quote the requested vehicle?
11. What happens if the dealer replies after 24 hours?
12. Should late replies be ignored or stored?
13. Should PDF quotations be supported?
14. Should images/scanned PDFs be supported?
15. Are multiple currencies supported?
16. What currency should be the comparison currency?
17. What are the exact allowed dealers?
18. What counts as a valid quote?
19. Are taxes included?
20. Are shipping/delivery costs included?
21. Does lowest price mean vehicle price only or total landed price?
22. Should delivery time affect winner selection?
23. Should vehicle condition affect winner selection?
24. Is human approval required?
25. What should happen if AI cannot confidently extract a quote?

------------------------------------------------------------------------

# 37. Security

Never expose:

-   HubSpot access token
-   Mailgun API key
-   OpenAI API key
-   Webhook secrets

Use:

``` text
Environment variables
Secret manager
Secure deployment configuration
```

Validate inbound webhooks.

## Recommended Implementation Decision --- Webhook signature verification (Mailgun + HubSpot)

Both the Mailgun inbound-reply webhook (Stage 7) and the HubSpot
form-submission webhook (Stage 2) accept POST requests from the public
internet. Signature verification must run **before** the payload is
parsed or any side effect happens --- returning `200 OK` before the
signature is checked effectively acknowledges the request to an
attacker even if you discard it afterward.

### Mailgun

Mailgun signs each webhook with `timestamp`, `token`, and `signature`.
Verify by HMAC-SHA256 over `timestamp + token` using the Mailgun
signing key, compared with a constant-time check:

``` python
import hashlib
import hmac
import time

def verify_mailgun_signature(timestamp: str, token: str, signature: str, signing_key: str) -> bool:
    # Reject stale requests to reduce replay-attack surface.
    if abs(time.time() - int(timestamp)) > 300:
        return False

    computed = hmac.new(
        key=signing_key.encode("utf-8"),
        msg=f"{timestamp}{token}".encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(computed, signature)
```

### HubSpot (v3 signatures)

HubSpot's current (v3) signature covers the HTTP method, full request
URI, raw request body, and a timestamp, combined and HMAC-SHA256 signed
with the app's client secret:

``` python
import hashlib
import hmac
import time

def verify_hubspot_signature(method: str, uri: str, raw_body: bytes, timestamp: str, signature: str, client_secret: str) -> bool:
    if abs(time.time() * 1000 - int(timestamp)) > 5 * 60 * 1000:
        return False

    base_string = method.upper().encode() + uri.encode() + raw_body + timestamp.encode()

    computed = hmac.new(
        key=client_secret.encode("utf-8"),
        msg=base_string,
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(computed, signature)
```

### Rules that apply to both

-   Verify against the **raw request bytes**, captured before any
    JSON parsing/middleware transforms the body --- re-serializing
    JSON before verifying breaks the signature.
-   Reject the request (do not process, do not return success) if
    verification fails; log the failure without logging the secret.
-   Add **replay protection**: store a dedupe key (event/message ID,
    or a hash of the signature) with a short TTL and reject repeats,
    even for validly-signed requests.
-   During secret rotation, accept both the old and new secret for a
    short overlap window so in-flight webhooks are not dropped.

Do not trust:

``` text
Dealer name
Dealer email
Price
Currency
```

just because the LLM returned them.

Always apply application-level validation and business rules.

------------------------------------------------------------------------

# 38. Observability

Log useful information.

Example:

``` text
request_id
dealer_id
message_id
processing_stage
timestamp
status
error_type
```

Avoid logging sensitive customer information unnecessarily.

A useful log:

``` text
REQ-123
Stage: QUOTE_EXTRACTION
Dealer: dealer_42
Status: SUCCESS
```

rather than dumping an entire customer's email into logs.

------------------------------------------------------------------------

# 39. Cost Control

Use AI only where necessary.

Recommended:

``` text
1 AI call → outreach email
1 AI call per dealer reply → extraction
0 AI calls → email sending
0 AI calls → 24-hour timer
0 AI calls → HubSpot lookup
0 AI calls → numeric comparison
0 AI calls → final fixed notification
```

For large volumes, consider batching/efficient processing where it is
safe and supported.

------------------------------------------------------------------------

# 40. Prompt Design

## Outreach Prompt

The prompt should clearly define:

-   Customer request
-   Vehicle requirements
-   Dealer context
-   Desired tone
-   Required information from dealer
-   No invented facts

Example instruction:

``` text
Create a concise professional dealer quotation request.

Use only the customer and dealer information supplied.

Do not invent vehicle specifications, prices, availability,
delivery dates, or customer information.

Ask the dealer to provide the price, currency,
availability, delivery time, and applicable fees.
```

------------------------------------------------------------------------

# 41. Quote Extraction Prompt

The model should be told:

``` text
Extract only information explicitly supported by the dealer's
message.

Do not invent missing values.

If a required value is missing or ambiguous, represent it as
missing according to the schema and allow the application to
handle it.

Extract the quoted price, currency, vehicle, dealer identity,
and delivery information.

If the price, currency, or vehicle match is missing, ambiguous,
or contradictory, set needs_review to true and give a short
review_reason instead of guessing a value.
```

The application should never treat an AI-generated value as
automatically true.

------------------------------------------------------------------------

# 42. Important Distinction: Extraction vs Selection

This is one of the most important architectural concepts.

### Extraction

Question:

> "What did the dealer say?"

AI is useful.

Example:

``` text
"Best price is twenty-one thousand five hundred USD."

↓

{
  "price": 21500,
  "currency": "USD"
}
```

### Selection

Question:

> "Which valid quote is cheapest?"

Python is better.

Example:

``` text
21500
21200
22000

↓

21200
```

This separation is recommended for reliability.

------------------------------------------------------------------------

# 43. HubSpot Integration Checklist

Before coding:

-   [ ] HubSpot account available
-   [ ] API/private app credentials available
-   [ ] Required scopes confirmed
-   [ ] Customer properties defined
-   [ ] Dealer custom object exists
-   [ ] Dealer properties defined
-   [ ] Active/inactive dealer logic defined
-   [ ] Form exists or needs to be created
-   [ ] Webhook configuration confirmed
-   [ ] Winning dealer result properties defined

------------------------------------------------------------------------

# 44. Mailgun Integration Checklist

Before coding:

-   [ ] Mailgun account available
-   [ ] Sending domain available
-   [ ] Domain verified
-   [ ] DNS configured
-   [ ] Sending address decided
-   [ ] Inbound routing configured
-   [ ] Inbound webhook URL configured
-   [ ] Reply routing tested
-   [ ] Webhook security/verification reviewed
-   [ ] Delivery logs accessible

------------------------------------------------------------------------

# 45. OpenAI Integration Checklist

-   [ ] OpenAI API account/key
-   [ ] Model selected
-   [ ] Using the Responses API (`client.responses.create` +
        `text.format`), not the legacy Chat Completions pattern
-   [ ] Structured Outputs supported by chosen model
-   [ ] Outreach prompt written
-   [ ] Quote extraction schema written
-   [ ] Error/retry strategy
-   [ ] Token/cost limits
-   [ ] Logging/monitoring
-   [ ] Test dealer replies

------------------------------------------------------------------------

# 46. Client Dependency Checklist

The client should provide/confirm:

-   HubSpot access
-   Mailgun access
-   OpenAI API key/access
-   Dealer data
-   Required form fields
-   Email wording/business tone
-   Quote selection rules
-   Currency requirements
-   PDF requirements
-   24-hour rule confirmation
-   Human approval requirement
-   Deployment expectations

------------------------------------------------------------------------

# 47. Recommended Development Order

Do not try to build everything simultaneously.

## Phase 1 --- Project Setup

1.  Create Git repository.
2.  Create Python virtual environment.
3.  Install dependencies.
4.  Create `.env`.
5.  Create FastAPI app.
6.  Create basic folder structure.
7.  Add logging.

------------------------------------------------------------------------

## Phase 2 --- HubSpot

1.  Obtain credentials.
2.  Understand CRM objects.
3.  Confirm dealer custom object.
4.  Confirm customer properties.
5.  Test HubSpot API.
6.  Fetch active dealers.
7.  Test webhook.
8.  Store request ID.

------------------------------------------------------------------------

## Phase 3 --- Mailgun Outbound

1.  Verify domain.
2.  Configure sending.
3.  Test one dealer email.
4.  Test multiple dealers.
5.  Add request correlation.
6.  Log Mailgun message IDs.

------------------------------------------------------------------------

## Phase 4 --- OpenAI Outreach

1.  Define prompt.
2.  Build OpenAI service.
3.  Pass customer request.
4.  Generate email.
5.  Test output.
6.  Send generated email through Mailgun.

------------------------------------------------------------------------

## Phase 5 --- Mailgun Inbound

1.  Configure inbound route.
2.  Create FastAPI endpoint.
3.  Receive raw email.
4.  Parse MIME.
5.  Extract sender.
6.  Extract plain/HTML body.
7.  Detect attachments.
8.  Test real dealer-style replies.

------------------------------------------------------------------------

## Phase 6 --- Email Cleaning

1.  Implement HTML extraction.
2.  Implement whitespace cleanup.
3.  Implement conservative signature handling.
4.  Implement quoted-reply detection.
5.  Add PDF extraction if required.
6.  Create test cases.

------------------------------------------------------------------------

## Phase 7 --- AI Quote Extraction

1.  Define Pydantic schema.
2.  Implement OpenAI Structured Output.
3.  Send cleaned text.
4.  Parse structured result.
5.  Validate with Pydantic.
6.  Handle validation failures.
7.  Test many dealer email formats.

------------------------------------------------------------------------

## Phase 8 --- Business Logic

1.  Store valid quotes.
2.  Detect duplicates.
3.  Validate dealer.
4.  Validate price.
5.  Validate currency.
6.  Normalize currency if required.
7.  Wait until 24-hour cutoff.
8.  Select lowest valid quote.
9.  Handle no-quote/tie/ambiguous cases.

------------------------------------------------------------------------

## Phase 9 --- HubSpot Winner Lookup

1.  Search dealer by stable identifier/email.
2.  Confirm record.
3.  Confirm active status if required.
4.  Retrieve final recipient information.
5.  Save winning dealer information.

------------------------------------------------------------------------

## Phase 10 --- Final Notification

1.  Create fixed email template.
2.  Insert customer/vehicle information.
3.  Insert winning dealer context as required.
4.  Send through Mailgun.
5.  Record message ID/status.
6.  Update HubSpot if required.

------------------------------------------------------------------------

## Phase 11 --- Testing

Test the entire workflow from:

``` text
Customer form
      ↓
HubSpot
      ↓
Python
      ↓
Dealer email
      ↓
Dealer reply
      ↓
Mailgun
      ↓
Python
      ↓
AI
      ↓
Pydantic
      ↓
Winner
      ↓
HubSpot
      ↓
Mailgun
```

------------------------------------------------------------------------

## Phase 12 --- Deployment

Deployment depends on the client's requirements.

Possible architecture:

``` text
Internet
   |
   v
Cloud Server
   |
   v
FastAPI
   |
   +---- HubSpot
   +---- Mailgun
   +---- OpenAI
```

Possible deployment platforms can be chosen based on:

-   Client preference
-   Budget
-   Webhook requirements
-   Background job needs
-   Database needs
-   Security requirements

Deployment is a separate scope item unless explicitly included.

------------------------------------------------------------------------

# 48. MVP vs Production

## MVP

Could include:

-   HubSpot form
-   HubSpot API
-   FastAPI
-   Mailgun
-   OpenAI
-   Pydantic
-   Basic email parser
-   Basic HTML cleaning
-   Basic quote comparison
-   24-hour logic
-   Basic logging

## Production Version

Add:

-   Persistent database
-   Queue/background workers
-   Robust retry system
-   Webhook authentication
-   Detailed monitoring
-   Advanced duplicate detection
-   Better correlation
-   PDF support
-   Currency API
-   Admin/manual-review workflow
-   Audit trail
-   Metrics
-   Automated tests
-   Deployment/CI/CD

------------------------------------------------------------------------

# 49. Suggested Database Entities

If a database is used:

## `quote_requests`

``` text
id
customer_name
customer_email
vehicle_make
vehicle_model
vehicle_year
requirements
created_at
deadline
status
winner_dealer_id
```

## `dealers`

``` text
id
hubspot_id
name
email
status
```

## `dealer_replies`

``` text
id
request_id
dealer_id
mailgun_message_id
sender_email
subject
received_at
raw_text
clean_text
status
```

## `dealer_quotes`

``` text
id
reply_id
dealer_id
vehicle
price
currency
normalized_price
delivery_time
validation_status
```

------------------------------------------------------------------------

# 50. Example Winner Algorithm

Conceptual:

``` python
valid_quotes = []

for quote in quotes:

    if quote.needs_review:
        continue  # routed to manual review queue, not auto-compared

    if quote.price is None or quote.price <= 0:
        continue

    if quote.currency not in supported_currencies:
        continue

    if not dealer_is_allowed(quote.dealer_email):
        continue

    valid_quotes.append(quote)


if not valid_quotes:
    handle_no_valid_quotes()
else:
    winner = min(
        valid_quotes,
        key=lambda quote: quote.normalized_price
    )
```

The actual implementation should include the client's complete business
rules.

------------------------------------------------------------------------

# 51. Example Failure Flow

Suppose a dealer replies:

``` text
"Best price is very competitive.
Contact me to discuss."
```

AI cannot find a numeric price.

Pydantic/business validation should not invent one.

Flow:

``` text
Dealer Reply
     |
     v
AI Extraction
     |
     v
Missing Price
     |
     v
Validation Failure
     |
     +----> Retry extraction if appropriate
     |
     +----> Manual Review / Invalid Quote
```

------------------------------------------------------------------------

# 52. Example Ambiguous Price

Dealer:

``` text
Vehicle: Toyota Corolla
Price: 21,500
```

Currency is missing.

Do not automatically assume USD unless the client explicitly defines
that rule.

Instead:

``` text
currency = missing
```

Then apply the agreed business rule.

------------------------------------------------------------------------

# 53. Example Additional Fees

Dealer A:

``` text
Vehicle: USD 21,000
Shipping: USD 1,000
```

Dealer B:

``` text
Vehicle: USD 21,500
Shipping included
```

Simply comparing vehicle price could produce the wrong business result.

Therefore clarify:

> Is "lowest quote" the lowest vehicle price or the lowest total
> payable/landed price?

This is a major business-rule decision.

------------------------------------------------------------------------

# 54. Example Tie

``` text
Dealer A → USD 21,500
Dealer B → USD 21,500
```

Possible tie-breakers:

1.  Faster delivery
2.  Better availability
3.  Dealer priority
4.  Earlier response
5.  Manual review

Do not invent the tie-breaker. Confirm with the client.

------------------------------------------------------------------------

# 55. Final Notification Logic

The final notification is not another AI generation step.

Use a fixed template:

``` text
Python
   |
   +--> customer data
   +--> vehicle data
   +--> winner data
   |
   v
Fixed Template
   |
   v
Mailgun
```

This keeps the final communication predictable and avoids unnecessary AI
cost.

------------------------------------------------------------------------

# 56. Key Technical Decisions

## Decision 1

**Custom Python backend instead of a no-code automation platform.**

Reason:

-   Full control
-   AI prompt control
-   24-hour window
-   Error handling
-   Custom business rules

The original methodology explicitly specifies a custom Python backend
and no automation platform between HubSpot and the backend.

## Decision 2

**HubSpot is the source of truth for dealer data.**

Do not hard-code dealers in the backend.

## Decision 3

**Mailgun is the email provider for the current implementation.**

The original methodology used SendGrid; the client subsequently
indicated that Mailgun would be used instead.

## Decision 4

**OpenAI + Pydantic for structured quote extraction.**

AI understands messy dealer language; Pydantic provides
application-level schema/type validation.

## Decision 5

**Python handles deterministic business logic.**

This includes validation, normalization, comparison, and winner
selection where the rule is numeric/deterministic.

## Decision 6

**24-hour bidding window.**

Do not select the winner before the agreed cutoff.

## Decision 7

**HubSpot lookup occurs after winner selection.**

The winner is selected first, then the CRM record is
retrieved/confirmed.

------------------------------------------------------------------------

# 57. Original Methodology vs Refined Implementation

## Original methodology

The provided methodology states:

-   HubSpot-hosted form
-   Python webhook
-   HubSpot dealer custom object
-   AI email template generation
-   SendGrid broadcast
-   SendGrid inbound replies
-   Fixed 24-hour window
-   AI quote selection
-   HubSpot dealer lookup
-   SendGrid final notification

## Refined implementation discussed in this project

The implementation discussion changed/refined several details:

-   **SendGrid → Mailgun**
-   Dealer replies are **cleaned in Python before AI processing**
-   `email` + BeautifulSoup4 + `re` are used for email processing
-   PyMuPDF can be used for PDF quotations if required
-   OpenAI SDK + structured output is used for quote extraction
-   Pydantic validates the structured quote
-   Python performs deterministic quote validation and comparison
-   HubSpot lookup uses the winning dealer's stable information,
    preferably email/CRM ID
-   Final notification remains a fixed Mailgun template
-   Human-in-the-loop is optional and not part of the original
    methodology unless the client requests it

------------------------------------------------------------------------

# 58. Important Client Questions Before Final Implementation

Send these to the client before coding:

1.  Will you provide the HubSpot account and required API/private-app
    access?
2.  Will you provide the Mailgun account, and is the sending domain
    already verified/configured?
3.  Will you provide the OpenAI API key/access?
4.  Approximately how many dealers can receive each request?
5.  Should PDF quotations be supported?
6.  Should multiple currencies be supported?
7.  Is the workflow fully automated, or is human approval required?
8.  Is deployment included in my responsibility?
9.  Does the HubSpot form already exist, or should it be
    created/configured?
10. What exact business rules define a "valid quote"?
11. Is the lowest quote based on vehicle price only or total cost
    including fees/shipping?
12. What should happen with ties, late replies, duplicate replies,
    missing prices, and no replies?
13. Should delivery time/availability/vehicle condition affect the
    winner?

------------------------------------------------------------------------

# 59. Definition of Done

The project should not be considered complete until the agreed
acceptance criteria are tested.

Suggested checklist:

### HubSpot

-   [ ] Customer form works
-   [ ] Webhook reaches Python
-   [ ] Dealer custom object works
-   [ ] Active dealers can be retrieved
-   [ ] Winner can be looked up

### Mailgun

-   [ ] Outbound email works
-   [ ] Multiple dealers receive email
-   [ ] Inbound reply reaches Python
-   [ ] Final notification works

### OpenAI

-   [ ] Outreach email generation works
-   [ ] Quote extraction works
-   [ ] Structured output works
-   [ ] Missing/ambiguous information is handled safely

### Email Processing

-   [ ] Plain text works
-   [ ] HTML works
-   [ ] Signatures are handled
-   [ ] Previous replies are handled
-   [ ] PDF works if included

### Business Logic

-   [ ] Price validation works
-   [ ] Currency validation works
-   [ ] Duplicate handling works
-   [ ] Dealer validation works
-   [ ] Currency normalization works if included
-   [ ] Lowest quote selection works
-   [ ] Tie handling works
-   [ ] No-valid-quote handling works

### Timing

-   [ ] 24-hour window starts correctly
-   [ ] Replies are collected during the window
-   [ ] Evaluation starts after cutoff
-   [ ] Late replies follow the agreed rule

### Reliability

-   [ ] API failures are handled
-   [ ] Retries are bounded
-   [ ] Errors are logged
-   [ ] Request/dealer/message correlation works
-   [ ] Secrets are protected
-   [ ] Mailgun and HubSpot webhook signatures are verified before
        processing (Section 37)
-   [ ] Replay protection (dedupe key + TTL) is in place for both
        webhooks
-   [ ] `needs_review` quotes are routed to a manual review path, not
        silently dropped

------------------------------------------------------------------------

# 60. Mental Model for the Entire Project

Remember the project as six major blocks:

``` text
1. CAPTURE
HubSpot
   ↓
Customer Request

2. FIND DEALERS
Python + HubSpot API
   ↓
Active Dealers

3. OUTREACH
OpenAI
   ↓
Email
   ↓
Mailgun

4. COLLECT
Mailgun
   ↓
Dealer Replies
   ↓
Python
   ↓
24 Hours

5. UNDERSTAND + DECIDE
Python Email Parser
   ↓
BeautifulSoup / Regex / PyMuPDF
   ↓
OpenAI Structured Output
   ↓
Pydantic
   ↓
Python Validation
   ↓
Python Winner Selection

6. VERIFY + NOTIFY
HubSpot
   ↓
Winning Dealer Record
   ↓
Mailgun
   ↓
Final Notification
```

------------------------------------------------------------------------

# 61. The Most Important Learning

Do not build this as:

``` text
AI does everything
```

Build it as:

``` text
HubSpot = CRM / Source of Truth

Mailgun = Email Transport

Python = Orchestrator + Business Logic

OpenAI = Language Understanding

Pydantic = Data Contract / Validation

BeautifulSoup = HTML Cleaning

email = MIME Parsing

re = Controlled Text Cleaning

PyMuPDF = PDF Text Extraction
```

That separation is the foundation of the implementation.

------------------------------------------------------------------------

# 62. Final Architecture

``` text
                           ┌─────────────────┐
                           │    CUSTOMER     │
                           └────────┬────────┘
                                    │
                                    v
                           ┌─────────────────┐
                           │    HUBSPOT      │
                           │  Hosted Form    │
                           └────────┬────────┘
                                    │
                                 Webhook
                                    │
                                    v
                     ┌──────────────────────────┐
                     │      PYTHON / FASTAPI    │
                     │       ORCHESTRATOR       │
                     └────────────┬─────────────┘
                                  │
                    ┌─────────────┴─────────────┐
                    │                           │
                    v                           v
             ┌─────────────┐              ┌──────────┐
             │   HUBSPOT   │              │ OPENAI   │
             │ Dealer Data │              │   LLM    │
             └─────────────┘              └────┬─────┘
                                                │
                                                v
                                          Outreach Email
                                                │
                                                v
                                           ┌─────────┐
                                           │ MAILGUN │
                                           └────┬────┘
                                                │
                                 ┌──────────────┼──────────────┐
                                 v              v              v
                              Dealer A       Dealer B       Dealer C
                                 │              │              │
                                 └──────────────┼──────────────┘
                                                │
                                           Replies
                                                │
                                                v
                                           ┌─────────┐
                                           │ MAILGUN │
                                           │ Inbound │
                                           └────┬────┘
                                                │
                                             Webhook
                                                │
                                                v
                                      ┌─────────────────┐
                                      │ Python Email    │
                                      │ Processing      │
                                      └────────┬────────┘
                                               │
                           ┌───────────────────┼──────────────────┐
                           v                   v                  v
                     email parser       BeautifulSoup          PyMuPDF
                           │                   │                  │
                           └───────────────────┼──────────────────┘
                                               │
                                          Clean Text
                                               │
                                               v
                                          ┌─────────┐
                                          │ OPENAI  │
                                          │Extract  │
                                          └────┬────┘
                                               │
                                        Structured Output
                                               │
                                               v
                                          ┌─────────┐
                                          │Pydantic │
                                          └────┬────┘
                                               │
                                           Valid Quote
                                               │
                                               v
                                      ┌─────────────────┐
                                      │ Python Business │
                                      │ Logic           │
                                      └────────┬────────┘
                                               │
                           ┌───────────────────┼──────────────────┐
                           v                   v                  v
                       Validate            Normalize           Compare
                       Dealer/Price        Currency            Quotes
                                               │
                                               v
                                         Winner Selected
                                               │
                                               v
                                          ┌──────────┐
                                          │ HUBSPOT  │
                                          │ Lookup   │
                                          └────┬─────┘
                                               │
                                          Confirm Record
                                               │
                                               v
                                          ┌─────────┐
                                          │ MAILGUN │
                                          └────┬────┘
                                               │
                                               v
                                     Winner Notification
```

------------------------------------------------------------------------

# 63. One-Line Summary

> **HubSpot captures and stores the business data, Python orchestrates
> the workflow, Mailgun handles email, OpenAI understands/generates
> language, Pydantic validates structured data, and Python applies the
> final deterministic business rules.**

------------------------------------------------------------------------

# 64. Implementation Rule of Thumb

Whenever you are unsure where a piece of logic belongs, ask:

### Does it require understanding human language?

Use **OpenAI**.

### Is it a deterministic business rule?

Use **Python**.

### Is it data validation/type enforcement?

Use **Pydantic**.

### Is it email transport?

Use **Mailgun**.

### Is it CRM data?

Use **HubSpot**.

### Is it HTML parsing?

Use **BeautifulSoup4**.

### Is it MIME email parsing?

Use Python's **email** module.

### Is it PDF text extraction?

Use **PyMuPDF**.

This mental model will keep the implementation clean and prevent
unnecessary complexity.

------------------------------------------------------------------------

## End of Reference Document
