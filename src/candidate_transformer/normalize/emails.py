"""Email normalization: lowercase, trim, and RFC-ish validation.

We intentionally use a pragmatic regex rather than full RFC 5322 — the goal is
to reject obvious garbage, not to be a mail server. Invalid -> quarantine.
"""

from __future__ import annotations

import re

from . import NormResult

# Pragmatic, deliberately strict-enough pattern.
_EMAIL_RE = re.compile(
    r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$",
    re.IGNORECASE,
)


def normalize_email(value, *_args) -> NormResult:
    if value is None:
        return NormResult.bad("empty email")
    text = str(value).strip().lower()
    if not text:
        return NormResult.bad("empty email")
    # Strip common wrappers like "mailto:" or surrounding angle brackets.
    text = text.removeprefix("mailto:").strip("<> ")
    if not _EMAIL_RE.match(text):
        return NormResult.bad(f"invalid email: {value!r}")
    return NormResult.good(text)
