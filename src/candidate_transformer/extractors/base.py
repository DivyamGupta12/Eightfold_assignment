"""Extractor base + small helpers shared across extractors."""

from __future__ import annotations

import re

from ..adapters.base import RawRecord
from ..models import Claim, Method, Source


class Extractor:
    def extract(self, record: RawRecord) -> list[Claim]:  # pragma: no cover
        raise NotImplementedError


def claim(
    field_path: str,
    value,
    source: Source,
    method: Method,
    *,
    evidence: str = "",
    conf: float = 1.0,
) -> Claim:
    return Claim(
        field_path=field_path,
        value=value,
        source=source,
        method=method,
        evidence=evidence,
        extractor_conf=conf,
    )


_SPLIT = re.compile(r"[;,/|]")


def split_list(value: str) -> list[str]:
    """Split a delimited string ("Python; JS, React") into trimmed parts."""
    if value is None:
        return []
    return [p.strip() for p in _SPLIT.split(str(value)) if p.strip()]
