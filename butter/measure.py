"""Engine 05 — Measurement science (statistics). Owner: agent A.

Port the measurement methodology (Elementera paper + Limelit), stdlib-only:
- Wilson interval for proportions (visibility, recommendation share).
- Cluster bootstrap (resample queries, not draws) for SoV / position.
- Noise floor: variance across repeated baseline draws; grey out inside the band.
- Minimum-n gating ("insufficient data" below a threshold).
- Difference-in-differences and interrupted time-series for experiments.

Every metric carries its sample size n and a confidence interval. Never report a
bare point estimate; never present a single positive draw as an effect.

CLI (register under `sub`, an argparse subparsers action):
    butter measure run|baseline|compare|noise|confidence|report
"""
from __future__ import annotations


def register(sub) -> None:
    pass
