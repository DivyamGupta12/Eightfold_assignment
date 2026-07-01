"""Extractors: turn a RawRecord into a list of Claims.

One extractor per source type. The registry maps a SourceType to its extractor
so the pipeline can dispatch generically. Adding a source = add an adapter + an
extractor + a trust weight; nothing else changes.
"""

from ..models import SourceType
from .csv_extractor import CsvExtractor
from .linkedin_extractor import LinkedInExtractor
from .notes_extractor import NotesExtractor

EXTRACTORS = {
    SourceType.RECRUITER_CSV: CsvExtractor(),
    SourceType.LINKEDIN: LinkedInExtractor(),
    SourceType.RECRUITER_NOTES: NotesExtractor(),
}

__all__ = ["EXTRACTORS", "CsvExtractor", "LinkedInExtractor", "NotesExtractor"]
