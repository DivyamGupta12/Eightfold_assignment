"""Normalization layer.

Each normalizer takes a raw value and returns a :class:`NormResult`. The
contract is strict and is what makes the system *honest*:

* If the value can be canonicalized -> ``ok=True`` with the canonical value.
* If it cannot -> ``ok=False`` with a reason. The caller quarantines the claim
  and the field becomes ``null``. We never guess and never invent.

The same normalizer functions are reused by the projection layer, so a config
that requests ``"normalize": "E164"`` runs the exact same code as the canonical
pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class NormResult:
    ok: bool
    value: Any = None
    reason: str = ""

    @staticmethod
    def good(value: Any) -> "NormResult":
        return NormResult(ok=True, value=value)

    @staticmethod
    def bad(reason: str) -> "NormResult":
        return NormResult(ok=False, value=None, reason=reason)


from .dates import normalize_month, normalize_year  # noqa: E402
from .emails import normalize_email  # noqa: E402
from .geo import normalize_country  # noqa: E402
from .names import normalize_name  # noqa: E402
from .phones import normalize_phone  # noqa: E402
from .skills import canonicalize_skill  # noqa: E402

# Registry used by the projection layer to resolve a config's "normalize" key.
NORMALIZERS = {
    "E164": normalize_phone,
    "email": normalize_email,
    "country_iso2": normalize_country,
    "year_month": normalize_month,
    "year": normalize_year,
    "name": normalize_name,
    "canonical": canonicalize_skill,
}

__all__ = [
    "NormResult",
    "NORMALIZERS",
    "normalize_phone",
    "normalize_email",
    "normalize_country",
    "normalize_month",
    "normalize_year",
    "normalize_name",
    "canonicalize_skill",
]
