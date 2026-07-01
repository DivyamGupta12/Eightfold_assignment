"""Core data model.

The whole architecture rests on one idea: **everything a source tells us is a
`Claim`**. Sources never write into the profile directly; they emit atomic,
immutable claims. The canonical profile is *derived* from claims by
deterministic reconciliation. This gives us provenance for free (a claim is a
provenance record), makes confidence a property of evidence, and cleanly
separates "what we were told" (claims) from "what we believe" (canonical) from
"what we expose" (projection).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SourceType(str, Enum):
    """Where a claim came from. Ordered loosely from most to least authoritative.

    New sources are added here and given a trust weight in ``confidence.py`` —
    nothing else in the pipeline needs to change.
    """

    ATS = "ats"
    RECRUITER_CSV = "recruiter_csv"
    GITHUB = "github"
    LINKEDIN = "linkedin"
    RESUME = "resume"
    RECRUITER_NOTES = "recruiter_notes"


class Method(str, Enum):
    """How a value was obtained from a source. Drives method confidence."""

    STRUCTURED_FIELD = "structured_field"  # direct cell / json field
    API = "api"  # typed API response
    REGEX = "regex"  # pattern match over text
    HEURISTIC_SPAN = "heuristic_span"  # rule-based span extraction from prose
    LLM_SPAN = "llm_span"  # model-extracted span (must cite evidence)


@dataclass(frozen=True)
class Source:
    """Identifies a single source document/record and when it was ingested.

    ``ingested_at`` is an ISO-8601 string and is used (a) for deterministic
    recency tiebreaks during reconciliation and (b) as part of provenance.
    """

    type: SourceType
    id: str
    ingested_at: str

    def label(self) -> str:
        return f"{self.type.value}:{self.id}"


@dataclass(frozen=True)
class Claim:
    """An atomic, immutable assertion that one source makes about one field.

    Attributes
    ----------
    field_path:
        Canonical dotted path this claim targets, e.g. ``"full_name"``,
        ``"location.city"``, ``"emails"``, ``"skills"``. List fields carry one
        claim per element.
    value:
        The (typed) value asserted. After normalization this holds the
        canonical form; ``raw_value`` always keeps what we originally saw.
    source / method:
        Provenance: who said it and how we got it.
    evidence:
        The exact snippet/cell/span the value came from. For unstructured
        sources this is the anti-hallucination contract — no evidence, no claim.
    extractor_conf:
        0..1, how sure the *extractor* is about this specific value, before any
        source-trust weighting.
    raw_value:
        The pre-normalization value, retained for explainability.
    quarantined:
        True if normalization failed. Quarantined claims never win a field and
        never invent a value; they are kept for provenance/debugging only.
    quarantine_reason:
        Human-readable reason a claim was quarantined.
    """

    field_path: str
    value: Any
    source: Source
    method: Method
    evidence: str = ""
    extractor_conf: float = 1.0
    raw_value: Any = None
    quarantined: bool = False
    quarantine_reason: str = ""

    def with_normalized(
        self,
        value: Any,
        *,
        quarantined: bool = False,
        reason: str = "",
    ) -> "Claim":
        """Return a copy carrying a normalized value (claims are immutable)."""
        return Claim(
            field_path=self.field_path,
            value=value,
            source=self.source,
            method=self.method,
            evidence=self.evidence,
            extractor_conf=self.extractor_conf,
            raw_value=self.value if self.raw_value is None else self.raw_value,
            quarantined=quarantined,
            quarantine_reason=reason,
        )


@dataclass
class SourceError:
    """Captured failure from a single source. The run continues regardless."""

    source_label: str
    stage: str
    message: str


@dataclass
class ProvenanceEntry:
    """Flat provenance row that ends up in the canonical profile output."""

    field: str
    source: str
    method: str
    value: Any = None
    won: bool = True  # False rows record conflicting values we did NOT pick

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "source": self.source,
            "method": self.method,
            "value": self.value,
            "won": self.won,
        }


@dataclass
class CanonicalProfile:
    """The internal source of truth for one candidate.

    This is always *complete* and config-agnostic: it holds every field, the
    full provenance trail, per-field confidence, and the quarantined claims.
    The projection layer (``project.py``) reads from here; it never mutates it.
    """

    candidate_id: str | None = None
    full_name: str | None = None
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    location: dict[str, Any] = field(
        default_factory=lambda: {"city": None, "region": None, "country": None}
    )
    links: dict[str, Any] = field(
        default_factory=lambda: {
            "linkedin": None,
            "github": None,
            "portfolio": None,
            "other": [],
        }
    )
    headline: str | None = None
    years_experience: float | int | None = None
    skills: list[dict[str, Any]] = field(default_factory=list)
    experience: list[dict[str, Any]] = field(default_factory=list)
    education: list[dict[str, Any]] = field(default_factory=list)
    provenance: list[ProvenanceEntry] = field(default_factory=list)
    overall_confidence: float = 0.0

    # Bookkeeping, not part of the canonical schema but useful downstream.
    field_confidence: dict[str, float] = field(default_factory=dict)
    quarantined: list[Claim] = field(default_factory=list)
    errors: list[SourceError] = field(default_factory=list)

    def to_canonical_dict(self) -> dict[str, Any]:
        """The full canonical record as plain JSON-serializable data."""
        return {
            "candidate_id": self.candidate_id,
            "full_name": self.full_name,
            "emails": list(self.emails),
            "phones": list(self.phones),
            "location": dict(self.location),
            "links": dict(self.links),
            "headline": self.headline,
            "years_experience": self.years_experience,
            "skills": [dict(s) for s in self.skills],
            "experience": [dict(e) for e in self.experience],
            "education": [dict(e) for e in self.education],
            "provenance": [p.to_dict() for p in self.provenance],
            "overall_confidence": round(self.overall_confidence, 4),
        }
