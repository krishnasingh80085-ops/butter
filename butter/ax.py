"""Engine 04 — AX / technical discoverability. Owner: agent C.

Website crawl, robots.txt / sitemap / canonical analysis, structured-data audit,
agent-readability (llms.txt, agent metadata), AI crawler identification, and
first-party crawler-log analytics.

Reuse: GEOInflow's AI-crawler identification approach (MIT) — vendor a small
table of public crawler user-agents (GPTBot, OAI-SearchBot, ClaudeBot,
PerplexityBot, Google-Extended, GoogleOther, Applebot, ...). Never claim identity
from User-Agent alone; never assume every AI-associated UA is a training crawl.

CLI (register under `sub`):
    butter ax crawl|audit|agents|robots|sitemap|structured-data|crawler-logs|coverage|report
"""
from __future__ import annotations


def register(sub) -> None:
    pass
