"""
Convert an HTML dealer reply into readable plain text (guide Stage 9.2).
"""
from __future__ import annotations

from bs4 import BeautifulSoup


def html_to_text(html_body: str) -> str:
    soup = BeautifulSoup(html_body, "html.parser")
    return soup.get_text("\n", strip=True)
