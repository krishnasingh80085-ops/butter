"""Calibration harness — prove the CIs are honest. Owner: agent A.

Push synthetic datasets with a known true mention rate through the metric pipeline
and check empirical coverage: does the CI cover the truth at the nominal rate?
Reuse butter.measure (wilson_interval, bootstrap_ci, noise_floor). Turns "we have
confidence intervals" into "our intervals are calibrated" (HELM-style).

CLI: butter calibrate run [--n-trials 200] [--nominal .95] [--json]
"""
from __future__ import annotations


def register(sub) -> None:
    pass
