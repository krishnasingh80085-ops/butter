"""Calibration harness — prove the CIs are honest. Owner: agent A.

Push synthetic datasets with a known true mention rate through the metric pipeline
and check empirical coverage: does the CI cover the truth at the nominal rate?
Reuse butter.measure (wilson_interval, bootstrap_ci, noise_floor). Turns "we have
confidence intervals" into "our intervals are calibrated" (HELM-style).

CLI: butter calibrate run [--n-trials 200] [--nominal .95] [--json]
"""
from __future__ import annotations

import json
import random
import statistics

from .measure import wilson_interval

# Empirical coverage within this many points of nominal counts as "calibrated".
CALIBRATION_TOLERANCE = 0.05

# Default true mention rate the harness draws from (Bernoulli p).
DEFAULT_TRUE_P = 0.5


def _z_for_nominal(nominal: float) -> float:
    """Two-sided standard-normal quantile for a nominal confidence (0.95 -> ~1.96)."""
    alpha = 1.0 - nominal
    return statistics.NormalDist().inv_cdf(1.0 - alpha / 2.0)


def calibrate(nominal: float = 0.95, n_trials: int = 200, seed: int = 0,
              n_per_trial: int = 30, true_p: float = DEFAULT_TRUE_P) -> dict:
    """Run the coverage calibration harness.

    For each of ``n_trials``: draw ``n_per_trial`` Bernoulli samples from a known
    true rate ``true_p`` (seeded RNG), build the Wilson interval at ``nominal``
    confidence, and check whether ``true_p`` falls inside. ``empirical_coverage``
    is the fraction of trials covered; ``calibrated`` is True when it lands within
    ``CALIBRATION_TOLERANCE`` (a few percent) of nominal.

    A well-calibrated 95% interval covers the truth ~95% of the time. If
    ``empirical_coverage`` is far below nominal, the CIs are over-confident.
    """
    if not 0.0 < nominal < 1.0:
        raise ValueError(f"nominal must be in (0, 1), got {nominal}")
    if int(n_trials) <= 0:
        raise ValueError("n_trials must be positive")
    if int(n_per_trial) <= 0:
        raise ValueError("n_per_trial must be positive")
    if not 0.0 <= true_p <= 1.0:
        raise ValueError(f"true_p must be in [0, 1], got {true_p}")

    z = _z_for_nominal(nominal)
    rng = random.Random(seed)

    covered = 0
    for _ in range(n_trials):
        successes = sum(1 for _ in range(n_per_trial) if rng.random() < true_p)
        lo, hi = wilson_interval(successes, n_per_trial, z)
        if lo <= true_p <= hi:
            covered += 1

    empirical = covered / n_trials
    calibrated = abs(empirical - nominal) <= CALIBRATION_TOLERANCE

    return {
        "nominal": nominal,
        "empirical_coverage": empirical,
        "n_trials": n_trials,
        "calibrated": calibrated,
        # ---- auditable components ----
        "true_p": true_p,
        "n_per_trial": n_per_trial,
        "seed": seed,
        "z": z,
    }


def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps(payload, indent=2))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_run(args) -> int:
    try:
        res = calibrate(nominal=args.nominal, n_trials=args.n_trials,
                        seed=args.seed, n_per_trial=args.n_per_trial,
                        true_p=args.true_p)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    _emit({
        **res,
        "_lines": [
            f"nominal:    {res['nominal'] * 100:.0f}%",
            f"coverage:   {res['empirical_coverage'] * 100:.1f}% "
            f"({res['n_trials']} trials, true p={res['true_p']}, n={res['n_per_trial']})",
            f"calibrated: {'yes' if res['calibrated'] else 'no'} "
            f"(within {CALIBRATION_TOLERANCE:.0%} of nominal)",
        ],
    }, args)
    return 0


def register(sub) -> None:
    p = sub.add_parser("calibrate", help="prove the CIs are honest (coverage calibration)")
    sp = p.add_subparsers(dest="sub", metavar="SUB")

    r = sp.add_parser("run", help="run the calibration harness")
    r.add_argument("--n-trials", type=int, default=200)
    r.add_argument("--nominal", type=float, default=0.95)
    r.add_argument("--n-per-trial", type=int, default=30)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--true-p", type=float, default=DEFAULT_TRUE_P)
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_run)
