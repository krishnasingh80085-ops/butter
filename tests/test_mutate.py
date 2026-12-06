"""Tests for butter.mutate — semantic variants + robustness score."""
from butter.mutate import mutate, robustness


def test_mutate_produces_at_least_six_variants_including_comparison():
    variants = mutate("best CRM for startups")
    assert len(variants) >= 6
    assert any(" vs " in v for v in variants)
    assert any("worth it" in v for v in variants)


def test_mutate_variants_are_distinct():
    variants = mutate("best CRM for startups")
    assert len(variants) == len(set(v.lower() for v in variants))


def test_mutate_uses_competitor_when_given():
    variants = mutate("best CRM for startups", competitors=["Salesforce"])
    assert any("Salesforce" in v for v in variants)


def test_robustness_ranges_0_to_1():
    results = [
        {"variant": "best X", "mentioned": True, "recommended": True, "cited": True},
        {"variant": "X vs Y", "mentioned": True, "recommended": False, "cited": False},
        {"variant": "cheapest X", "mentioned": False, "recommended": False, "cited": False},
    ]
    r = robustness(results)
    assert 0.0 <= r["robustness"] <= 1.0
    assert r["mention_rate"] == round(2 / 3, 4)
    assert r["citation_rate"] == round(1 / 3, 4)
    assert r["recommendation_rate"] == round(1 / 3, 4)


def test_robustness_empty_is_zero():
    r = robustness([])
    assert r["robustness"] == 0.0
    assert r["n"] == 0
