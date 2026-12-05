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
