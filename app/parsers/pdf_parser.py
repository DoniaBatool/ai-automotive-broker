"""
Extract text from a PDF quotation attachment (guide Stage 10).

Optional: only needed if the client confirms PDF quotations are in
scope (guide Stage 10, "Important").
"""
from __future__ import annotations

import io

import pymupdf


def extract_pdf_text(pdf_bytes: bytes) -> str:
    with pymupdf.open(stream=io.BytesIO(pdf_bytes), filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc)
