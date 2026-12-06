"""Tests for butter.sampling — adaptive per-prompt draw allocation."""
from butter.sampling import adaptive_plan, stability_scores


def test_sampling_allocates_more_draws_to_unstable():
    plan = adaptive_plan(
        ["stable prompt", "unstable prompt"],
        providers=[{"name": "cheap", "cost": 0.1}, {"name": "expensive", "cost": 0.9}],
        value_scores=[0.5, 0.5],
        stability=[0.0, 5.0],
    )
    by_prompt = {a["prompt"]: a["draws"] for a in plan["allocations"]}
    assert by_prompt["unstable prompt"] > by_prompt["stable prompt"]


def test_sampling_higher_value_gets_more_draws():
    plan = adaptive_plan(
        ["low", "high"],
        providers=[],
        value_scores=[0.1, 0.9],
        stability=[0.0, 0.0],
    )
    by_prompt = {a["prompt"]: a["draws"] for a in plan["allocations"]}
    assert by_prompt["high"] > by_prompt["low"]


def test_sampling_provider_roles():
    plan = adaptive_plan(
        ["a"],
        providers=[{"name": "cheap", "cost": 0.1}, {"name": "expensive", "cost": 0.9}],
    )
    assert plan["provider_roles"]["cheap"] == "exploratory"
    assert plan["provider_roles"]["expensive"] == "targeted"


def test_sampling_accepts_string_providers_and_empty():
    plan = adaptive_plan(["a"], providers=["p1"], value_scores=[0.5], stability=[0.0])
    assert plan["allocations"][0]["draws"] >= 1
    assert adaptive_plan([], providers=["p1"])["allocations"] == []


def test_stability_scores_uses_noise_floor():
    sds = stability_scores([[0.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    assert len(sds) == 2
    assert sds[0] == 0.0
    assert sds[1] > 0.0
