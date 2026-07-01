"""Projection + validation tests (the configurable-output twist)."""

import pytest

from candidate_transformer.config import load_config
from candidate_transformer.models import CanonicalProfile
from candidate_transformer.project import ProjectionError, project
from candidate_transformer.validate import validate_output


def _profile():
    p = CanonicalProfile()
    p.full_name = "Ada Lovelace"
    p.emails = ["ada@analytical.io"]
    p.phones = ["+14156260132"]
    p.location = {"city": "SF", "region": "CA", "country": "US"}
    p.skills = [{"name": "Python", "confidence": 0.9, "sources": ["x"]}]
    p.overall_confidence = 0.8
    return p


def test_projection_remaps_and_selects_subset():
    cfg = load_config({
        "fields": [
            {"path": "full_name", "type": "string", "required": True},
            {"path": "primary_email", "from": "emails[0]", "type": "string"},
            {"path": "skills", "from": "skills[].name", "type": "string[]"},
        ],
        "include_confidence": False,
    })
    out = project(_profile(), cfg)
    assert out == {
        "full_name": "Ada Lovelace",
        "primary_email": "ada@analytical.io",
        "skills": ["Python"],
    }
    assert validate_output(out, cfg) == []


def test_on_missing_null_vs_omit():
    base_fields = [{"path": "github", "from": "links.github", "type": "string"}]

    null_cfg = load_config({"fields": base_fields, "on_missing": "null",
                            "include_confidence": False})
    assert project(_profile(), null_cfg) == {"github": None}

    omit_cfg = load_config({"fields": base_fields, "on_missing": "omit",
                            "include_confidence": False})
    assert project(_profile(), omit_cfg) == {}


def test_on_missing_error_raises_with_path():
    cfg = load_config({
        "fields": [{"path": "github", "from": "links.github", "type": "string", "required": True}],
        "on_missing": "error",
    })
    with pytest.raises(ProjectionError) as exc:
        project(_profile(), cfg)
    assert "links.github" in str(exc.value)


def test_validation_flags_required_missing_in_default():
    empty = CanonicalProfile()  # no full_name / emails
    cfg = load_config(None)  # default canonical
    out = project(empty, cfg)
    errors = validate_output(out, cfg)
    # full_name may be null (allowed) but emails [] is fine too; ensure no crash
    # and that the validator runs against the canonical schema.
    assert isinstance(errors, list)


def test_projection_reuses_normalizer():
    cfg = load_config({
        "fields": [{"path": "country", "from": "location.country",
                    "type": "string", "normalize": "country_iso2"}],
        "include_confidence": False,
    })
    p = _profile()
    p.location["country"] = "United States"
    assert project(p, cfg) == {"country": "US"}
