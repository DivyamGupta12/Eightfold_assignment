"""Recruiter CSV adapter (structured source).

Reads a CSV where each row is one candidate. Per-row failures are isolated: a
broken row becomes a SourceError, the rest of the file still loads.
"""

from __future__ import annotations

import csv
import os

from ..models import Source, SourceError, SourceType
from .base import Adapter, LoadResult, RawRecord


class CsvAdapter(Adapter):
    source_type = SourceType.RECRUITER_CSV

    def load(self, path: str) -> LoadResult:
        result = LoadResult()
        if not os.path.exists(path):
            result.errors.append(
                SourceError(f"recruiter_csv:{path}", "ingest", "file not found")
            )
            return result

        try:
            with open(path, newline="", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                for i, row in enumerate(reader):
                    try:
                        # Skip fully empty rows.
                        if not any((v or "").strip() for v in row.values()):
                            continue
                        cid = (row.get("candidate_id") or "").strip() or None
                        ingested = (row.get("ingested_at") or "").strip() or self._now()
                        rec_id = cid or f"row{i + 1}"
                        source = Source(
                            type=SourceType.RECRUITER_CSV,
                            id=f"{os.path.basename(path)}#{rec_id}",
                            ingested_at=ingested,
                        )
                        result.records.append(
                            RawRecord(source=source, payload=row, candidate_hint=cid)
                        )
                    except Exception as exc:  # noqa: BLE001 - row-level boundary
                        result.errors.append(
                            SourceError(
                                f"recruiter_csv:{path}#row{i + 1}",
                                "ingest",
                                f"bad row: {exc}",
                            )
                        )
        except Exception as exc:  # noqa: BLE001 - file-level boundary
            result.errors.append(
                SourceError(f"recruiter_csv:{path}", "ingest", f"unreadable csv: {exc}")
            )
        return result
