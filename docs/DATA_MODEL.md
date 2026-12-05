# Butter — Data model

SQLite, single file. All tables are in `db.py` `SCHEMA` (the single source of
truth). Engines read/write through `Store.query` / `Store.execute` (or `Store.conn`).

Core (measurement v0): `projects`, `batches`, `answers`, `mentions`, `citations`.

Engines 01-08: `targets`, `runs`, `observations`, `corpora`, `corpus_queries`,
`entities`, `entity_relationships`, `sources`, `pages`, `crawls`, `crawler_events`,
`recommendations`, `actions`, `executions`, `rollbacks`, `experiments`,
`experiment_groups`, `schedules`, `audit_logs`, `integrations`.

Key shapes:

- `runs` — one (query × target × occasion × draw) cell, raw payload + content hash + cost.
- `observations` — parsed result of a run: mentions/citations/sentiment/recommendation.
- `entities` / `entity_relationships` — the knowledge graph (sameAs, competitor, offers, ...).
- `experiments` — pre-registered experiment (baseline window, control, status).
- `recommendations` — evidence-backed opportunities; `actions` — approval-gated changes.
- `audit_logs` — actor/action/before/after for every state change.

Provenance: raw responses are stored verbatim; every derived row references its
source run/batch. No generic "everything in one JSON blob" — each domain has a table.
