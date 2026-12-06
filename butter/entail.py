"""Citation entailment checker. Owner: agent C (Entity/Citation).
Does the cited page actually support the claim? entail(claim, cited_url) ->
{strong, weak, unknown} using butter.judge (LLM when key, deterministic heuristic
otherwise). CLI: butter entail --claim "..." --url "..." [--json].
"""
from __future__ import annotations
def register(sub): pass
