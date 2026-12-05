"""Engine 08 — Plugin architecture. Owner: agent D.

Discover and load external Butter plugin modules that each expose
`register(sub)` to add commands. Enables provider extensions and third-party
engines without touching the core.

CLI (register under `sub`):
    butter plugins list|install
"""
from __future__ import annotations


def register(sub) -> None:
    pass
