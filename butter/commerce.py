"""Agentic commerce / product layer. Owner: agent B.

Product entity resolution (SKU/GTIN), Product/Offer/Review/AggregateRating schema
generation, product-feed diagnostics, and Universal Commerce Protocol (UCP)
readiness. Grounded in Google's UCP and OpenAI's Agentic Commerce Protocol (2026).
Reuse butter.entities.schema_graph patterns and butter.data. stdlib-only.

CLI: butter product audit|schema|feed|ucp --domain d [--json]
"""
from __future__ import annotations


def register(sub) -> None:
    pass
