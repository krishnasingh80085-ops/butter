# Butter — Open-source inventory & reuse

From the AEO research report (68 repos inventoried, 5 Dec 2026). Reuse is
methodology/pattern ports, not verbatim copies.

| Source | License | What we reuse | Where |
| --- | --- | --- | --- |
| Limelit Open | Apache-2.0 | deterministic mention detection, denominators, target/provider separation, cost ceilings | `analyze.py`, `measure.py` |
| Elmo | MIT | raw-run storage, alias table, prompt_runs data model | `db.py`, `engine.py` |
| GEOInflow | MIT | AI-crawler identification, sitemap coverage, crawler-log analytics | `ax.py` |
| seo-graph | MIT | connected `@graph` JSON-LD pattern | `entities.py` |
| schema.org | Apache-2.0 | the Schema.org vocabulary for JSON-LD generation | `entities.py` |
| GetCito | MIT | "growth task with evidence + outcome" concept | `recommend.py` |
| C-SEO Bench | MIT | eval-harness idea for the golden parser set | `tests/` |
| AutoGEO / AgenticGEO | MIT / Apache-2.0 | preference-rule extraction (method only) | `research.py` |
| PersonaGen-1M (paper) | n/a | intent taxonomy (informational/commercial/transactional/navigational) | `research.py` |
| Firecrawl | AGPL-3.0 | studied; buy API if needed, never fork | — |
| gego | GPL-3.0 | studied (etcd queue design); not incorporated | — |

The measurement methodology (Wilson, cluster bootstrap, ≥2 draws) comes from the
Elementera measurement paper (arXiv:2611.36697) and C-SEO Bench's skeptical findings.
