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


def register(sub) -> None:
    pass
