"""Date normalization.

Canonical month format is ``YYYY-MM``. Key rules, in service of "never invent":

* "Present"/"current"/"now"/empty end dates -> ``None`` (ongoing), not today.
* If only a year is known, we *coarsen* to the year and refuse to guess a month.
  ``normalize_month`` returns the year-only string ``YYYY`` in that case rather
  than fabricating ``-01``.
* Unparseable -> rejected.
"""

from __future__ import annotations

import re

from . import NormResult

_PRESENT = {"present", "current", "now", "ongoing", "till date", "to date", ""}

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_YYYY_MM = re.compile(r"^(\d{4})[-/](\d{1,2})$")
_MM_YYYY = re.compile(r"^(\d{1,2})[-/](\d{4})$")
_MON_YYYY = re.compile(r"^([a-zA-Z]{3,9})[\s.,-]+(\d{4})$")
_YYYY = re.compile(r"^(\d{4})$")


def _valid_year(y: int) -> bool:
    return 1900 <= y <= 2100


def normalize_month(value) -> NormResult:
    """Return ``YYYY-MM`` when month is known, ``YYYY`` when only year is known,
    or ``None`` for ongoing/present. Reject anything unrecognized."""
    if value is None:
        return NormResult.good(None)
    text = str(value).strip()
    if text.lower() in _PRESENT:
        return NormResult.good(None)

    m = _YYYY_MM.match(text)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if _valid_year(year) and 1 <= month <= 12:
            return NormResult.good(f"{year:04d}-{month:02d}")
        return NormResult.bad(f"out-of-range date: {value!r}")

    m = _MM_YYYY.match(text)
    if m:
        month, year = int(m.group(1)), int(m.group(2))
        if _valid_year(year) and 1 <= month <= 12:
            return NormResult.good(f"{year:04d}-{month:02d}")
        return NormResult.bad(f"out-of-range date: {value!r}")

    m = _MON_YYYY.match(text)
    if m:
        mon = _MONTHS.get(m.group(1).lower())
        year = int(m.group(2))
        if mon and _valid_year(year):
            return NormResult.good(f"{year:04d}-{mon:02d}")
        return NormResult.bad(f"unrecognized month: {value!r}")

    m = _YYYY.match(text)
    if m:
        year = int(m.group(1))
        if _valid_year(year):
            # Coarsen: year known, month unknown. Do not fabricate a month.
            return NormResult.good(f"{year:04d}")
        return NormResult.bad(f"out-of-range year: {value!r}")

    return NormResult.bad(f"unparseable date: {value!r}")


def normalize_year(value) -> NormResult:
    """Return a 4-digit integer year, or reject."""
    if value is None:
        return NormResult.good(None)
    text = str(value).strip()
    if text.lower() in _PRESENT:
        return NormResult.good(None)
    m = re.search(r"(\d{4})", text)
    if m:
        year = int(m.group(1))
        if _valid_year(year):
            return NormResult.good(year)
    return NormResult.bad(f"unparseable year: {value!r}")
