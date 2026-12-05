# Butter — Security

- Secrets come from environment variables (`PERPLEXITY_API_KEY`, `ANTHROPIC_API_KEY`,
  `OPENAI_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`,
  `DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD`, `SEARCHAPI_API_KEY`, `BRIGHTDATA_API_KEY`).
  Never write secrets into `butter.json`, logs, or the database.
- No credential leakage: `doctor`/`providers` show availability, never the value.
- Approval gate: Engine 07 refuses to apply any change unless it is `approved`;
  dry-run is the default for destructive/paid operations.
- Deterministic parsing is the ledger; a model never decides a billed number alone.
- No unapproved external spend; live calls only happen against configured providers.
- Audit trail: every state change writes an `audit_logs` row (actor/action/before/after).

To review before shipping anything that scrapes Google AI surfaces or stores
third-party SERP content — that is a legal-review item, not a code blocker.
