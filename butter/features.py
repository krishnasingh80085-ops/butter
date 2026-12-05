"""FeatGEO structural features — optimize citable structure. Owner: agent C.

Score a page's document-level structural features that drive citation (tables, lists,
answer-first framing, quote-worthy stat blocks, heading hierarchy) per FeatGEO
(ACL 2026) and the structural-features paper (+17.3% citation). Reuse butter.crawl
for page fetching and butter.seen for structure signals.

CLI: butter featurize audit --domain d [--json]
"""
from __future__ import annotations


def register(sub) -> None:
    pass
