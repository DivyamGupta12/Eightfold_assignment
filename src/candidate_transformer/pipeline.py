"""End-to-end pipeline orchestration.

The 8-stage flow, grouped into three trust zones:

  Zone A  (per source)   1. ingest  -> 2. extract -> 3. normalize
  Zone B  (cross-source) 4. resolve -> 5. reconcile -> 6/7. score + assemble
  Zone C  (per request)  8. project + validate

Zones A and B never know the output config exists; the canonical record is
always complete. The config only acts in Zone C.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from .adapters import ADAPTERS
from .config import OutputConfig
from .extractors import EXTRACTORS
from .models import CanonicalProfile, Claim, Source, SourceError, SourceType
from .normalize.apply import normalize_claims
from .normalize.names import name_match_key
from .project import ProjectionError, project
from .reconcile import reconcile
from .resolve import cluster_claims
from .validate import validate_output


@dataclass
class SourceInput:
    type: SourceType
    path: str


@dataclass
class CandidateResult:
    profile: CanonicalProfile
    output: dict[str, Any]
    validation_errors: list[str] = field(default_factory=list)


@dataclass
class PipelineResult:
    candidates: list[CandidateResult] = field(default_factory=list)
    source_errors: list[SourceError] = field(default_factory=list)
    claim_count: int = 0


def _ingest(inputs: list[SourceInput]):
    records, errors = [], []
    for inp in inputs:
        adapter = ADAPTERS.get(inp.type)
        if adapter is None:
            errors.append(SourceError(inp.type.value, "ingest", "no adapter registered"))
            continue
        res = adapter.load(inp.path)
        records.extend(res.records)
        errors.extend(res.errors)
    return records, errors


def _extract(records) -> tuple[list[Claim], list[SourceError]]:
    claims, errors = [], []
    for rec in records:
        extractor = EXTRACTORS.get(rec.source.type)
        if extractor is None:
            errors.append(SourceError(rec.source.label(), "extract", "no extractor"))
            continue
        try:
            claims.extend(extractor.extract(rec))
        except Exception as exc:  # noqa: BLE001 - per-record boundary
            errors.append(SourceError(rec.source.label(), "extract", f"failed: {exc}"))
    return claims, errors


def _has_signal(profile: CanonicalProfile) -> bool:
    """A profile is worth emitting if it has any identifying or substantive data
    beyond a bare candidate_id."""
    return bool(
        profile.full_name
        or profile.emails
        or profile.phones
        or profile.skills
        or profile.experience
        or profile.education
    )


def _synth_candidate_id(profile: CanonicalProfile, claims: list[Claim]) -> str:
    """Deterministic id when no source provided one: prefer email, then name,
    else a stable hash of the contributing record ids."""
    if profile.emails:
        return profile.emails[0]
    if profile.full_name:
        return "name:" + name_match_key(profile.full_name).replace(" ", "-")
    rids = sorted({c.source.id for c in claims})
    digest = hashlib.sha1("|".join(rids).encode()).hexdigest()[:10]
    return f"cand-{digest}"


def run_pipeline(inputs: list[SourceInput], config: OutputConfig) -> PipelineResult:
    result = PipelineResult()

    # Zone A: ingest -> extract -> normalize
    records, ingest_errors = _ingest(inputs)
    claims, extract_errors = _extract(records)
    claims = normalize_claims(claims)
    result.source_errors = ingest_errors + extract_errors
    result.claim_count = len(claims)

    # Zone B: resolve -> reconcile (+ score/assemble inside reconcile)
    clusters = cluster_claims(claims)
    for cluster in clusters:
        profile = reconcile(cluster)

        # Drop garbage rows that carry no real signal (e.g. an id with every
        # other value empty/garbage). Recorded as a note, never silently lost.
        if not _has_signal(profile):
            rids = sorted({c.source.id for c in cluster})
            result.source_errors.append(
                SourceError(", ".join(rids), "resolve",
                            "dropped: no usable fields after normalization")
            )
            continue

        if not profile.candidate_id:
            profile.candidate_id = _synth_candidate_id(profile, cluster)
        profile.errors = result.source_errors

        # Zone C: project + validate (per-candidate boundary so on_missing=error
        # fails just that profile, not the whole run).
        try:
            output = project(profile, config)
        except ProjectionError as exc:
            result.candidates.append(
                CandidateResult(profile=profile, output={},
                                validation_errors=[f"projection failed: {exc}"])
            )
            continue
        errors = validate_output(output, config)
        result.candidates.append(
            CandidateResult(profile=profile, output=output, validation_errors=errors)
        )

    # Deterministic ordering of candidates by id.
    result.candidates.sort(key=lambda c: str(c.profile.candidate_id))
    return result
