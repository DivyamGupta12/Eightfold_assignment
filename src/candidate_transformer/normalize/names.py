"""Name normalization.

Unicode-normalized and whitespace-collapsed, but casing is *preserved* (names
are not lowercased). A separate ``match_key`` form is used only for identity
resolution and comparison, never stored as the canonical value.
"""

from __future__ import annotations

import re
import unicodedata

from . import NormResult

_WS = re.compile(r"\s+")


def normalize_name(value, *_args) -> NormResult:
    if value is None:
        return NormResult.bad("empty name")
    text = unicodedata.normalize("NFKC", str(value)).strip()
    text = _WS.sub(" ", text)
    if not text:
        return NormResult.bad("empty name")
    return NormResult.good(text)


def name_match_key(value) -> str:
    """Lowercased, accent-stripped, punctuation-free key for matching only."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-zA-Z0-9 ]", " ", text).lower()
    return _WS.sub(" ", text).strip()
