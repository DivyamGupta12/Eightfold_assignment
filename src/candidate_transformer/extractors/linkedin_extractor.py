"""LinkedIn profile extractor.

Semi-structured: field names differ from ours ("fullName", "positions",
"educations"...), so this is the place that proves the "remap a field from a
canonical path" idea matters. Method is API-like (typed export) -> high-ish
confidence, below the authoritative recruiter CSV but above free-text notes.
"""

from __future__ import annotations

from ..adapters.base import RawRecord
from ..models import Method
from .base import Extractor, claim


def _s(val) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    return text or None


class LinkedInExtractor(Extractor):
    def extract(self, record: RawRecord) -> list[Claim]:
        p = record.payload
        src = record.source
        m = Method.API
        claims: list[Claim] = []

        cid = _s(p.get("candidate_id"))
        if cid:
            claims.append(claim("candidate_id", cid, src, m, evidence="candidate_id", conf=0.8))

        name = _s(p.get("fullName") or p.get("name"))
        if name:
            claims.append(claim("full_name", name, src, m, evidence=f"fullName={name}", conf=0.9))

        headline = _s(p.get("headline"))
        if headline:
            claims.append(claim("headline", headline, src, m, evidence=f"headline={headline}", conf=0.9))

        email = _s(p.get("emailAddress") or p.get("email"))
        if email:
            claims.append(claim("emails", email, src, m, evidence=f"emailAddress={email}", conf=0.85))

        phone = _s(p.get("phoneNumber") or p.get("phone"))
        if phone:
            claims.append(claim("phones", phone, src, m, evidence=f"phoneNumber={phone}", conf=0.8))

        # Location is a single free string: "City, Region, Country".
        loc = _s(p.get("location"))
        if loc:
            parts = [x.strip() for x in loc.split(",")]
            if len(parts) >= 1 and parts[0]:
                claims.append(claim("location.city", parts[0], src, m, evidence=f"location={loc}", conf=0.85))
            if len(parts) >= 3:
                claims.append(claim("location.region", parts[1], src, m, evidence=f"location={loc}", conf=0.8))
            if len(parts) >= 2:
                claims.append(claim("location.country", parts[-1], src, m, evidence=f"location={loc}", conf=0.85))

        url = _s(p.get("profileUrl") or p.get("publicProfileUrl"))
        if url:
            claims.append(claim("links.linkedin", url, src, m, evidence=url, conf=0.95))
        for w in p.get("websites") or []:
            w = _s(w)
            if w:
                claims.append(claim("links.portfolio", w, src, m, evidence=w, conf=0.7))

        for sk in p.get("skills") or []:
            sk = _s(sk)
            if sk:
                claims.append(claim("skills", sk, src, m, evidence=f"skills[]={sk}", conf=0.85))

        for pos in p.get("positions") or []:
            if not isinstance(pos, dict):
                continue
            claims.append(
                claim(
                    "experience",
                    {
                        "company": _s(pos.get("companyName") or pos.get("company")),
                        "title": _s(pos.get("title")),
                        "start": _s(pos.get("startDate")),
                        "end": _s(pos.get("endDate")),
                        "summary": _s(pos.get("description") or pos.get("summary")),
                    },
                    src,
                    m,
                    evidence=f"positions[]={_s(pos.get('companyName'))}",
                    conf=0.85,
                )
            )

        for edu in p.get("educations") or p.get("education") or []:
            if not isinstance(edu, dict):
                continue
            claims.append(
                claim(
                    "education",
                    {
                        "institution": _s(edu.get("schoolName") or edu.get("institution")),
                        "degree": _s(edu.get("degreeName") or edu.get("degree")),
                        "field": _s(edu.get("fieldOfStudy") or edu.get("field")),
                        "end_year": _s(edu.get("endYear") or edu.get("end_year")),
                    },
                    src,
                    m,
                    evidence=f"educations[]={_s(edu.get('schoolName'))}",
                    conf=0.85,
                )
            )

        return claims
