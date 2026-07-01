"""Recruiter CSV extractor.

Structured -> high method confidence (STRUCTURED_FIELD). Column names are mapped
flexibly so small header variations don't break extraction. A combined
``location`` cell like "San Francisco, CA, US" is split positionally.
"""

from __future__ import annotations

from ..adapters.base import RawRecord
from ..models import Method
from .base import Extractor, claim, split_list


def _get(row: dict, *names: str) -> str | None:
    for n in names:
        for key in row:
            if key and key.strip().lower() == n:
                val = row[key]
                if val is not None and str(val).strip():
                    return str(val).strip()
    return None


class CsvExtractor(Extractor):
    def extract(self, record: RawRecord) -> list[Claim]:
        row = record.payload
        src = record.source
        claims: list[Claim] = []
        m = Method.STRUCTURED_FIELD

        cid = _get(row, "candidate_id", "id")
        if cid:
            claims.append(claim("candidate_id", cid, src, m, evidence=f"candidate_id={cid}", conf=1.0))

        name = _get(row, "name", "full_name", "candidate_name")
        if name:
            claims.append(claim("full_name", name, src, m, evidence=f"name={name}", conf=1.0))

        for em in split_list(_get(row, "email", "emails") or ""):
            claims.append(claim("emails", em, src, m, evidence=f"email={em}", conf=1.0))

        for ph in split_list(_get(row, "phone", "phones", "mobile") or ""):
            claims.append(claim("phones", ph, src, m, evidence=f"phone={ph}", conf=0.95))

        headline = _get(row, "headline", "summary")
        if headline:
            claims.append(claim("headline", headline, src, m, evidence=headline, conf=0.9))

        # Location: prefer discrete columns, else split a combined cell.
        city = _get(row, "city")
        region = _get(row, "region", "state")
        country = _get(row, "country")
        combined = _get(row, "location")
        if not (city or region or country) and combined:
            parts = [p.strip() for p in combined.split(",")]
            if len(parts) == 1:
                city = parts[0]
            elif len(parts) == 2:
                city, country = parts[0], parts[1]
            else:
                city, region, country = parts[0], parts[1], parts[-1]
        if city:
            claims.append(claim("location.city", city, src, m, evidence=f"location={combined or city}", conf=0.9))
        if region:
            claims.append(claim("location.region", region, src, m, evidence=f"location={combined or region}", conf=0.9))
        if country:
            claims.append(claim("location.country", country, src, m, evidence=f"location={combined or country}", conf=0.9))

        ye = _get(row, "years_experience", "experience_years", "yoe")
        if ye is not None:
            claims.append(claim("years_experience", ye, src, m, evidence=f"years_experience={ye}", conf=0.9))

        for sk in split_list(_get(row, "skills", "skill") or ""):
            claims.append(claim("skills", sk, src, m, evidence=f"skills cell -> {sk}", conf=0.9))

        # Single current experience entry from company/title columns.
        company = _get(row, "current_company", "company")
        title = _get(row, "title", "current_title", "role")
        if company or title:
            claims.append(
                claim(
                    "experience",
                    {
                        "company": company,
                        "title": title,
                        "start": _get(row, "start", "start_date"),
                        "end": _get(row, "end", "end_date"),
                        "summary": None,
                    },
                    src,
                    m,
                    evidence=f"company={company}, title={title}",
                    conf=0.85,
                )
            )

        linkedin = _get(row, "linkedin", "linkedin_url")
        if linkedin:
            claims.append(claim("links.linkedin", linkedin, src, m, evidence=linkedin, conf=0.95))
        github = _get(row, "github", "github_url")
        if github:
            claims.append(claim("links.github", github, src, m, evidence=github, conf=0.95))
        portfolio = _get(row, "portfolio", "website", "portfolio_url")
        if portfolio:
            claims.append(claim("links.portfolio", portfolio, src, m, evidence=portfolio, conf=0.9))

        return claims
