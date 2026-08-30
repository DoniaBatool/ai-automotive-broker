from app.parsers.email_parser import parse_raw_email
from app.parsers.html_cleaner import html_to_text


def test_parse_plain_text_email():
    raw = (
        b"From: ABC Motors <sales@abc.com>\r\n"
        b"Subject: Re: Toyota Corolla Quote\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"\r\n"
        b"Toyota Corolla GLI 2023:\nUSD 21,500\n\nDelivery: 3 weeks.\n\nRegards,\nABC Motors"
    )
    parsed = parse_raw_email(raw)
    assert parsed.sender_email == "sales@abc.com"
    assert "USD 21,500" in (parsed.plain_text or "")


def test_html_email_converts_to_readable_text():
    html = "<div><p>Hello,</p><p>Our best price is <b>USD 21,500</b>.</p></div>"
    text = html_to_text(html)
    assert "USD 21,500" in text
    assert "<b>" not in text
