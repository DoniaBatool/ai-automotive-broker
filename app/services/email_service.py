"""
Orchestrates the parsers to turn a raw dealer-reply email into clean
text ready for AI extraction (guide Stage 9, Section 28).

Conservative by design (guide Stage 9.4): prefer under-cleaning over
accidentally stripping the actual quotation. Signature/quoted-reply
patterns will need real-world tuning against actual dealer replies
(guide Test Cases 3-5) before this is production-ready.
"""
from __future__ import annotations

import re

from app.parsers.email_parser import ParsedEmail, parse_raw_email
from app.parsers.html_cleaner import html_to_text
from app.parsers.pdf_parser import extract_pdf_text

# Conservative reply/signature markers (guide Stage 9.4). Tune against
# real dealer replies --- do not assume one regex works for everyone.
_REPLY_MARKERS = re.compile(
    r"(?ims)^\s*(-{2,}\s*Original Message\s*-{2,}|On .+ wrote:)\s*$"
)
_SIGNATURE_MARKERS = re.compile(
    r"(?ims)^\s*(Best regards|Regards|Thanks|Sincerely)[,.]?\s*$"
)


class EmailProcessingResult:
    def __init__(self, *, sender_email: str, subject: str, clean_text: str,
                 message_id: str | None, attachments: list[tuple[str, bytes]]):
        self.sender_email = sender_email
        self.subject = subject
        self.clean_text = clean_text
        self.message_id = message_id
        self.attachments = attachments


def _strip_quoted_and_signature(text: str) -> str:
    """Cut the text at the first reply-marker or signature line, keeping
    everything before it. Conservative: only cuts on a clear match."""
    reply_match = _REPLY_MARKERS.search(text)
    if reply_match:
        text = text[: reply_match.start()]

    signature_match = _SIGNATURE_MARKERS.search(text)
    if signature_match:
        text = text[: signature_match.start()]

    return text


def _normalize_whitespace(text: str) -> str:
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def process_dealer_reply(raw_email: bytes) -> EmailProcessingResult:
    parsed: ParsedEmail = parse_raw_email(raw_email)

    if parsed.html_body:
        body_text = html_to_text(parsed.html_body)
    else:
        body_text = parsed.plain_text or ""

    # Fold in any PDF attachment text (guide Stage 10) --- optional scope.
    pdf_text_chunks = []
    for filename, payload in parsed.attachments:
        if filename.lower().endswith(".pdf"):
            try:
                pdf_text_chunks.append(extract_pdf_text(payload))
            except Exception:
                # A corrupt/unreadable PDF should not crash the pipeline
                # (guide Section 33, "Email parsing failure").
                continue

    combined_text = "\n\n".join([body_text, *pdf_text_chunks]).strip()
    combined_text = _strip_quoted_and_signature(combined_text)
    combined_text = _normalize_whitespace(combined_text)

    return EmailProcessingResult(
        sender_email=parsed.sender_email,
        subject=parsed.subject,
        clean_text=combined_text,
        message_id=parsed.message_id,
        attachments=parsed.attachments,
    )
