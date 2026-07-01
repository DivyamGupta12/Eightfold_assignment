"""Transport adapters.

Adapters are responsible for **I/O only** — read a CSV, load a JSON file, read a
.txt — and nothing semantic. Each adapter wraps its work in a failure boundary
so a single malformed/missing source yields a ``SourceError`` and the pipeline
keeps going. They emit :class:`RawRecord` objects that extractors turn into
claims.
"""

from ..models import SourceType
from .base import Adapter, RawRecord
from .csv_adapter import CsvAdapter
from .linkedin_adapter import LinkedInAdapter
from .notes_adapter import NotesAdapter

ADAPTERS = {
    SourceType.RECRUITER_CSV: CsvAdapter(),
    SourceType.LINKEDIN: LinkedInAdapter(),
    SourceType.RECRUITER_NOTES: NotesAdapter(),
}

__all__ = [
    "Adapter",
    "RawRecord",
    "ADAPTERS",
    "CsvAdapter",
    "LinkedInAdapter",
    "NotesAdapter",
]
