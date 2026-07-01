"""LinkedIn profile adapter (semi-structured source).

Live LinkedIn scraping violates their ToS and is non-deterministic, so we treat
LinkedIn as an *exported* profile: a JSON file (one profile per file, or a JSON
array of profiles). This keeps the run deterministic and reproducible while
still exercising a semi-structured source whose field names do not match ours.

The architecture treats this as just another adapter — swapping in a real
scraper later changes nothing downstream.
"""

from __future__ import annotations

import json
import os

from ..models import Source, SourceError, SourceType
from .base import Adapter, LoadResult, RawRecord


class LinkedInAdapter(Adapter):
    source_type = SourceType.LINKEDIN

    def load(self, path: str) -> LoadResult:
        result = LoadResult()
        paths: list[str] = []
        if os.path.isdir(path):
            paths = [
                os.path.join(path, f)
                for f in sorted(os.listdir(path))
                if f.endswith(".json")
            ]
        elif os.path.exists(path):
            paths = [path]
        else:
            result.errors.append(
                SourceError(f"linkedin:{path}", "ingest", "path not found")
            )
            return result

        for p in paths:
            try:
                with open(p, encoding="utf-8") as fh:
                    data = json.load(fh)
            except Exception as exc:  # noqa: BLE001 - file-level boundary
                result.errors.append(
                    SourceError(f"linkedin:{p}", "ingest", f"bad json: {exc}")
                )
                continue

            profiles = data if isinstance(data, list) else [data]
            for j, profile in enumerate(profiles):
                if not isinstance(profile, dict):
                    result.errors.append(
                        SourceError(
                            f"linkedin:{p}#{j}", "ingest", "profile is not an object"
                        )
                    )
                    continue
                cid = (
                    str(profile.get("candidate_id")).strip()
                    if profile.get("candidate_id")
                    else None
                )
                source = Source(
                    type=SourceType.LINKEDIN,
                    id=f"{os.path.basename(p)}#{cid or j}",
                    ingested_at=str(profile.get("ingested_at") or self._now()),
                )
                result.records.append(
                    RawRecord(source=source, payload=profile, candidate_hint=cid)
                )
        return result
