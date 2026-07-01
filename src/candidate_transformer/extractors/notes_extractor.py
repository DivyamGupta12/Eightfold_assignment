"""Recruiter notes extractor (unstructured free text).

This is the hardest source and the one where "wrong-but-confident" is most
dangerous, so the rules are deliberately conservative:

* Every claim must cite the exact text span it came from (``evidence``). If we
  can't point at the text, we don't emit a claim. This is the anti-hallucination
  contract.
* Confidence is low (free-text method weights) so structured sources win ties.
* Skills are only recognized from a known vocabulary; we do not invent skills
  from arbitrary capitalized words.
"""

from __future__ import annotations

import re

from ..adapters.base import RawRecord
from ..models import Method
from ..normalize.skills import _ALIAS_TO_CANON
from .base import Extractor, claim

_EMAIL = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.IGNORECASE)
# Loose phone-ish runs; validity is decided later by the phone normalizer.
_PHONE = re.compile(r"(?<!\w)(\+?\d[\d\-\s().]{7,}\d)(?!\w)")
_NAME_LABEL = re.compile(r"(?:^|\n)\s*name\s*:\s*([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){0,3})", re.IGNORECASE)
_SPOKE = re.compile(r"\b(?:spoke|talked|met|call)\w*\s+(?:with|to)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})")
_YEARS = re.compile(r"(\d{1,2}(?:\.\d)?)\+?\s*(?:years|yrs)\b", re.IGNORECASE)
_TITLE = re.compile(r"\b(?:works?\s+as|currently|role\s*:?)\s+(?:an?\s+)?([A-Z][A-Za-z ]{2,40}?)(?:\s+at\b|[.,\n])", re.IGNORECASE)
_COMPANY = re.compile(r"\bat\s+([A-Z][A-Za-z0-9.&' ]{1,40}?)(?:[.,\n]|\s+as\b|\s+since\b)")


def _window(text: str, start: int, end: int, pad: int = 25) -> str:
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    return text[a:b].replace("\n", " ").strip()


class NotesExtractor(Extractor):
    def extract(self, record: RawRecord) -> list[Claim]:
        text = record.payload or ""
        src = record.source
        claims: list[Claim] = []

        if record.candidate_hint:
            claims.append(
                claim("candidate_id", record.candidate_hint, src, Method.REGEX,
                      evidence="candidate_id header", conf=0.9)
            )

        for m in _EMAIL.finditer(text):
            claims.append(claim("emails", m.group(0), src, Method.REGEX,
                                evidence=_window(text, *m.span()), conf=0.8))

        for m in _PHONE.finditer(text):
            claims.append(claim("phones", m.group(1), src, Method.REGEX,
                                evidence=_window(text, *m.span()), conf=0.6))

        name = None
        m = _NAME_LABEL.search(text)
        if m:
            name = m.group(1).strip()
            claims.append(claim("full_name", name, src, Method.HEURISTIC_SPAN,
                                evidence=_window(text, *m.span()), conf=0.7))
        else:
            m = _SPOKE.search(text)
            if m:
                name = m.group(1).strip()
                claims.append(claim("full_name", name, src, Method.HEURISTIC_SPAN,
                                    evidence=_window(text, *m.span()), conf=0.55))

        m = _YEARS.search(text)
        if m:
            claims.append(claim("years_experience", m.group(1), src, Method.HEURISTIC_SPAN,
                                evidence=_window(text, *m.span()), conf=0.6))

        m = _TITLE.search(text)
        if m:
            claims.append(claim("headline", m.group(1).strip(), src, Method.HEURISTIC_SPAN,
                                evidence=_window(text, *m.span()), conf=0.5))

        m = _COMPANY.search(text)
        if m:
            claims.append(
                claim("experience",
                      {"company": m.group(1).strip(), "title": None,
                       "start": None, "end": None, "summary": None},
                      src, Method.HEURISTIC_SPAN,
                      evidence=_window(text, *m.span()), conf=0.45)
            )

        # Skills: only from known vocabulary, matched as whole words.
        lower = text.lower()
        seen: set[str] = set()
        for alias in sorted(_ALIAS_TO_CANON, key=len, reverse=True):
            if len(alias) < 2:
                continue
            pat = re.compile(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", re.IGNORECASE)
            mm = pat.search(lower)
            if mm and _ALIAS_TO_CANON[alias] not in seen:
                seen.add(_ALIAS_TO_CANON[alias])
                claims.append(claim("skills", alias, src, Method.HEURISTIC_SPAN,
                                    evidence=_window(text, *mm.span()), conf=0.55))

        return claims
