"""Directory-presence audit — 158 free platforms. Owner: agent C.

Data: `butter.data.load_platforms()` (name, url, category, authority, link_type,
effort, ai_access, indexable, sample_profile). For a brand domain, detect which
high-authority platforms already host a profile (via `sample_profile` if present,
otherwise a best-effort heuristic clearly labelled "heuristic"), and report the gaps
sorted by authority so the operator knows exactly where to get listed next.

CLI: `butter presence audit --domain d [--category c] [--top n] [--json]`
"""
from __future__ import annotations


def register(sub) -> None:
    pass
