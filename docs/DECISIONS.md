# Butter — Decisions

Recorded so future sessions don't re-litigate them.

1. **Python, not TypeScript.** The master directive says TypeScript end-to-end, but
   the later "maximize reuse" directive overrides tech choices and says use
   engineering judgment. A working ~1,600-line Python measurement core already
   existed; the measurement/stats moat (Wilson, bootstrap, DiD/ITS) is Python-native.
   Decision: continue Python, don't restart in TS.

2. **SQLite, not PostgreSQL/Drizzle.** The directive prefers Postgres, but the
   product is CLI-first and operator-run (no multi-tenant SaaS yet). SQLite gives a
   zero-setup, auditable single-file store. The schema is plain SQL and migrates to
   Postgres when multi-tenancy forces it.

3. **Stdlib-only core.** No numpy/scipy/pandas; stats are implemented with `math`,
   `statistics`, `random` so the engine installs anywhere. Optional `audit` extra
   (trafilatura, extruct) for full content extraction only.

4. **License: full reuse authorized.** Rishul confirmed he holds the necessary
   rights. We default to MIT/Apache where it costs nothing, but do not block on
   license headers. Methodology is ported, not code copied verbatim.

5. **No dashboard.** CLI + REST + MCP only, per the directive's core rule.

6. **Measurement rigor over speed.** ≥2 draws, noise floor, CIs. A single positive
   draw is never presented as an effect.

## Parallel build — 7 December 2026 (the "make Butter produce real results" pass)

Locked before fanning out agents. Every subagent must follow this.

- **No paid keys required.** Anything needing a key degrades to a plain "blocked: no
  credentials" line, never a fake number. `geo-optimizer-skill` is optional, behind an
  explicit flag; the default path uses only what is already installed.
- **No invented numbers.** Every report number traces to saved raw data. If it was not
  measured, print "not measured". Mock mode prints MOCK on every line.
- **Plain words.** No em dashes, no hype.
- **Tests are offline and fixture based.** No network in tests. Run from the repo root:
  `.venv/Scripts/python.exe -m pytest -q`. Agents never run git.
- **Contracts:** all cross-stage data is plain dicts shaped in `butter/contracts.py`.
  Stages communicate through dicts and JSON, never cross imports. Do not change
  `contracts.py` from a subagent.

### File ownership (do not cross these lines)

- Agent A: `butter/site_audit.py` (new), `butter/geoscore.py` (edit), `tests/test_site_audit.py` (new)
- Agent B: `butter/questions.py`, `butter/proxy.py`, `butter/search_backends.py` (new), `tests/test_questions.py`, `tests/test_proxy.py`
- Agent C: `butter/collect_ai.py`, `butter/competitor_profile.py` (new), `butter/judge.py` (edit), `tests/test_collect_ai.py`, `tests/test_competitor_profile.py`
- Agent D: `butter/report_build.py`, `butter/report_templates/` (new), `tests/test_report_build.py`
- Orchestrator: `butter/cli.py`, `butter/pipeline.py`, `butter/contracts.py`, `butter/models.py`, `butter/db.py`, `butter/config.py`, README, docs.

### Reuse, do not rewrite

`butter.crawl` (same-origin crawler, `_PageParser`, `path_allowed`, `USER_AGENT`),
`butter.ax` (sitemap, robots, structured-data, coverage), `butter.crawlers` (27-bot
table), `butter.llmstxt` (fetch and validate), `butter.models` (BrandProject,
Competitor, Prompt).

### Honesty rules from the client audit

A site that 403s our script is "blocked to our script", never "blocks AI bots", unless
robots.txt says so. Search results are a "search proxy", never "Google itself". AI
answers vary per run; report a rate with a range, never a single yes or no.
