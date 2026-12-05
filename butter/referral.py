"""AI referral tracking. Owner: agent D.

Classify server-log referrers and user-agents into AI referral sources (ChatGPT,
Perplexity, Copilot, Gemini, Claude, Grok, ...) with purpose, and generate a GA4
regex segment for AI traffic. Reuse `butter.data.load_crawlers()` for the source table.

CLI: `butter referral classify --log file` · `butter referral regex [--json]`
"""
from __future__ import annotations


def register(sub) -> None:
    pass
