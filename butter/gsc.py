"""GSC / Bing / GA4 integration. Owner: agent D.

Real adapters for Google Search Console, Bing Webmaster, and GA4 (search
performance, indexing, AI-referral traffic). Fixture-tested (recorded responses);
report 'blocked: no credentials' until OAuth/keys are present. Never fabricate live
data. Non-interactive.

CLI: butter gsc report|queries --domain d [--json]
"""
from __future__ import annotations


def register(sub) -> None:
    pass
