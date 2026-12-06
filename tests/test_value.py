"""Tests for butter.value — commercial prompt value + weighted visibility."""
from butter.value import prompt_value, weighted_visibility


def test_commercial_scores_higher_than_informational():
    commercial = prompt_value("best CRM for startups")
    informational = prompt_value("what is a CRM")
    assert commercial > informational


def test_prompt_value_in_unit_interval():
    for text in ("best CRM for startups", "what is a CRM", "Salesforce vs HubSpot",
                 "cheapest CRM", "is HubSpot worth it", ""):
        v = prompt_value(text)
        assert 0.0 <= v <= 1.0


def test_weighted_visibility_prefers_high_value():
    wv = weighted_visibility(
        {"commercial": 0.8, "informational": 0.2},
        {"commercial": 0.9, "informational": 0.1},
    )
    assert wv["weighted_visibility"] > wv["unweighted_visibility"]


def test_weighted_visibility_empty():
    wv = weighted_visibility({}, {})
    assert wv["weighted_visibility"] == 0.0
    assert wv["n"] == 0


def test_weighted_visibility_accepts_lists():
    wv = weighted_visibility([1.0, 0.0], [0.5, 0.5])
    assert wv["weighted_visibility"] == 0.5
