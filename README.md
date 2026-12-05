# Butter

Butter is a self-hosted **AEO / GEO engine**: it measures whether a brand shows up
in AI answers, explains *why* (mentions, citations, position, sentiment, share of
voice), and is the measurement spine a full optimization loop builds on.

CLI-first. No dashboard. No frontend. Everything is plain text and a local SQLite
database.

## What it does today

- **Measure** — run a set of prompts across providers (Perplexity, Anthropic,
  OpenAI-compatible, or a deterministic `mock`) and store the raw answers verbatim.
- **Analyze** — deterministic mention detection (brand + competitor aliases),
  citation extraction and domain classification (own / competitor / social /
  review / institutional / other), position, and a sentiment heuristic.
- **Report** — visibility, share of voice, average position, sentiment, per-provider
  and per-prompt breakdowns, citation mix.
- **Everything is inspectable** — no model "decides" a number you bill on; parsing is
  deterministic, and a judge-model pass can be swapped in later behind the same API.

## Install

```bash
python -m venv .venv
.venv/Scripts/activate          # or source .venv/bin/activate
pip install -e .
```

Core tracking is **stdlib-only**. The optional `audit` extra pulls in
`trafilatura` + `extruct` for technical site audits; `dev` pulls in `pytest`.

## Quick start

```bash
butter init "Acme" --domain acme.com --industry "CRM"
butter prompt add "best CRM for startups" --intent commercial
butter prompt add "Acme vs Globex" --intent comparative
butter competitor add Globex --domain globex.com
butter run
butter report
```

`butter run` uses the `mock` provider (deterministic, zero keys) until you configure
a live one. To go live, set the key and add a provider to `butter.json`:

```bash
export PERPLEXITY_API_KEY=...
butter config   # edit providers: {"perplexity": {"type": "perplexity", "model": "sonar"}}
butter run
```

## Commands

```
butter init <name> [--domain d] [--website url] [--industry i]
butter doctor                    # env + config health check (exit 0 = ok)
butter status                    # project + last batch summary
butter config                    # print the project JSON
butter providers                 # providers + key availability
butter prompt add|list|rm
butter competitor add|list|rm
butter brand [alias add|domain add]
butter run [--provider p] [--repeats n] [--note s]
butter report [--latest|--batch id]
butter batch list
butter version
```

## Layout

```
butter/           the package
  cli.py          argparse CLI (primary interface)
  config.py       project config load/validate (butter.json)
  models.py       domain models (BrandProject, Competitor, Prompt, ...)
  engine.py       run batches + compute metrics
  analyze.py      deterministic mention/citation/sentiment parsing
  db.py           SQLite persistence (stdlib sqlite3)
  providers/      provider adapters (mock, perplexity, anthropic, openai_compat)
tests/            pytest suite
```

## What is deliberately NOT here yet

- **Measurement science** — Wilson intervals, noise floor, ≥2 draws/query, bootstrap
  over queries. The single biggest correctness upgrade; the metric shapes are already
  in place to carry it.
- **Experiment layer** — pre-registered hypotheses, baseline windows, DiD / ITS
  verdicts (the defensibility moat).
- **First-party crawl/AX signals** (GEOInflow-style log analytics) and technical
  audit (the empty `butter/audit` package is the seam for it).
- **Multi-tenant / Postgres / billing** — the local single-user engine comes first.

Metrics are v0 heuristics today: treat `visibility` and `share of voice` as
directional, not causal. That honesty is the point — the next layer makes the
numbers *defensible*, and it has nowhere to hide.

## Providers

A provider is only called when it is configured in `butter.json` **and** its key is
present. Nothing is invoked implicitly.

| provider | type | key env | notes |
| --- | --- | --- | --- |
| mock | `mock` | — | deterministic fixture, zero keys, tagged `provider="mock"` |
| perplexity | `perplexity` | `PERPLEXITY_API_KEY` | native `citations` array |
| anthropic | `anthropic` | `ANTHROPIC_API_KEY` | Messages API |
| openai / openai_compat | `openai_compat` | `OPENAI_API_KEY` | OpenAI, DeepSeek, Groq, Ollama, OpenRouter, ... |

## License

MIT.
