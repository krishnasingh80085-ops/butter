"""Strategy bandit — pick the winning optimization strategy. Owner: agent C.

Multi-armed bandit over GEO strategies (Agent2UCB method): track per-strategy reward,
explore/exploit, and adapt as the field moves (competitor-aware). Reuse
butter.experiments verdicts as reward signals. stdlib-only (random + math).

CLI: butter bandit run|report [--json]
"""
from __future__ import annotations


def register(sub) -> None:
    pass
