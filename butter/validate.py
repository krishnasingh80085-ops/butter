"""Automated post-change validation. Owner: agent D.
change deployed -> crawl changed page -> verify diff/schema/canonical/links ->
re-run relevant prompt cluster -> compare baseline -> verdict. Reuse butter.execute
+ butter.experiments. CLI: butter validate --action ID [--json].
"""
from __future__ import annotations
def register(sub): pass
