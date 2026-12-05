# Butter — Agent ownership

One-shot parallel build, 4 agents + orchestrator, strict file boundaries.

| Agent | Owns | Engines |
| --- | --- | --- |
| A | `measure.py`, `experiments.py` | 05 |
| B | `providers/` (all of it) | 01 (acquisition) |
| C | `research.py`, `entities.py`, `ax.py`, `crawl.py` | 02, 03, 04 |
| D | `recommend.py`, `execute.py`, `reporting.py`, `plugins.py` | 06, 07, 08 |
| Orchestrator | `models.py`, `db.py`, `config.py`, `cli.py`, `engine.py`, `analyze.py`, `sched.py`, `api.py`, `mcp.py`, `docs/` | shared contracts + integration |

Rules: no agent edits shared contracts; every agent runs its own tests; the
orchestrator integrates and runs the full suite.
