"""Citation dependency graph + opportunity + source replacement. Owner: agent C.
Build prompt->answer->claim->citation->page->entity; find pages repeatedly involved
where competitors win; detect citation acquisition opportunities and source
replacement (competitor cited N times, you 0, and what kind of asset to create).
CLI: butter citegraph [--json] · butter citopp [--json].
"""
from __future__ import annotations
def register(sub): pass
