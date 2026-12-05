"""Sample-size planner — how many draws do you actually need? Owner: agent A.

Given a confidence level, margin of error, expected between-question variance and
within-question variance, compute prompts x draws x occasions (and cost) required to
detect a visibility change. This is the measurement-science moat made usable — it
accounts for the two variances that kill naive math (one prompt mentions you 60%,
another 20%; and LLM stochasticity across runs). Reuse butter.measure.wilson_interval
and butter.measure.bootstrap_ci.

CLI: butter plan sample --confidence .95 --margin .05 [--base-rate .5] [--json]
"""
from __future__ import annotations

import json
import math
import statistics

# Cost of a single LLM run, in USD. An assumption, not a measurement.
COST_PER_RUN = 0.01

# Fewer than this many draws per prompt cannot expose within-question variance.
MIN_DRAWS_PER_PROMPT = 2

# One temporal snapshot; >1 occasions means re-measuring over time.
DEFAULT_OCCASIONS = 1


def _z_for_confidence(confidence: float) -> float:
    """Two-sided standard-normal quantile for a confidence level (0.95 -> ~1.96)."""
    alpha = 1.0 - confidence
    return statistics.NormalDist().inv_cdf(1.0 - alpha / 2.0)


def sample_size(
    confidence: float = 0.95,
    margin: float = 0.05,
    base_rate: float = 0.5,
    between_var: float | None = None,
    within_var: float | None = None,
    draws: int = 2,
) -> dict:
    """How many prompts x draws x occasions do you need to measure visibility?

    Formulas (every component is returned in the dict so the number is auditable):

        alpha           = 1 - confidence
        z               = NormalDist().inv_cdf(1 - alpha/2)        (two-sided quantile)
        n_base          = z^2 * p * (1 - p) / margin^2             (normal approximation
                                                                    for a proportion)
        n_within        = n_base / (1 - within_var)                (LLM stochasticity: each draw
                                                                    carries (1 - within_var) of an
                                                                    independent draw's information,
                                                                    so we need more of them)
        deff            = 1 + (draws_per_prompt - 1) * between_var (cluster design effect: draws of
                                                                    the same prompt are correlated,
                                                                    the prompt is the independent unit)
        n_required      = n_within * deff                          (effective independent draws)
        required_prompts = ceil(n_required / draws_per_prompt / occasions)
        total_runs       = required_prompts * draws_per_prompt * occasions
        estimated_cost   = total_runs * COST_PER_RUN               (COST_PER_RUN = $0.01, assumption)

    ``between_var`` is the intra-question correlation (rho); ``within_var`` is the
    LLM stochasticity fraction. Both live in ``[0, 1)`` and default to 0 (no
    inflation). ``draws`` is floored at ``MIN_DRAWS_PER_PROMPT`` (2) so
    within-question variance is always observable.
    """
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")
    if not 0.0 < margin < 1.0:
        raise ValueError(f"margin must be in (0, 1), got {margin}")
    if not 0.0 <= base_rate <= 1.0:
        raise ValueError(f"base_rate must be in [0, 1], got {base_rate}")
    if within_var is not None and not 0.0 <= within_var < 1.0:
        raise ValueError(f"within_var must be in [0, 1), got {within_var}")
    if between_var is not None and not 0.0 <= between_var < 1.0:
        raise ValueError(f"between_var must be in [0, 1), got {between_var}")

    draws_per_prompt = max(int(draws), MIN_DRAWS_PER_PROMPT)
    occasions = DEFAULT_OCCASIONS

    z = _z_for_confidence(confidence)
    n_base = z * z * base_rate * (1.0 - base_rate) / (margin * margin)

    within = within_var if within_var is not None else 0.0
    n_within = n_base / (1.0 - within)

    rho = between_var if between_var is not None else 0.0
    deff = 1.0 + (draws_per_prompt - 1) * rho

    n_required = n_within * deff

    required_prompts = max(1, math.ceil(n_required / draws_per_prompt / occasions))
    total_runs = required_prompts * draws_per_prompt * occasions

    return {
        "required_prompts": required_prompts,
        "draws_per_prompt": draws_per_prompt,
        "occasions": occasions,
        "total_runs": total_runs,
        "estimated_cost": round(total_runs * COST_PER_RUN, 4),
        # ---- auditable components ----
        "confidence": confidence,
        "margin": margin,
        "base_rate": base_rate,
        "alpha": 1.0 - confidence,
        "z": z,
        "n_base": n_base,
        "within_var": within,
        "n_within": n_within,
        "between_var": rho,
        "design_effect": deff,
        "n_required": n_required,
        "cost_per_run": COST_PER_RUN,
    }


def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps(payload, indent=2))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_sample(args) -> int:
    try:
        plan = sample_size(
            confidence=args.confidence,
            margin=args.margin,
            base_rate=args.base_rate,
            between_var=args.between_var,
            within_var=args.within_var,
            draws=args.draws,
        )
    except ValueError as e:
        print(f"error: {e}")
        return 1
    _emit({
        **plan,
        "_lines": [
            f"prompts:       {plan['required_prompts']}",
            f"draws/prompt:  {plan['draws_per_prompt']}",
            f"occasions:     {plan['occasions']}",
            f"total runs:    {plan['total_runs']}",
            f"est. cost:     ${plan['estimated_cost']:.2f}  (assumes ${COST_PER_RUN:.2f}/run)",
        ],
    }, args)
    return 0


def register(sub) -> None:
    p = sub.add_parser("plan", help="sample-size planning: how many draws do you need?")
    sp = p.add_subparsers(dest="sub", metavar="SUB")

    s = sp.add_parser("sample", help="compute prompts x draws x occasions x cost")
    s.add_argument("--confidence", type=float, default=0.95,
                   help="target confidence level (default: 0.95)")
    s.add_argument("--margin", type=float, default=0.05,
                   help="margin of error (default: 0.05)")
    s.add_argument("--base-rate", type=float, default=0.5,
                   help="expected visibility base rate (default: 0.5)")
    s.add_argument("--within-var", type=float, default=None,
                   help="within-question LLM stochasticity in [0,1)")
    s.add_argument("--between-var", type=float, default=None,
                   help="between-question correlation (rho) in [0,1)")
    s.add_argument("--draws", type=int, default=2,
                   help="draws per prompt per occasion (min 2)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_sample)
