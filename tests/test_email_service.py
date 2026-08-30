from app.services.email_service import process_dealer_reply


def test_signature_is_stripped_conservatively():
    raw = (
        b"From: ABC Motors <sales@abc.com>\r\n"
        b"Subject: Quote\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"\r\n"
        b"Our best price is USD 21,500.\n\nBest regards,\nJohn - ABC Motors\n555-0100"
    )
    result = process_dealer_reply(raw)
    assert "USD 21,500" in result.clean_text
    assert "555-0100" not in result.clean_text


def test_quoted_previous_message_is_stripped():
    raw = (
        b"From: ABC Motors <sales@abc.com>\r\n"
        b"Subject: Re: Quote\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"\r\n"
        b"Our price is USD 21,500.\n\nOn Mon, Jan 1, 2026, Customer wrote:\n> Please send a quote"
    )
    result = process_dealer_reply(raw)
    assert "USD 21,500" in result.clean_text
    assert "Please send a quote" not in result.clean_text
