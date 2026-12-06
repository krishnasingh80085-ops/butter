"""Semantic answer judge — shared primitive. Owner: agent B.
judge(question, answer_text, context) -> {decision, confidence, provenance}. Uses an
LLM via urllib when OPENAI_API_KEY/ANTHROPIC_API_KEY is set; otherwise returns a
deterministic heuristic with provenance='deterministic'. NEVER the sole arbiter of a
billed metric — supplements deterministic parsing. Imported by entail/gap/narrative.
CLI: butter judge --question "..." --answer "..." [--json].
"""
from __future__ import annotations
def register(sub): pass
