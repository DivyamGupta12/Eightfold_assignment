"""Adapter base types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..models import Source, SourceError


@dataclass
class RawRecord:
    """One raw unit of input (a CSV row, a LinkedIn profile, a notes file).

    ``payload`` is whatever shape is natural for the source (dict or str).
    ``candidate_hint`` is an optional explicit candidate id carried by the
    source, used as a strong identity-resolution key when present.
    """

    source: Source
    payload: Any
    candidate_hint: str | None = None


@dataclass
class LoadResult:
    records: list[RawRecord] = field(default_factory=list)
    errors: list[SourceError] = field(default_factory=list)


class Adapter:
    """Base adapter. Subclasses implement :meth:`load`."""

    source_type = None

    def load(self, path: str) -> LoadResult:  # pragma: no cover - interface
        raise NotImplementedError

    @staticmethod
    def _now() -> str:
        # Deterministic placeholder; real ingestion time would come from the
        # source. Sources carry their own ingested_at where available.
        return "1970-01-01T00:00:00Z"
