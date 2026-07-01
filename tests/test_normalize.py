"""Normalizer unit tests — the 'never guess, never invent' contract."""

from candidate_transformer.normalize import (
    canonicalize_skill,
    normalize_country,
    normalize_email,
    normalize_month,
    normalize_phone,
    normalize_year,
)


def test_phone_e164_with_region_hint():
    res = normalize_phone("(415) 626 0132", region="US")
    assert res.ok and res.value == "+14156260132"


def test_phone_already_international():
    res = normalize_phone("+44 20 7183 8750")
    assert res.ok and res.value.startswith("+44")


def test_phone_garbage_is_rejected_not_guessed():
    for bad in ["N/A", "", "tbd", "12"]:
        assert normalize_phone(bad).ok is False


def test_date_present_means_ongoing_null():
    assert normalize_month("Present").value is None
    assert normalize_month("current").value is None


def test_date_year_only_is_coarsened_not_fabricated():
    res = normalize_month("2019")
    assert res.ok and res.value == "2019"  # not "2019-01"


def test_date_month_formats():
    assert normalize_month("Jun 2016").value == "2016-06"
    assert normalize_month("2016-06").value == "2016-06"
    assert normalize_month("06/2016").value == "2016-06"


def test_date_garbage_rejected():
    assert normalize_month("sometime 2019").ok is False
    assert normalize_month("not a date").ok is False


def test_year_extraction_and_range():
    assert normalize_year("Class of 2009").value == 2009
    assert normalize_year("1500").ok is False


def test_country_aliases_and_iso():
    assert normalize_country("USA").value == "US"
    assert normalize_country("United States").value == "US"
    assert normalize_country("uk").value == "GB"
    assert normalize_country("DE").value == "DE"


def test_country_unknown_rejected():
    assert normalize_country("Atlantis").ok is False


def test_email_lowercased_and_validated():
    assert normalize_email("Ada@Analytical.IO").value == "ada@analytical.io"
    assert normalize_email("not-an-email").ok is False


def test_skill_aliases_canonicalize():
    assert canonicalize_skill("JS").value == "JavaScript"
    assert canonicalize_skill("node").value == "Node.js"
    assert canonicalize_skill("reactjs").value == "React"


def test_unknown_skill_kept_not_dropped():
    res = canonicalize_skill("Quantum Widgets")
    assert res.ok and res.reason == "unknown" and res.value == "Quantum Widgets"
