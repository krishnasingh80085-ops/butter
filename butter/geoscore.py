"""Decomposable GEO score. Owner: agent A.

A reference-likelihood score over explicit components — crawl access, authority,
query fit, indexability, link value — mirroring the awesome-geo scoring model.
NEVER emit a single opaque 0-100: always print the component scores so the number
is auditable. Reuse `butter.data.load_crawlers`, `butter.data.load_platforms`,
`butter.crawl` and `butter.ax` signals.

CLI: `butter score --domain d [--json]` -> components + total.
"""
from __future__ import annotations


def register(sub) -> None:
    pass
