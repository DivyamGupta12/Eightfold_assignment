"""Projection layer.

Turns the complete, config-agnostic canonical record into exactly the shape the
caller asked for. This is the ONLY place the output config is interpreted —
nothing upstream knows it exists, which is what makes "reshape output, no code
changes" true.

For each requested field:
1. resolve the value from the canonical record via its ``from`` path,
2. apply the per-field ``normalize`` (reusing the same normalizer functions),
3. apply the ``on_missing`` policy (null / omit / error).
"""

from __future__ import annotations

from typing import Any

from .config import OutputConfig
from .models import CanonicalProfile
from .normalize import NORMALIZERS
from .pathutil import resolve_path


class ProjectionError(ValueError):
    """Raised when on_missing='error' and a value is absent."""


def _is_missing(found: bool, value: Any) -> bool:
    if not found or value is None:
        return True
    if isinstance(value, (list, str, dict)) and len(value) == 0:
        return True
    return False


def _apply_normalize(value: Any, norm_key: str):
    fn = NORMALIZERS.get(norm_key)
    if fn is None:
        # Unknown normalizer key: leave value untouched (config validated types,
        # but normalizer names are open-ended).
        return value
    if isinstance(value, list):
        out = []
        for v in value:
            res = fn(v)
            if res.ok and res.value is not None:
                out.append(res.value)
        return out
    res = fn(value)
    return res.value if res.ok else None


def project(profile: CanonicalProfile, config: OutputConfig) -> dict[str, Any]:
    canonical = profile.to_canonical_dict()

    if config.is_default:
        # Default projection: the full canonical schema, with optional toggles.
        out = dict(canonical)
        if not config.include_confidence:
            out.pop("overall_confidence", None)
        if not config.include_provenance:
            out.pop("provenance", None)
        return out

    out: dict[str, Any] = {}
    for spec in config.fields:
        found, value = resolve_path(canonical, spec.from_path)

        if spec.normalize and not _is_missing(found, value):
            value = _apply_normalize(value, spec.normalize)

        if _is_missing(found, value):
            if config.on_missing == "error":
                raise ProjectionError(
                    f"missing required value for '{spec.path}' (from '{spec.from_path}')"
                )
            if config.on_missing == "omit":
                continue
            # on_missing == "null"
            out[spec.path] = None
            continue

        out[spec.path] = value

    if config.include_confidence:
        out["overall_confidence"] = canonical["overall_confidence"]
    if config.include_provenance:
        out["provenance"] = canonical["provenance"]

    return out
