"""Phone normalization to E.164.

Uses an optional region hint (derived from the candidate's location/source) so
that national-format numbers can be parsed. Anything that does not parse into a
valid number is rejected (-> quarantine -> null), never coerced.
"""

from __future__ import annotations

import phonenumbers

from . import NormResult

_GARBAGE = {"", "n/a", "na", "none", "null", "-", "tbd", "unknown"}


def normalize_phone(value, region: str | None = None) -> NormResult:
    if value is None:
        return NormResult.bad("empty phone")
    text = str(value).strip()
    if text.lower() in _GARBAGE:
        return NormResult.bad(f"garbage phone value: {value!r}")

    # If the number already carries a country code, region is ignored by the lib.
    region_hint = (region or "").upper() or None
    try:
        parsed = phonenumbers.parse(text, region_hint)
    except phonenumbers.NumberParseException as exc:
        return NormResult.bad(f"unparseable phone {value!r}: {exc}")

    if not phonenumbers.is_valid_number(parsed):
        return NormResult.bad(f"invalid phone number: {value!r}")

    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    return NormResult.good(e164)
