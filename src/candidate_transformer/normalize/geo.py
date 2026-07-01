"""Country normalization to ISO-3166 alpha-2.

Free-text country names and common aliases are mapped to two-letter codes via
``pycountry`` plus a small alias table. Anything unrecognized becomes ``None``
rather than a guess.
"""

from __future__ import annotations

import pycountry

from . import NormResult

# Common informal names / abbreviations pycountry does not match directly.
_ALIASES = {
    "usa": "US", "u.s.a": "US", "u.s.": "US", "us": "US",
    "united states of america": "US", "america": "US",
    "uk": "GB", "u.k.": "GB", "britain": "GB", "great britain": "GB",
    "england": "GB", "scotland": "GB", "wales": "GB",
    "uae": "AE", "u.a.e": "AE",
    "south korea": "KR", "korea": "KR",
    "russia": "RU", "vietnam": "VN", "laos": "LA", "syria": "SY",
    "iran": "IR", "bolivia": "BO", "venezuela": "VE", "tanzania": "TZ",
    "czech republic": "CZ", "czechia": "CZ",
}


def normalize_country(value, *_args) -> NormResult:
    if value is None:
        return NormResult.bad("empty country")
    text = str(value).strip()
    if not text:
        return NormResult.bad("empty country")

    key = text.lower().strip(". ")
    if key in _ALIASES:
        return NormResult.good(_ALIASES[key])

    # Already a 2-letter code?
    if len(text) == 2:
        match = pycountry.countries.get(alpha_2=text.upper())
        if match:
            return NormResult.good(match.alpha_2)

    # 3-letter code?
    if len(text) == 3:
        match = pycountry.countries.get(alpha_3=text.upper())
        if match:
            return NormResult.good(match.alpha_2)

    # Full name (exact then fuzzy).
    match = pycountry.countries.get(name=text)
    if match:
        return NormResult.good(match.alpha_2)
    try:
        results = pycountry.countries.search_fuzzy(text)
        if results:
            return NormResult.good(results[0].alpha_2)
    except LookupError:
        pass

    return NormResult.bad(f"unknown country: {value!r}")
