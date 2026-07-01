"""Recruiter notes adapter (unstructured free-text source).

Reads ``.txt`` files of free-flowing recruiter prose. An optional first line of
the form ``candidate_id: <id>`` lets a note be linked explicitly to a candidate;
otherwise identity resolution falls back to name/email/phone found in the text.
"""

from __future__ import annotations

import os
import re

from ..models import Source, SourceError, SourceType
from .base import Adapter, LoadResult, RawRecord

_CID_RE = re.compile(r"^\s*candidate_id\s*:\s*(\S+)\s*$", re.IGNORECASE | re.MULTILINE)


class NotesAdapter(Adapter):
    source_type = SourceType.RECRUITER_NOTES

    def load(self, path: str) -> LoadResult:
        result = LoadResult()
        paths: list[str] = []
        if os.path.isdir(path):
            paths = [
                os.path.join(path, f)
                for f in sorted(os.listdir(path))
                if f.endswith(".txt")
            ]
        elif os.path.exists(path):
            paths = [path]
        else:
            result.errors.append(
                SourceError(f"recruiter_notes:{path}", "ingest", "path not found")
            )
            return result

        for p in paths:
            try:
                with open(p, encoding="utf-8") as fh:
                    text = fh.read()
            except Exception as exc:  # noqa: BLE001 - file-level boundary
                result.errors.append(
                    SourceError(f"recruiter_notes:{p}", "ingest", f"unreadable: {exc}")
                )
                continue

            m = _CID_RE.search(text)
            cid = m.group(1).strip() if m else None
            source = Source(
                type=SourceType.RECRUITER_NOTES,
                id=os.path.basename(p),
                ingested_at=self._now(),
            )
            result.records.append(
                RawRecord(source=source, payload=text, candidate_hint=cid)
            )
        return result
