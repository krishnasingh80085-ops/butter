"""Crawler access report — 25 AI crawlers / 12 operators. Owner: agent B.

Data: `butter.data.load_crawlers()` (ua, company, group, purpose, docsUrl, robotsOnly).
For a domain, fetch `/robots.txt`, resolve allow/block per crawler token (longest-match
wins), group by purpose (search/training/user/other), and print a matrix of what each
crawler can and cannot read. Never claim identity from UA alone — label every result
as "from robots.txt". This is the "which AI can read your site" first question.

CLI: `butter crawlers report --domain d [--json]`
"""
from __future__ import annotations


def register(sub) -> None:
    pass
