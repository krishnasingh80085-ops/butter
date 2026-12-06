"""Adaptive sampling. Owner: agent A.
Allocate draws intelligently: stable query -> fewer, uncertain -> more, high-value ->
more, cheap provider -> exploratory, expensive -> targeted. Reuse measure.noise_floor.
CLI: butter sample plan [--json].
"""
from __future__ import annotations
def register(sub): pass
