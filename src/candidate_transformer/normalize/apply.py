"""Per-claim normalization stage.

Runs after extraction, before identity resolution. Each claim is normalized in
isolation by its ``field_path``. A claim whose value fails normalization is
*quarantined* (kept for provenance, never used as a value). Phone numbers get a
region hint derived from the country claim of the *same source record*, so
national-format numbers parse correctly.
"""

from __future__ import annotations

from dataclasses import replace

from ..models import Claim
from . import (
    canonicalize_skill,
    normalize_country,
    normalize_email,
    normalize_month,
    normalize_name,
    normalize_phone,
    normalize_year,
)


def _region_hints(claims: list[Claim]) -> dict[str, str]:
    """Map source.id -> ISO2 region from that record's country claim, if any."""
    hints: dict[str, str] = {}
    for c in claims:
        if c.field_path == "location.country":
            res = normalize_country(c.value)
            if res.ok:
                hints[c.source.id] = res.value
    return hints


def _norm_experience(value: dict) -> dict:
    out = dict(value)
    for key in ("start", "end"):
        if out.get(key) is not None:
            res = normalize_month(out[key])
            out[key] = res.value if res.ok else None
    return out


def _norm_education(value: dict) -> dict:
    out = dict(value)
    if out.get("end_year") is not None:
        res = normalize_year(out["end_year"])
        out["end_year"] = res.value if res.ok else None
    return out


def normalize_claims(claims: list[Claim]) -> list[Claim]:
    hints = _region_hints(claims)
    out: list[Claim] = []

    for c in claims:
        fp = c.field_path

        if fp == "emails":
            res = normalize_email(c.value)
            out.append(c.with_normalized(res.value) if res.ok
                       else c.with_normalized(None, quarantined=True, reason=res.reason))

        elif fp == "phones":
            res = normalize_phone(c.value, hints.get(c.source.id))
            out.append(c.with_normalized(res.value) if res.ok
                       else c.with_normalized(None, quarantined=True, reason=res.reason))

        elif fp == "full_name":
            res = normalize_name(c.value)
            out.append(c.with_normalized(res.value) if res.ok
                       else c.with_normalized(None, quarantined=True, reason=res.reason))

        elif fp == "location.country":
            res = normalize_country(c.value)
            out.append(c.with_normalized(res.value) if res.ok
                       else c.with_normalized(None, quarantined=True, reason=res.reason))

        elif fp == "years_experience":
            yr = _coerce_number(c.value)
            out.append(c.with_normalized(yr) if yr is not None
                       else c.with_normalized(None, quarantined=True, reason=f"non-numeric years: {c.value!r}"))

        elif fp == "skills":
            res = canonicalize_skill(c.value)
            if res.ok:
                # Keep canonical name; tag known/unknown via evidence note on conf.
                nc = c.with_normalized(res.value)
                # Unknown skills get a confidence haircut.
                out.append(nc if res.reason == "known"
                           else replace(nc, extractor_conf=nc.extractor_conf * 0.8))
            else:
                out.append(c.with_normalized(None, quarantined=True, reason=res.reason))

        elif fp == "experience":
            out.append(c.with_normalized(_norm_experience(c.value)))

        elif fp == "education":
            out.append(c.with_normalized(_norm_education(c.value)))

        else:
            # candidate_id, headline, location.city/region, links.* : pass through
            # (trim only). Stored as-is.
            val = c.value.strip() if isinstance(c.value, str) else c.value
            out.append(c.with_normalized(val))

    return out


def _coerce_number(value):
    try:
        f = float(str(value).strip())
        return int(f) if f.is_integer() else f
    except (TypeError, ValueError):
        return None
