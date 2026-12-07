<div align="center">

# 🧈 Butter

### Get discovered.

*The command-line operating system for AI search visibility and optimization.*

<br>

[![version](https://img.shields.io/badge/version-0.1.0-%23F5D66D?style=flat-square)]()
[![python](https://img.shields.io/badge/python-3.11%2B-%2359450A?style=flat-square&logo=python&logoColor=white)]()
[![license](https://img.shields.io/badge/license-MIT-%23655A48?style=flat-square)]()
[![tests](https://img.shields.io/badge/tests-332%20passing-%232ea44f?style=flat-square)]()
[![stdlib](https://img.shields.io/badge/core-stdlib--only-%23A99A80?style=flat-square)]()

</div>

---

Butter is a **CLI-first AEO/GEO engine**. It measures whether a brand shows up in AI
answers — ChatGPT, Perplexity, Gemini, Google AI Overviews — explains *why*, and runs
the whole optimization loop: **discover → measure → understand → improve → prove**.

No dashboard. No 0–100 vanity score. Just numbers with confidence intervals, and a
pipeline that takes you from "are we showing up?" to "here's exactly what to fix, and
here's proof it worked."

---

## Install

**Prerequisites:** Python 3.11+, git.

```bash
git clone https://github.com/maximally0/butter
cd butter

# create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate          # Windows (PowerShell)

pip install -e .
```

Verify it works:

```bash
butter version     # -> butter 0.1.0
butter doctor      # -> environment + config health check
butter --help      # -> the full command surface
```

The core is **stdlib-only** — zero third-party dependencies. It runs anywhere Python
does, no database or service to set up (everything lives in a local SQLite file).

---

## Quick start — audit a real site to a report

The one command that produces a real artifact from real data:

```bash
butter audit run --domain acme.com --brand "Acme" \
  --services "plan A,plan B" --out ./acme-audit
```

This crawls every sitemap page, scores AI readiness, writes 80 buyer questions across
8 intents, runs the search proxy, profiles competitors, and renders a client report
(HTML and PDF) with the scorecard, fix list, pages to write and the honest limits page.
Every number is saved in `audit-data.json` beside the report so it can be re-checked.

The AI section prints `blocked: no credentials` until a model key is set. It never
fakes a number. The search proxy needs a search backend that is not blocked from your
network; if it is blocked, the report says so and the scorecard reads `not measured`.

### The older measurement path (mock by default)

```bash
butter init "Acme" --domain acme.com --industry "CRM"
butter prompt add "best CRM for startups" --intent commercial
butter run
butter report
```

`butter run` uses a deterministic mock provider until you add a key, so it is labelled
MOCK on every line, not presented as real measurement.

---

## Go live — real AI answers

You need one key for real measurement. Set it, then add the provider to `butter.json`:

```bash
export PERPLEXITY_API_KEY=sk-...        # Windows: set PERPLEXITY_API_KEY=sk-...
butter config                            # add: "perplexity": {"type": "perplexity", "model": "sonar"}
butter run
```

A second key (OpenAI **or** Anthropic) unlocks the **semantic judge** — the features
that understand meaning ("does this answer actually recommend you over a competitor")
instead of matching keywords. Those features run without it, just on a deterministic
fallback.

A provider is only ever called when it's configured **and** its key is present. Nothing
is invoked implicitly.

---

## Audit a real website

```bash
butter ax audit acme.com                    # robots, sitemap, canonical, schema, llms.txt
butter seen audit --domain acme.com         # 41-item SEEN score, weakest layer first
butter score --domain acme.com              # decomposable GEO score (5 components)
butter crawlers report --domain acme.com    # which of 25 AI crawlers can read you
butter presence audit --domain acme.com     # which high-authority directories you're missing
butter entity generate                      # connected Schema.org JSON-LD graph
```

---

## What it does — the loop

| Stage | What it answers | Example commands |
| :--- | :--- | :--- |
| **Discover** | what queries and competitors matter | `research`, `discover`, `genome`, `cluster`, `value` |
| **Measure** | are we showing up, and how reliably | `run`, `report`, `measure`, `plan`, `calibrate`, `experiment` |
| **Understand** | why — entities, citations, narrative | `entity`, `ax`, `seen`, `score`, `entail`, `citegraph`, `facts`, `narrative` |
| **Improve** | exactly what to change | `optimize`, `passage`, `brief`, `gap`, `intervene` |
| **Prove** | did it work, did it convert | `validate`, `experiment`, `attribution` |

Every stage is a real, tested command. The complete index — every command and what it
does — is in **[docs/FEATURES.md](docs/FEATURES.md)**.

---

## Providers

A provider runs only when configured **and** its key is present.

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

## Docs

| Doc | What it covers |
| :--- | :--- |
| [Features](docs/FEATURES.md) | the full index of every command and what it does |
| [Architecture](docs/ARCHITECTURE.md) | the engines, data flow, invariants |
| [Decisions](docs/DECISIONS.md) | Python vs TypeScript, SQLite vs Postgres, licensing |
| [Data model](docs/DATA_MODEL.md) | full schema |
| [Providers](docs/PROVIDER_SPECIFICATION.md) | the provider contract |
| [CLI](docs/CLI_SPECIFICATION.md) | the full command surface |
| [Open-source reuse](docs/OPEN_SOURCE_INVENTORY.md) | what was reused, from where |
| [Security](docs/SECURITY.md) | secrets, approvals, audit trail |

---

<div align="center">

**MIT** · Built for people who want to *know*, not guess.

🧈 **Butter** — *Get discovered.*

</div>
