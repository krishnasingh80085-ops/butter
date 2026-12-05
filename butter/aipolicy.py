"""AI access-policy generator. Owner: agent B.

Generate, for a brand's chosen AI stance, the correct robots.txt rules (per-crawler
disallow/allow, the `__usage_ai-training` group), a Content-Signal line, and RSL 1.0
headers. Stances: allow-search-only, block-training, allow-all, block-all. Reuse
`butter.data.load_crawlers()` for the full token list.

CLI: `butter aipolicy generate --stance <search-only|no-training|all|none> [--json]`
"""
from __future__ import annotations


def register(sub) -> None:
    pass
