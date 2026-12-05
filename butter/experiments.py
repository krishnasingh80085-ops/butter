"""Engine 05 — Experiments. Owner: agent A.

Pre-registered controlled experiments. Verdicts are one of:
supported | inconclusive | no_effect | harmful — never "caused" without a
baseline + control. Implements DiD / ITS and a placebo test on an unaffected
metric.

CLI (register under `sub`):
    butter experiment create|list|inspect|run|evaluate|report
"""
from __future__ import annotations


def register(sub) -> None:
    pass
