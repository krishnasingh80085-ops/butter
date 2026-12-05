<div align="center">

# 🧈 Butter

### Get discovered.

*The command-line operating system for AI search visibility and optimization.*

<br>

[![version](https://img.shields.io/badge/version-0.1.0-%23F5D66D?style=flat-square)]()
[![python](https://img.shields.io/badge/python-3.11%2B-%2359450A?style=flat-square&logo=python&logoColor=white)]()
[![license](https://img.shields.io/badge/license-MIT-%23655A48?style=flat-square)]()
[![tests](https://img.shields.io/badge/tests-227%20passing-%232ea44f?style=flat-square)]()
[![stdlib](https://img.shields.io/badge/core-stdlib--only-%23A99A80?style=flat-square)]()

</div>

---

Butter measures whether a brand shows up in AI answers — ChatGPT, Perplexity, Gemini,
Google AI Overviews, Copilot — explains *why*, and runs the entire AEO/GEO lifecycle:
discovery → measurement → optimization → execution, all from the terminal.

No dashboard. No 0–100 "AI visibility score." No vanity metrics. Just numbers you can
defend, because every metric carries its sample size and a confidence interval.

---

## ✨ The eight engines

| # | Engine | What it does | Module |
| :-: | :--- | :--- | :--- |
| 01 | **Visibility Intelligence** | measure mentions, citations, position, sentiment, share of voice | `engine.py` · `analyze.py` |
| 02 | **Research & Discovery** | discover competitors, prompts, sources, topics, opportunities | `research.py` |
| 03 | **Entity & Knowledge** | resolve entities, build the graph, generate Schema.org JSON-LD | `entities.py` |
| 04 | **AX / Technical** | crawl, robots/sitemap, llms.txt, AI-crawler detection, log analytics | `ax.py` · `crawl.py` |
| 05 | **Measurement & Experiments** | Wilson/bootstrap CIs, noise floor, DiD/ITS, experiment verdicts | `measure.py` · `experiments.py` |
| 06 | **Optimization** | evidence-backed recommendations + prioritization | `recommend.py` |
| 07 | **Agentic Execution** | approval-gated changes, diffs, rollback | `execute.py` |
| 08 | **Developer Platform** | CLI, REST, MCP, plugins, exports, scheduling | `cli.py` · `api.py` · `mcp.py` |

---

## ⚡ Quick start

```bash
pip install -e .

butter init "Acme" --domain acme.com --industry "CRM"
butter prompt add "best CRM for startups" --intent commercial
butter prompt add "Acme vs HubSpot" --intent comparative
butter competitor add HubSpot --domain hubspot.com
butter run            # deterministic mock by default — no keys needed
butter report
```

```
============================================================
REPORT
============================================================
visibility:      50.0%  (2/4 answers mention the brand)
share of voice:  11.1%
avg position:    1.0
sentiment:       {'neutral': 2}
------------------------------------------------------------
citations:
  total=10  by category={'competitor': 6, 'social': 4}
============================================================
```

Go live by setting a key and adding a provider to `butter.json`:

```bash
export PERPLEXITY_API_KEY=...
butter config   # add: "perplexity": {"type": "perplexity", "model": "sonar"}
butter run
```

---

## 🧠 Why it's different

Butter's whole point is that it doesn't lie about measurement. The open-source
trackers sample a prompt once and draw a trend line. Butter does the hard part:

- **Wilson intervals** on proportions, **cluster bootstrap** over queries (not draws).
- A **noise floor** so a change inside the variance band is greyed out, not celebrated.
- **≥2 draws per query** — a single draw is noise, never evidence.
- **Deterministic parsing is the ledger.** A model never decides a number you bill on.
- **Raw responses preserved verbatim**, so every derived metric is reproducible.
- An **experiment engine** with pre-registration, difference-in-differences, placebo
  tests, and honest verdicts: `supported` · `inconclusive` · `no_effect` · `harmful`.

> *"Don't sell astrology with better charts."* — the founding design constraint.

---

## 📡 Providers

A provider runs only when it's configured **and** its key is present. Nothing is
called implicitly.

| Provider | Type | Auth | Category |
| :--- | :--- | :--- | :--- |
| `mock` | deterministic fixture | — | local |
| `perplexity` | native citations | `PERPLEXITY_API_KEY` | api |
| `anthropic` | Messages API | `ANTHROPIC_API_KEY` | api |
| `openai` / `openai_compat` | any `/chat/completions` | `OPENAI_API_KEY` | api |
| `gemini` | Google Gemini | `GEMINI_API_KEY` | api |
| `openrouter` | 300+ models | `OPENROUTER_API_KEY` | api |
| `groq` | fast inference | `GROQ_API_KEY` | api |
| `ollama` | local, keyless | — | local |
| `dataforseo` | SERP + AI Overview | `DATAFORSEO_LOGIN` / `PASSWORD` | scraped |
| `searchapi` | consumer SERP | `SEARCHAPI_API_KEY` | scraped |
| `brightdata` | consumer SERP | `BRIGHTDATA_API_KEY` | scraped |

Model APIs and scraped consumer surfaces are **never** conflated — two targets of one
engine measure different things, so they're tracked separately and never averaged.

---

## 🗂️ Command reference

```
butter init · doctor · status · config · providers · run · report · batch
butter prompt add|list|rm            ·   competitor add|list|rm
butter research discover|industry|competitors|prompts|sources|topics|opportunities|report
butter entity audit|resolve|graph|inspect|schema|validate|generate
butter ax crawl|audit|agents|robots|sitemap|structured-data|crawler-logs|coverage|report
butter seen audit · butter score · butter crawlers report · butter aipolicy generate
butter presence audit · butter llmstxt generate|validate · butter indexnow submit · butter referral classify|regex
butter plan sample · butter calibrate run · butter bandit run|report · butter featurize audit
butter product audit|schema|feed|ucp · butter publish check · butter gsc report · butter community mine
butter measure baseline|compare|noise|confidence|report
butter experiment create|list|inspect|run|evaluate|report
butter optimize audit|content|technical|entity|schema|citations|opportunities|recommendations|plan
butter execute plan|inspect|approve|run|status|rollback
butter schedule list|add|remove|run
butter export --type report --format html|markdown|json|csv
butter plugins list|install
butter api serve --port 8245        ·   butter mcp serve
```

Every command is real, non-interactive (safe for agents), supports `--json`, and
`--dry-run` on anything destructive.

---

## 🧱 How it works

```
butter.json (project) → prompt set → providers (mock | live)
    → raw AI answers (stored verbatim)
    → deterministic parse (mentions · citations · position · sentiment)
    → SQLite → metrics (visibility · SoV · position, each with CI)
    → report / export / REST / MCP
```

Zero third-party dependencies in the core. Python 3.11+. SQLite, one auditable file.

---

## 📚 Docs

| Doc | What it covers |
| :--- | :--- |
| [Features](docs/FEATURES.md) | the full index of every command and what it does |
| [Architecture](docs/ARCHITECTURE.md) | the eight engines, data flow, invariants |
| [Decisions](docs/DECISIONS.md) | Python vs TypeScript, SQLite vs Postgres, licensing |
| [Data model](docs/DATA_MODEL.md) | full schema |
| [Providers](docs/PROVIDER_SPECIFICATION.md) | the provider contract |
| [CLI](docs/CLI_SPECIFICATION.md) | the full command surface |
| [Open-source reuse](docs/OPEN_SOURCE_INVENTORY.md) | what was reused, from where |
| [Security](docs/SECURITY.md) | secrets, approvals, audit trail |

---

## 🛣️ Roadmap

- [x] CLI + measurement spine (init → run → report)
- [x] All eight engines, wired and tested
- [x] Eight more: SEEN audit, GEO score, crawler report, AI policy, directory presence, llms.txt, IndexNow, AI referral
- [x] Eight more: sample-size planner, calibration, commerce/UCP, publishing checklist, strategy bandit, structural scoring, GSC/Bing/GA4, community mining
- [x] REST API + MCP server + scheduler
- [ ] Live-provider smoke runs against real engines
- [ ] Golden parser set (200 hand-labelled answers)
- [ ] Multi-tenant + Postgres when volume demands it

---

<div align="center">

**MIT** · Built for people who want to *know*, not guess.

🧈 **Butter** — *Get discovered.*

</div>
