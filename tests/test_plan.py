"""Tests for butter.plan — sample-size planner."""
import pytest

from butter.plan import COST_PER_RUN, sample_size


def test_default_outputs_are_positive_ints():
    plan = sample_size()
    for key in ("required_prompts", "draws_per_prompt", "occasions", "total_runs"):
        v = plan[key]
        assert isinstance(v, int), f"{key} is not an int: {v!r}"
        assert v > 0, f"{key} is not positive: {v}"
    assert plan["estimated_cost"] > 0
    assert plan["estimated_cost"] == round(plan["total_runs"] * COST_PER_RUN, 4)


def test_larger_margin_fewer_prompts():
    narrow = sample_size(margin=0.05)
    wide = sample_size(margin=0.10)
    assert wide["required_prompts"] < narrow["required_prompts"]


def test_larger_confidence_more_prompts():
    lo = sample_size(confidence=0.90)
    hi = sample_size(confidence=0.95)
    assert hi["required_prompts"] > lo["required_prompts"]


def test_within_var_inflates_prompts():
    base = sample_size()
    noisy = sample_size(within_var=0.5)
    assert noisy["required_prompts"] > base["required_prompts"]


def test_between_var_inflates_prompts():
    base = sample_size()
    clustered = sample_size(between_var=0.5)
    assert clustered["required_prompts"] > base["required_prompts"]


def test_draws_floor_at_two():
    plan = sample_size(draws=1)
    assert plan["draws_per_prompt"] == 2


def test_total_runs_is_prompts_times_draws_times_occasions():
    plan = sample_size()
    assert plan["total_runs"] == (
        plan["required_prompts"] * plan["draws_per_prompt"] * plan["occasions"]
    )


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        sample_size(confidence=1.5)
    with pytest.raises(ValueError):
        sample_size(margin=0.0)
    with pytest.raises(ValueError):
        sample_size(base_rate=1.2)
    with pytest.raises(ValueError):
        sample_size(within_var=1.0)
    with pytest.raises(ValueError):
        sample_size(between_var=-0.1)
