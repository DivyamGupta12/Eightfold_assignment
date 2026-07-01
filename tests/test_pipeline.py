"""End-to-end pipeline tests over the bundled sample inputs.

These act as a lightweight gold-profile comparison and cover the headline edge
cases: deterministic output, cross-source merge without a shared id, garbage
phone quarantine, high-trust conflict bookkeeping, and robustness to a broken
source file.
"""

import os

import pytest

from candidate_transformer.config import load_config
from candidate_transformer.models import SourceType
from candidate_transformer.pipeline import SourceInput, run_pipeline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "data", "sample")


def _inputs():
    return [
        SourceInput(SourceType.RECRUITER_CSV, os.path.join(SAMPLE, "recruiter.csv")),
        SourceInput(SourceType.LINKEDIN, os.path.join(SAMPLE, "linkedin")),
        SourceInput(SourceType.RECRUITER_NOTES, os.path.join(SAMPLE, "notes")),
    ]


@pytest.fixture
def result():
    return run_pipeline(_inputs(), load_config(None))


def _by_name(result):
    return {c.profile.full_name: c.profile for c in result.candidates}


def test_runs_and_drops_garbage_row(result):
    names = _by_name(result)
    assert "Ada Lovelace" in names
    assert "Alan Turing" in names
    assert "Grace Hopper" in names
    # C777 row had no usable data -> dropped, recorded as a note.
    assert any("dropped" in e.message for e in result.source_errors)


def test_broken_source_does_not_crash(result):
    assert any("bad json" in e.message for e in result.source_errors)


def test_determinism():
    a = run_pipeline(_inputs(), load_config(None))
    b = run_pipeline(_inputs(), load_config(None))
    assert [c.output for c in a.candidates] == [c.output for c in b.candidates]


def test_phone_normalized_and_garbage_quarantined(result):
    alan = _by_name(result)["Alan Turing"]
    # CSV phone was "N/A" (garbage); the valid UK phone from notes wins.
    assert alan.phones == ["+442071838750"]
    assert any(q.field_path == "phones" for q in alan.quarantined)


def test_cross_source_merge_without_candidate_id(result):
    grace = _by_name(result)["Grace Hopper"]
    # LinkedIn (no id) + notes merged via shared email/name.
    sources = {p.source.split(":")[0] for p in grace.provenance}
    assert "linkedin" in sources and "recruiter_notes" in sources


def test_high_trust_conflict_recorded_and_penalized(result):
    ada = _by_name(result)["Ada Lovelace"]
    headline_rows = [p for p in ada.provenance if p.field == "headline"]
    winners = [p for p in headline_rows if p.won]
    losers = [p for p in headline_rows if not p.won]
    assert len(winners) == 1 and losers, "conflicting headline must be recorded"
    # Contested field should not be at full confidence.
    assert ada.field_confidence.get("headline", 1.0) < 0.9


def test_skills_canonicalized_and_deduped(result):
    ada = _by_name(result)["Ada Lovelace"]
    names = {s["name"] for s in ada.skills}
    assert "JavaScript" in names  # "JS" canonicalized
    assert "Node.js" in names     # "node" canonicalized
    # "React" and "reactjs" collapse to one entry.
    assert sum(1 for s in ada.skills if s["name"] == "React") == 1


def test_malformed_date_degrades_to_null(result):
    grace = _by_name(result)["Grace Hopper"]
    navy = [e for e in grace.experience if e["company"] == "US Navy"][0]
    assert navy["start"] is None  # "sometime 2019" rejected, not invented
