"""
Parse a raw MIME dealer-reply email (guide Stage 9.1 / Section 28).

Responsibilities: parse MIME, identify sender, extract plain text /
HTML, identify attachments. Does NOT clean HTML or strip
signatures/quoted replies --- that is html_cleaner + the conservative
regex cleanup in email_service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser


@dataclass
class ParsedEmail:
    sender_email: str
    subject: str
    plain_text: str | None
    html_body: str | None
    attachments: list[tuple[str, bytes]] = field(default_factory=list)
    message_id: str | None = None
    in_reply_to: str | None = None


def parse_raw_email(raw_email: bytes) -> ParsedEmail:
    message: EmailMessage = BytesParser(policy=policy.default).parsebytes(raw_email)

    plain_text: str | None = None
    html_body: str | None = None
    attachments: list[tuple[str, bytes]] = []

    if message.is_multipart():
        for part in message.walk():
            content_type = part.get_content_type()
            disposition = part.get_content_disposition()

            if disposition == "attachment":
                filename = part.get_filename() or "attachment"
                payload = part.get_payload(decode=True) or b""
                attachments.append((filename, payload))
                continue

            if content_type == "text/plain" and plain_text is None:
                plain_text = part.get_content()
            elif content_type == "text/html" and html_body is None:
                html_body = part.get_content()
    else:
        if message.get_content_type() == "text/html":
            html_body = message.get_content()
        else:
            plain_text = message.get_content()

    sender = message.get("From", "")
    # Extract bare email address from a "Name <email>" style From header.
    if "<" in sender and ">" in sender:
        sender_email = sender.split("<", 1)[1].split(">", 1)[0].strip()
    else:
        sender_email = sender.strip()

    return ParsedEmail(
        sender_email=sender_email,
        subject=str(message.get("Subject", "")),
        plain_text=plain_text,
        html_body=html_body,
        attachments=attachments,
        message_id=message.get("Message-Id"),
        in_reply_to=message.get("In-Reply-To"),
    )
