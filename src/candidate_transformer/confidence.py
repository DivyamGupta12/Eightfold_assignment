"""Confidence model and trust weights.

Three explainable layers:

1. **Per-claim**: ``extractor_conf * method_weight * source_trust``.
2. **Per-field**: the winning claim's score, boosted by corroboration (multiple
   independent sources agreeing) and discounted when high-trust sources directly
   conflict. This is the "wrong-but-confident" guardrail: a contested field
   reports *lower* confidence, never a confident wrong answer.
3. **Overall**: coverage-weighted mean of per-field confidences.

All weights live here so adding a source or retuning trust is a one-file change.
"""

from __future__ import annotations

from .models import Claim, Method, SourceType

# How much we trust a source type as a system of record (0..1).
SOURCE_TRUST: dict[SourceType, float] = {
    SourceType.ATS: 1.0,
    SourceType.RECRUITER_CSV: 0.9,
    SourceType.GITHUB: 0.8,
    SourceType.LINKEDIN: 0.75,
    SourceType.RESUME: 0.6,
    SourceType.RECRUITER_NOTES: 0.5,
}

# How much we trust the extraction method (0..1).
METHOD_WEIGHT: dict[Method, float] = {
    Method.STRUCTURED_FIELD: 1.0,
    Method.API: 0.9,
    Method.REGEX: 0.7,
    Method.HEURISTIC_SPAN: 0.65,
    Method.LLM_SPAN: 0.6,
}

# A source is "high trust" for conflict-penalty purposes at/above this bar.
HIGH_TRUST_BAR = 0.75

# Fields important enough to weigh more in overall confidence.
FIELD_WEIGHTS: dict[str, float] = {
    "full_name": 2.0,
    "emails": 2.0,
    "phones": 1.5,
    "skills": 1.5,
    "experience": 1.5,
    "location": 1.0,
    "education": 1.0,
    "headline": 0.5,
    "years_experience": 1.0,
    "links": 0.5,
}


def claim_score(claim: Claim) -> float:
    """Per-claim confidence in [0, 1]."""
    trust = SOURCE_TRUST.get(claim.source.type, 0.5)
    method = METHOD_WEIGHT.get(claim.method, 0.5)
    return max(0.0, min(1.0, claim.extractor_conf * method * trust))


def is_high_trust(claim: Claim) -> bool:
    return SOURCE_TRUST.get(claim.source.type, 0.0) >= HIGH_TRUST_BAR


def field_confidence(winner: Claim, contenders: list[Claim]) -> float:
    """Confidence for a scalar field given the winning claim and all contenders.

    * Corroboration: each *additional independent source* asserting the winning
      value adds a diminishing boost.
    * Conflict: if a high-trust source asserts a *different* value, apply a
      penalty (honest uncertainty).
    """
    base = claim_score(winner)

    agree_sources = {
        c.source.label() for c in contenders if c.value == winner.value
    }
    disagree = [c for c in contenders if c.value != winner.value]

    # Diminishing corroboration boost: +0.05, +0.025, ...
    boost = 0.0
    for i in range(max(0, len(agree_sources) - 1)):
        boost += 0.05 / (2**i)

    penalty = 0.0
    if any(is_high_trust(c) for c in disagree):
        penalty = 0.2  # contested by a high-trust source -> be humble

    return max(0.0, min(1.0, base + boost - penalty))


def overall_confidence(field_conf: dict[str, float]) -> float:
    """Coverage-weighted confidence over the *full* set of important fields.

    The denominator is the total weight of all important fields (fixed), not
    just the present ones. A field that is absent contributes 0. This makes the
    score reflect *completeness* as well as per-field certainty, so a sparse or
    near-empty profile honestly reports low confidence instead of a misleading
    high number from its one populated field.
    """
    den = sum(FIELD_WEIGHTS.values())
    num = 0.0
    for field, conf in field_conf.items():
        if field in FIELD_WEIGHTS:
            num += FIELD_WEIGHTS[field] * conf
    return round(num / den, 4) if den else 0.0
