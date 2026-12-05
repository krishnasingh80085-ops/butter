# Butter — Architecture

Butter is a CLI-first AEO/GEO engine. One Python package, stdlib-only core, SQLite
persistence. No web UI. The CLI is the product surface; all intelligence lives in
engine modules, never inside command implementations.

## The eight engines

| Engine | Module | What it does |
| --- | --- | --- |
| 01 Visibility | `engine.py`, `analyze.py`, `providers/` | measure brand mentions, citations, position, sentiment, share of voice |
| 02 Research | `research.py` | discover industry, competitors, prompts, sources, topics, opportunities |
| 03 Entity | `entities.py` | resolve entities, build the graph, generate/validate Schema.org JSON-LD |
| 04 AX / technical | `ax.py`, `crawl.py` | crawl, robots/sitemap/canonical, llms.txt, AI-crawler detection, log analytics |
| 05 Measurement | `measure.py`, `experiments.py` | Wilson/bootstrap CIs, noise floor, draws, DiD/ITS, experiment verdicts |
| 06 Optimization | `recommend.py` | evidence-backed recommendations + prioritization |
| 07 Execution | `execute.py` | approval-gated changes, diffs, GitHub, rollback |
| 08 Developer platform | `cli.py`, `reporting.py`, `plugins.py`, `api.py`, `mcp.py`, `sched.py` | CLI, exports, plugins, REST, MCP, scheduling |

## Data flow

```
butter.json (project config) -> prompt set -> providers (mock|live) -> raw answers
  -> deterministic parse (mentions/citations/position/sentiment) -> SQLite
  -> metrics (visibility, SoV, position) -> report / export / api / mcp
```

## Core invariants

- Raw AI responses are stored verbatim; derived rows always reference their source.
- Deterministic parsing is the ledger; a judge model is only ever an optional
  adjudicator, never the sole arbiter of a billed number.
- Every metric carries its sample size `n` and, in the measurement layer, a CI.
- Providers are only called when configured AND their key is present.
- No fake live results. Live adapters return "missing key" until a key exists.

## Module boundaries

Each engine module owns its files and exposes `register(sub)` to wire CLI commands.
`models.py` (domain types) and `db.py` (schema) are the shared contracts; no engine
edits them.
