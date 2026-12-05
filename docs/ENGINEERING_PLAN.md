# Butter — Engineering plan

Phases from the master directive, with live status.

- Phase 0 — contracts: **done** (models, schema, CLI registration hooks, stubs).
- Phase 1 — core + CLI: **done** (init/doctor/run/report/providers + tests).
- Phase 2 — data acquisition + visibility: **partial** (perplexity/anthropic/openai/mock live;
  more providers + SERP in progress).
- Phase 3 — research/entity/AX: **in progress** (agent C).
- Phase 4 — measurement/experiments: **in progress** (agent A).
- Phase 5 — optimization: **in progress** (agent D).
- Phase 6 — execution: **in progress** (agent D).
- Phase 7 — developer platform: **done** (CLI, api, mcp, plugins, reporting, sched).
- Phase 8 — integration/validation: pending after agents return.

Definition of done: the 23-step workflow (init → register brand → discover prompts →
run → store raw → extract → crawl → AX audit → resolve entities → metrics → baseline →
experiment → recommendation → approval → execute → re-measure → verdict → report)
runs end-to-end via CLI commands.
