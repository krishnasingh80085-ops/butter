"""Tests for butter.genome — structured prompt dimensions (deterministic)."""
from butter.genome import genome

_ALL_KEYS = {
    "intent", "entities", "audience", "constraints", "location",
    "budget", "decision_stage", "comparison_axis", "use_case",
    "question_type",
}


def test_genome_extracts_intent_and_entities():
    g = genome("best CRM software for startups")
    assert g["intent"] == "commercial"
    assert "CRM" in g["entities"]
    assert g["audience"] == "startups"


def test_genome_has_all_dimensions():
    g = genome("how to grow a newsletter")
    assert _ALL_KEYS <= set(g)
    assert g["intent"] in ("informational", "commercial", "comparative", "navigational")
    assert isinstance(g["entities"], list)
    assert isinstance(g["constraints"], list)


def test_genome_comparative_detects_axis_and_entities():
    g = genome("HubSpot vs Salesforce for enterprise")
    assert g["intent"] == "comparative"
    assert g["comparison_axis"] == "HubSpot vs Salesforce"
    assert "HubSpot" in g["entities"]
    assert "Salesforce" in g["entities"]


def test_genome_budget_and_location():
    g = genome("cheapest CRM under $50 in canada")
    assert g["budget"] == "$50"
    assert g["location"] == "canada"
    assert "budget" in g["constraints"]


def test_genome_question_type():
    assert genome("what is a CRM")["question_type"] == "what"
    assert genome("best CRM for startups")["question_type"] == "best"
