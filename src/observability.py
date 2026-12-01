"""Langfuse tracing and privacy filtering for Nova."""
from __future__ import annotations

import os
import re
from typing import Any

_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(
    r"(?<!\w)(?:\+34[\s.-]?)?[6789]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}(?!\w)"
)
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")

_langfuse_client = None


def redact_sensitive_text(text: str) -> str:
    """Redact common contact and payment data before it is sent to Langfuse."""
    text = _EMAIL.sub("[EMAIL REDACTADO]", text)
    text = _PHONE.sub("[TELÉFONO REDACTADO]", text)
    return _CARD.sub(_redact_card, text)


def _redact_card(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group())
    checksum = 0
    for index, digit in enumerate(map(int, reversed(digits))):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return "[TARJETA REDACTADA]" if checksum % 10 == 0 else match.group()


def _mask_otel_spans(*, params: Any) -> Any:
    """Apply the same redaction to LangChain observations at export time."""
    from langfuse.types import MaskOtelSpansResult, OtelSpanPatch

    patches = {}
    for identifier, span in params.spans.items():
        replacements = {
            key: redacted
            for key, value in span.attributes.items()
            if isinstance(value, str)
            for redacted in [redact_sensitive_text(value)]
            if redacted != value
        }
        if replacements:
            patches[identifier] = OtelSpanPatch(set_attributes=replacements)

    return MaskOtelSpansResult(span_patches=patches) if patches else None


def get_langfuse_client():
    """Return a lazily initialized client, or None when tracing is not configured."""
    global _langfuse_client
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None

    if _langfuse_client is None:
        if os.getenv("LANGFUSE_HOST") and not os.getenv("LANGFUSE_BASE_URL"):
            os.environ["LANGFUSE_BASE_URL"] = os.environ["LANGFUSE_HOST"]

        from langfuse import Langfuse

        _langfuse_client = Langfuse(mask_otel_spans=_mask_otel_spans)

    return _langfuse_client
