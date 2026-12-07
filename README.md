<div align="center">

<a href="https://butter.paramam.works"><img src="assets/logo.png" width="104" alt="Butter"></a>

# 🧈 Butter

### Get discovered.

**The open-source AEO and GEO engine that takes any site from invisible in AI answers to cited by them.** One command crawls the site, finds the buyer questions, measures who actually shows up, names the competitors taking the traffic, and hands you a report a client can act on.

<br>

[![version](https://img.shields.io/badge/version-0.1.0-%23F5D66D?style=flat-square&labelColor=%2359450A)]()
[![python](https://img.shields.io/badge/python-3.11%2B-%2359450A?style=flat-square&logo=python&logoColor=white)]()
[![tests](https://img.shields.io/badge/tests-332%20passing-%232ea44f?style=flat-square)]()
[![license](https://img.shields.io/badge/license-MIT-%23655A48?style=flat-square)]()
[![core](https://img.shields.io/badge/core-stdlib--only-%23A99A80?style=flat-square)]()
[![PRs](https://img.shields.io/badge/PRs-welcome-%23F5D66D?style=flat-square&labelColor=%2359450A)]()

</div>

<img src="assets/hero.jpg" width="100%" alt="Butter, get discovered">

---

Butter is a CLI-first engine for **Answer Engine Optimization (AEO)** and **Generative Engine Optimization (GEO)**. It answers the question every business is now asking: *when someone asks ChatGPT, Perplexity or Google who to hire, does my name come up, and if not, who is taking my spot?*

It does the whole loop, not just a scan: **discover the questions, measure the answers, explain the why, fix it, and prove the fix worked.** No dashboard, no vanity 0 to 100 score, no invented numbers. Just real measurements with confidence intervals, and a report you can send to a client.

<div align="center">

| **19,570** | **332** | **70+** | **11** | **158** | **0** |
| :---: | :---: | :---: | :---: | :---: | :---: |
| lines of Python | tests passing | CLI commands | model providers | directories mapped | third-party deps |

</div>

---

## One command, a full audit

```bash
butter audit run --domain compassvisas.com \
  --brand "Compass Visas" \
  --services "O-1 visa,EB-1A,EB-2 NIW,H-1B visa,TN visa,E-2 visa" \
  --out ./compass-audit
```

That single command runs the whole pipeline and writes a branded **HTML and PDF report** plus `audit-data.json`, every number the report used, so any figure can be re-checked.

### What it produces

A real run on compassvisas.com, on 7 December 2026:

```text
[audit] crawling compassvisas.com ...
[audit] 58 pages, ready score 80.3
[audit] 80 buyer questions across 8 intents
[audit] presence 0/80
[audit] report: compass-audit/report.html | pdf: compass-audit/report.pdf
```

From the same crawl, out of the box and with no API key:

- `58` pages crawled, every one returning `200`
- `80.3 / 100` AI readiness score, decomposed into five auditable components
- `135 / 255` images flagged for missing alt text
- `3` pages with duplicate H1s
- `10` thin category hub pages
- `6` ranked fixes, `5` pages to write, a 30/60/90 plan and a scorecard

That is the site side of an audit an agency would bill thousands for, produced in one command, from real data, with the raw record saved beside it.

### The five stages behind it

| Stage | Module | What it does |
| :--- | :--- | :--- |
| **Crawl** | `site_audit` | reads every sitemap URL, per-page title, meta, H1s, words, images, alt coverage, JSON-LD, dates, authors, tables |
| **Score** | `geoscore` | a decomposable 0 to 100 readiness score across crawl access, authority, query fit, indexability and link value. Never one opaque number |
| **Questions** | `questions` | writes 80 buyer questions across 8 intents (best lawyer, cost, eligibility, comparison, how-to, risk, news, adjacent), from the client's real services |
| **Proxy** | `proxy` | runs the live search proxy, records the top 10 per question, computes presence, top 3, per-intent gaps, weighted share of voice and a source map |
| **Answers** | `collect_ai` + `judge` | asks real AI engines, judges mention, recommendation and citation offline, and reports a rate with a confidence interval across repeat runs |
| **Competitors** | `competitor_profile` | profiles each rival: llms.txt, sitemap, AI crawler access, schema, visible pricing, reviews, readiness |
| **Report** | `report_build` | renders the branded HTML and PDF: summary, gaps, fixes, pages to write, templates, roadmap, scorecard, honest limits |

---

## The report a client actually reads

Every report is built in the Butter brand and ends with an honest limits page.

| Section | What the client sees |
| :--- | :--- |
| **Summary** | the four numbers that matter, in plain words |
| **Where you show up in search** | per-intent presence and the exact gaps |
| **What AI engines say** | per-engine mention, recommendation and citation rate |
| **Competitor share of voice** | who owns the answers and why |
| **Technical access** | which AI crawlers can read the site |
| **Schema, entity and trust** | the knowledge-graph signals engines rely on |
| **Content gap** | the thin pages and missing answers |
| **Fix list** | ranked fixes, each with a "done when" a person can check |
| **Pages to write** | outlines tied to real questions |
| **Templates** | copy-paste llms.txt, schema, cost page and hub skeletons |
| **30 / 60 / 90 plan** | owners and KPIs |
| **Why AI is not recommending you** | the plain-language page clients read first |
| **Honest limits** | what was not measured, always last |

---

## Everything it does

Butter is not a wrapper around one API. It is a full engine. The complete index lives in **[docs/FEATURES.md](docs/FEATURES.md)**. Here is the map.

### Discover, what questions and competitors matter

| Command | What it does |
| :--- | :--- |
| `research discover / industry / competitors / prompts / sources / topics / opportunities` | market, prompt and opportunity discovery |
| `community mine` | real buyer questions from Reddit and Quora |
| `genome` `cluster` `discovery` `value` | decompose and value a prompt space |

### Measure, are we showing up, reliably

| Command | What it does |
| :--- | :--- |
| `audit run` | the whole pipeline, ending in an HTML and PDF report |
| `run` `report` | collect answers and print visibility, share of voice, position, sentiment, citations |
| `measure baseline / compare / noise / confidence` | Wilson intervals, noise floor, n-gating |
| `plan sample` | how many prompts and draws to detect a real change |
| `calibrate run` | prove the confidence intervals are honest |

### Understand, why it is showing up, or not

| Command | What it does |
| :--- | :--- |
| `entity audit / resolve / graph / schema / validate / generate` | entity resolution and connected Schema.org JSON-LD |
| `ax crawl / audit / agents / robots / sitemap / structured-data / coverage` | technical discoverability |
| `crawlers report` | which AI crawlers robots.txt allows or blocks |
| `seen audit` | 41-item Structure, Evidence, Entity and Notability audit |
| `score` | the decomposable GEO readiness score |
| `citation` `entail` `facts` `narrative` | citations, entailment, fact and narrative analysis |

### Technical, can machines read the site

| Command | What it does |
| :--- | :--- |
| `llmstxt generate / validate` | llms.txt v2 and llms-full.txt |
| `aipolicy generate` | robots.txt AI rules, Content-Signal and RSL for a chosen stance |
| `featurize audit` | citable-structure scoring, tables, lists, answer-first blocks |
| `publish check` | pre-publish, technical and post-publish checklist |
| `indexnow submit` | notify engines of URL changes |

### Improve and execute, turn findings into change

| Command | What it does |
| :--- | :--- |
| `optimize audit / content / technical / entity / schema / citations / plan` | evidence-backed recommendations |
| `execute plan / inspect / approve / run / status / rollback` | approval-gated changes, nothing ships without a yes |
| `presence audit` | which of 158 high-value directories you are missing from |
| `gap` `passage` `intervene` | content gaps, passage rewriting, interventions |

### Experiment, prove the fix worked

| Command | What it does |
| :--- | :--- |
| `experiment create / run / evaluate / report` | pre-registered experiments, difference-in-differences, placebo |
| `bandit run / report` | multi-armed bandit over optimization strategies |
| `validate` `attribution` | validity checks and conversion attribution |

### Distribute and integrate

| Command | What it does |
| :--- | :--- |
| `export --type ... --format html / markdown / json / csv` | reports in any format |
| `schedule list / add / remove / run` | recurring measurement |
| `api serve` / `mcp serve` | REST API and MCP server, so anything can call Butter |
| `gsc report / queries` | Google Search Console, Bing and GA4 adapters |
| `referral classify / regex` | AI referral traffic from server logs |
| `plugins` / `doctor` / `status` / `providers` | extend and inspect |

---

## Honest by design

Most AEO tools sell you a single confident number. Butter refuses to, on purpose.

- **No fake 0 to 100.** The readiness score is five named components you can audit, never one opaque figure.
- **No invented numbers.** Every figure in a report traces to a saved raw record. If it was not measured, the report says `not measured`.
- **Repeat runs with ranges.** AI answers change run to run, so Butter reports a rate with a confidence interval, never a single yes or no.
- **Search proxy and AI answer stay separate.** They measure different things and are never blended into one number.
- **Blocked is said plainly.** A site that returns 403 to our script is `blocked to our script`, never `blocks AI bots`, unless robots.txt says so.
- **Mock mode is loud.** A run without keys prints `MOCK` on every line, so no one mistakes a demo for a measurement.

This is the difference between a tool that impresses for a moment and one a client can trust for years.

---

## Providers

A provider runs only when it is configured and its key is present. Nothing is called implicitly.

| Provider | Type | Auth |
| :--- | :--- | :--- |
| `mock` | deterministic fixture, zero setup | none |
| `perplexity` | native citations | `PERPLEXITY_API_KEY` |
| `anthropic` | Messages API | `ANTHROPIC_API_KEY` |
| `openai` / `openai_compat` | any chat completions endpoint | `OPENAI_API_KEY` |
| `gemini` | Google Gemini, optional search grounding | `GEMINI_API_KEY` |
| `openrouter` | 300+ models | `OPENROUTER_API_KEY` |
| `groq` | fast inference | `GROQ_API_KEY` |
| `ollama` | local, keyless | none |
| `dataforseo` | SERP and AI Overview | `DATAFORSEO_LOGIN` / `PASSWORD` |
| `searchapi` | consumer SERP | `SEARCHAPI_API_KEY` |
| `brightdata` | consumer SERP | `BRIGHTDATA_API_KEY` |

Model APIs and scraped consumer surfaces are never conflated. Two targets of one engine measure different things, so they are tracked separately and never averaged.

Butter also ships vendored data: **158 platforms** with authority and per-crawler access, and the **AI crawler registry**, extracted CC0 from `deeflect/awesome-geo`.

---

## Install and run

**Prerequisites:** Python 3.11 or newer, and git.

```bash
git clone https://github.com/maximally0/butter
cd butter
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate          # Windows

pip install -e .
```

Verify, then audit a real site:

```bash
butter version                    # butter 0.1.0
butter doctor                     # environment and config health check

butter audit run --domain yourdomain.com \
  --brand "Your Brand" \
  --services "service one,service two" \
  --out ./audit
```

Open `./audit/report.html`. The core is **stdlib-only**, no database or service to stand up, everything runs from one machine.

To fill the AI section with real answers, add one model key (a free Gemini key works). To run the live search proxy, run from a network the search engines do not block, or point Butter at a search backend.

---

## What is next

Butter is young and moving fast. Here is what is built and what is coming.

- **Browser plugin for ChatGPT and Google AI Mode.** Built and off by default, with repeat runs and screenshots. In progress: making it one flag to turn on with a throwaway account.
- **Grounded Gemini answers.** Built, waiting on a free AI Studio key to fill the AI section honestly.
- **A local SearXNG backend.** Planned, so the search proxy works on any network you host it from.
- **More engines.** Perplexity over the web, Claude, Copilot, and Google AI Mode at scale.
- **Per-page audit reports and shareable scorecards.** Planned.
- **A hosted, no-install version.** Planned, for agencies running many clients.
- **Postgres, multi-tenant.** Planned, when a bench of clients forces it beyond the local SQLite store.
- **A plugin marketplace.** The plugin interface exists, the catalog is next.

Want one of these sooner? Open an issue or a PR.

---

## Docs

| Doc | What it covers |
| :--- | :--- |
| [Features](docs/FEATURES.md) | the full index of every command |
| [Operator guide](docs/OPERATOR-GUIDE.md) | how an agency runs an audit, in plain English |
| [Architecture](docs/ARCHITECTURE.md) | engines, data flow, invariants |
| [Decisions](docs/DECISIONS.md) | Python over TS, SQLite over Postgres, licensing |
| [Data model](docs/DATA_MODEL.md) | the full schema |
| [Providers](docs/PROVIDER_SPECIFICATION.md) | the provider contract |
| [CLI](docs/CLI_SPECIFICATION.md) | the full command surface |
| [Prior art](docs/prior-art.md) | every open-source repo studied and what Butter takes from each |
| [Open-source reuse](docs/OPEN_SOURCE_INVENTORY.md) | what was reused, and from where |

---

## Built on the shoulders of open source

Butter studies and borrows from the best of the open AEO and GEO projects: `Auriti-Labs/geo-optimizer-skill` (MIT) for readiness scoring, `elmohq/elmo`, `oneglanse`, `aicw-ai-mentions` and `goose-aeo` for collection and output patterns, `tikendraw/llm-browser` for the browser method, and `searxng/searxng` for search. The full ledger, with what is taken from each and what Butter does differently, is in [docs/prior-art.md](docs/prior-art.md).

---

## License

MIT. Use it, fork it, ship it. Attribution is welcome, not required.

<div align="center">
<br>
<sub>Butter by <b>Paramam</b>. Get discovered.</sub><br>
<sub><a href="https://butter.paramam.works">butter.paramam.works</a> · <a href="https://github.com/maximally0/butter">github.com/maximally0/butter</a></sub>
</div>
