"""Community query mining — real buyer questions. Owner: agent D.

Pull real buyer questions from Reddit / Quora / forums to build the query corpus
from actual demand (not templates). Reuse butter.research.classify_intent for intent
tagging. Best-effort fetches (public JSON endpoints where available); label results
with provenance. stdlib-only.

CLI: butter community mine --topic x [--json]
"""
from __future__ import annotations


def register(sub) -> None:
    pass
