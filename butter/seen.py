"""SEEN audit — 41-item GEO checklist across Structure, Evidence, Entity, Notability. Owner: agent A.

The SEEN framework (Dmitry Kargaev, SSRN 2026) scores a site on four layers:
- Structure — semantic structure (headings, tables, lists, hierarchy). The research
  report's structural-features paper shows +17.3% citation from clean structure.
- Evidence — statistics, citations, primary sources, verifiable claims.
- Entity — Schema.org, sameAs, disambiguation, entity graph completeness.
- Notability — third-party coverage, authority signals, directory presence.

Author 41 checklist items across the four layers (each scored 0 or 1), crawl a domain
(reuse `butter.crawl.crawl` / `butter.ax.extract_jsonld` / `butter.data.load_platforms`
for notability), score each layer, and report the weakest layer first.

CLI: `butter seen audit --domain d [--json]` -> per-item + per-layer score, weakest first.
"""
from __future__ import annotations


def register(sub) -> None:
    pass
