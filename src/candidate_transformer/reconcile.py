"""Reconciliation: derive one CanonicalProfile from a cluster of claims.

This is where the merge / conflict-resolution policy lives.

* **Scalar fields** pick a single winner via a deterministic tiebreak:
  ``claim_score`` -> recency (ingested_at) -> stable value hash. Losing values
  from other sources are recorded in provenance (``won=False``) so a conflict is
  always visible, never hidden.
* **List fields** (emails, phones, skills, experience, education) are
  dedup + union, not single-winner.

Determinism: every ordering has a final stable tiebreak, so identical inputs
always produce identical output.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict

from .confidence import claim_score, field_confidence, overall_confidence
from .models import CanonicalProfile, Claim, ProvenanceEntry

SCALAR_FIELDS = [
    "candidate_id",
    "full_name",
    "headline",
    "years_experience",
    "location.city",
    "location.region",
    "location.country",
    "links.linkedin",
    "links.github",
    "links.portfolio",
]


def _stable_hash(value) -> str:
    return hashlib.sha1(repr(value).encode("utf-8")).hexdigest()


def _sort_key(c: Claim):
    # Higher score first, newer first, then stable hash for determinism.
    return (-claim_score(c), _neg_str(c.source.ingested_at), _stable_hash(c.value))


def _neg_str(s: str) -> str:
    # Invert a string for descending sort by mapping chars to their complement.
    return "".join(chr(0x10FFFF - ord(ch)) for ch in s)


def _canonical_field(field_path: str) -> str:
    if field_path.startswith("location."):
        return "location"
    if field_path.startswith("links."):
        return "links"
    return field_path


def reconcile(claims: list[Claim]) -> CanonicalProfile:
    profile = CanonicalProfile()
    by_field: dict[str, list[Claim]] = defaultdict(list)
    for c in claims:
        by_field[c.field_path].append(c)

    # Track quarantined claims for transparency.
    profile.quarantined = [c for c in claims if c.quarantined]

    subfield_conf: dict[str, list[float]] = defaultdict(list)

    # ---- Scalar fields -------------------------------------------------
    for fp in SCALAR_FIELDS:
        contenders = [c for c in by_field.get(fp, []) if not c.quarantined and c.value is not None]
        if not contenders:
            continue
        contenders.sort(key=_sort_key)
        winner = contenders[0]
        conf = field_confidence(winner, contenders)

        _set_scalar(profile, fp, winner.value)
        _add_provenance(profile, fp, winner, contenders)
        subfield_conf[_canonical_field(fp)].append(conf)

    # ---- List fields ---------------------------------------------------
    _reconcile_simple_list(profile, by_field.get("emails", []), "emails", subfield_conf)
    _reconcile_simple_list(profile, by_field.get("phones", []), "phones", subfield_conf)
    _reconcile_skills(profile, by_field.get("skills", []), subfield_conf)
    _reconcile_experience(profile, by_field.get("experience", []), subfield_conf)
    _reconcile_education(profile, by_field.get("education", []), subfield_conf)

    # ---- Confidence rollups -------------------------------------------
    for canon, confs in subfield_conf.items():
        profile.field_confidence[canon] = round(sum(confs) / len(confs), 4)
    profile.overall_confidence = overall_confidence(profile.field_confidence)

    return profile


def _set_scalar(profile: CanonicalProfile, field_path: str, value) -> None:
    if field_path == "candidate_id":
        profile.candidate_id = value
    elif field_path == "full_name":
        profile.full_name = value
    elif field_path == "headline":
        profile.headline = value
    elif field_path == "years_experience":
        profile.years_experience = value
    elif field_path.startswith("location."):
        profile.location[field_path.split(".", 1)[1]] = value
    elif field_path.startswith("links."):
        profile.links[field_path.split(".", 1)[1]] = value


def _add_provenance(profile: CanonicalProfile, field_path: str, winner: Claim, contenders: list[Claim]) -> None:
    profile.provenance.append(
        ProvenanceEntry(field=field_path, source=winner.source.label(),
                        method=winner.method.value, value=winner.value, won=True)
    )
    # Record distinct losing values (conflicts) once each.
    seen = {winner.value}
    for c in contenders[1:]:
        if c.value not in seen:
            seen.add(c.value)
            profile.provenance.append(
                ProvenanceEntry(field=field_path, source=c.source.label(),
                                method=c.method.value, value=c.value, won=False)
            )


def _reconcile_simple_list(profile, claims, field_name, subfield_conf) -> None:
    """Dedup + union of scalar list values (emails/phones), order-stable."""
    valid = [c for c in claims if not c.quarantined and c.value]
    seen = {}
    for c in sorted(valid, key=_sort_key):
        if c.value not in seen:
            seen[c.value] = c
            profile.provenance.append(
                ProvenanceEntry(field=field_name, source=c.source.label(),
                                method=c.method.value, value=c.value, won=True)
            )
    values = list(seen.keys())
    setattr(profile, field_name, values)
    if values:
        confs = [claim_score(c) for c in seen.values()]
        subfield_conf[field_name].append(sum(confs) / len(confs))


def _reconcile_skills(profile, claims, subfield_conf) -> None:
    valid = [c for c in claims if not c.quarantined and c.value]
    by_name: dict[str, list[Claim]] = defaultdict(list)
    for c in valid:
        by_name[c.value].append(c)

    skills = []
    confs = []
    for name in sorted(by_name):
        cs = by_name[name]
        sources = sorted({c.source.label() for c in cs})
        # Confidence rises with independent corroboration.
        best = max(claim_score(c) for c in cs)
        boost = min(0.1, 0.05 * (len(sources) - 1))
        conf = round(min(1.0, best + boost), 4)
        skills.append({"name": name, "confidence": conf, "sources": sources})
        confs.append(conf)
        for c in cs:
            profile.provenance.append(
                ProvenanceEntry(field="skills", source=c.source.label(),
                                method=c.method.value, value=name, won=True)
            )
    profile.skills = skills
    if confs:
        subfield_conf["skills"].append(sum(confs) / len(confs))


def _enrich(cur: dict, entry: dict) -> None:
    """Fill missing fields of ``cur`` from ``entry``; keep the richest summary."""
    for k, v in entry.items():
        if not cur.get(k) and v:
            cur[k] = v
    if entry.get("summary") and len(str(entry["summary"])) > len(str(cur.get("summary") or "")):
        cur["summary"] = entry["summary"]


def _reconcile_experience(profile, claims, subfield_conf) -> None:
    """Merge experience entries.

    Two entries unify when they share a company and a start date. An entry with
    *no* start date is folded into the same-company dated entry (the latest one)
    rather than kept as a phantom duplicate. Only when a company has no dated
    entry at all do undated entries collapse into a single one.
    """
    valid = [c for c in claims if not c.quarantined and isinstance(c.value, dict)]

    # Group claims by normalized company.
    by_company: dict[str, list[Claim]] = defaultdict(list)
    for c in sorted(valid, key=_sort_key):
        entry = c.value
        if not (entry.get("company") or entry.get("title")):
            continue
        by_company[(entry.get("company") or "").strip().lower()].append(c)

    entries: list[dict] = []
    prov: list[Claim] = []
    for _company, cs in by_company.items():
        dated: dict[str, dict] = {}        # start -> merged entry
        dated_src: dict[str, Claim] = {}
        undated: list[Claim] = []
        for c in cs:
            start = c.value.get("start")
            if start:
                if start not in dated:
                    dated[start] = dict(c.value)
                    dated_src[start] = c
                else:
                    _enrich(dated[start], c.value)
            else:
                undated.append(c)

        if dated:
            latest = max(dated)  # YYYY-MM strings sort chronologically
            for c in undated:
                _enrich(dated[latest], c.value)
            for start in dated:
                entries.append(dated[start])
                prov.append(dated_src[start])
        elif undated:
            merged = dict(undated[0].value)
            for c in undated[1:]:
                _enrich(merged, c.value)
            entries.append(merged)
            prov.append(undated[0])

    profile.experience = entries
    for c in prov:
        profile.provenance.append(
            ProvenanceEntry(field="experience", source=c.source.label(),
                            method=c.method.value, value=c.value.get("company"), won=True)
        )
    if prov:
        confs = [claim_score(c) for c in prov]
        subfield_conf["experience"].append(sum(confs) / len(confs))


def _reconcile_education(profile, claims, subfield_conf) -> None:
    valid = [c for c in claims if not c.quarantined and isinstance(c.value, dict)]
    merged: dict[tuple, dict] = {}
    prov_sources: dict[tuple, Claim] = {}
    for c in sorted(valid, key=_sort_key):
        entry = c.value
        if not (entry.get("institution") or entry.get("degree")):
            continue
        key = ((entry.get("institution") or "").lower(), (entry.get("degree") or "").lower())
        if key not in merged:
            merged[key] = dict(entry)
            prov_sources[key] = c
        else:
            cur = merged[key]
            for k, v in entry.items():
                if not cur.get(k) and v:
                    cur[k] = v

    profile.education = [merged[k] for k in merged]
    for key, c in prov_sources.items():
        profile.provenance.append(
            ProvenanceEntry(field="education", source=c.source.label(),
                            method=c.method.value,
                            value=merged[key].get("institution"), won=True)
        )
    if valid:
        confs = [claim_score(c) for c in prov_sources.values()]
        subfield_conf["education"].append(sum(confs) / len(confs) if confs else 0.0)
