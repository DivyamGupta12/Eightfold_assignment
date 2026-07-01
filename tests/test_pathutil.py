"""Path resolver tests (used by the projection layer)."""

from candidate_transformer.pathutil import resolve_path

DOC = {
    "emails": ["a@x.io", "b@x.io"],
    "location": {"country": "US"},
    "skills": [{"name": "Python"}, {"name": "Go"}],
    "empty": [],
}


def test_index_path():
    assert resolve_path(DOC, "emails[0]") == (True, "a@x.io")


def test_nested_path():
    assert resolve_path(DOC, "location.country") == (True, "US")


def test_wildcard_collects_subfield():
    found, val = resolve_path(DOC, "skills[].name")
    assert found and val == ["Python", "Go"]


def test_missing_key_returns_not_found():
    assert resolve_path(DOC, "phones[0]") == (False, None)


def test_index_out_of_range():
    assert resolve_path(DOC, "emails[5]") == (False, None)
