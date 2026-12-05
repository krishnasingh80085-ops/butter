"""llms.txt v2 + llms-full.txt generator / validator. Owner: agent C.

Generate an llms.txt (v2 proposal: rel="alternate" / rel="describedby" link relations,
path-scoped files) plus llms-full.txt from crawled pages; validate an existing llms.txt
(sections, link integrity, path-scoping). Reuse `butter.crawl` for page discovery.
Position llms.txt as hygiene, never as a discovery lever (the evidence says ~97% get
no requests) — but ship the generator because it's cheap and expected.

CLI: `butter llmstxt generate --domain d` · `butter llmstxt validate --url u [--json]`
"""
from __future__ import annotations


def register(sub) -> None:
    pass
