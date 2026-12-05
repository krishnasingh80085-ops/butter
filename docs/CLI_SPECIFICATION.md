# Butter — CLI specification

The CLI is the primary interface. `butter <group> <command> [flags]`. Exit code 0
= ok, non-zero = error. Human output by default; `--json` where supported.

Core: `init`, `doctor`, `status`, `config`, `version`, `providers`, `health`,
`logs`, `prompt add|list|rm`, `competitor add|list|rm`, `brand`, `run`, `report`,
`batch list`.

Engines (registered by each module via `register(sub)`):

- `visibility run|report|...` — engine 01 (thin alias over `run`/`report`)
- `research discover|industry|competitors|prompts|sources|topics|opportunities|report`
- `entity audit|resolve|graph|inspect|schema|validate|generate`
- `ax crawl|audit|agents|robots|sitemap|structured-data|crawler-logs|coverage|report`
- `measure baseline|compare|noise|confidence|report`
- `experiment create|list|inspect|run|evaluate|report`
- `optimize audit|content|technical|entity|schema|citations|opportunities|recommendations|plan`
- `execute plan|inspect|approve|run|status|rollback`
- `schedule list|add|remove|run`
- `export --type ... --format html|markdown|json|csv`
- `plugins list|install`
- `api serve --port`, `mcp serve`

Design rules: non-interactive (safe for agents); `--dry-run` on destructive ops;
confirmation on paid ops; no credential leakage; reproducible execution.
