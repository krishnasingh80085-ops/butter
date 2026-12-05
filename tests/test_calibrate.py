"""Tests for butter.calibrate — CI calibration harness."""
import pytest

from butter.calibrate import calibrate
from butter.measure import wilson_interval


def test_coverage_in_sane_range():
    res = calibrate(nominal=0.95, n_trials=200, seed=0, true_p=0.5)
    assert 0.85 <= res["empirical_coverage"] <= 1.0
    assert res["n_trials"] == 200
    assert res["nominal"] == 0.95


def test_default_is_calibrated():
    res = calibrate()
    assert isinstance(res["calibrated"], bool)
    assert res["calibrated"] is True


def test_ci_covers_truth_at_known_n():
    # true p = 0.5, n = 30 -> 15 successes; the Wilson interval must contain 0.5.
    lo, hi = wilson_interval(15, 30)
    assert lo <= 0.5 <= hi


def test_deterministic_given_seed():
    a = calibrate(seed=42)
    b = calibrate(seed=42)
    assert a["empirical_coverage"] == b["empirical_coverage"]


def test_invalid_nominal_raises():
    with pytest.raises(ValueError):
        calibrate(nominal=1.5)
    with pytest.raises(ValueError):
        calibrate(n_trials=0)
    with pytest.raises(ValueError):
        calibrate(n_per_trial=0)
