# Butter — everything it does

The single index. Grouped by the stage of the workflow it serves, not by module.
The CLI is the interface to all of it.

## 1 · Measure — is the brand showing up?

| Command | What it does |
| :--- | :--- |
| `butter init` | scaffold a brand project (butter.json) |
| `butter prompt add\|list\|rm` | manage the tracked query set |
| `butter competitor add\|list\|rm` | manage competitors to benchmark against |
| `butter run` | collect answers (mock by default, live with keys) |
| `butter report` | visibility, share of voice, position, sentiment, citations |
| `butter measure baseline\|compare\|noise\|confidence\|report` | Wilson CIs, noise floor, n-gating |
| `butter plan sample` | how many prompts/draws/days to detect a change (in build) |
| `butter calibrate run` | prove the CIs are honest (in build) |

## 2 · Experiment — did the change actually work?

| Command | What it does |
| :--- | :--- |
| `butter experiment create\|list\|inspect\|run\|evaluate\|report` | pre-registered experiments, DiD/ITS, placebo, verdicts |
| `butter bandit run\|report` | multi-armed bandit over optimization strategies (in build) |

## 3 · Understand — why is it showing up (or not)?

| Command | What it does |
| :--- | :--- |
| `butter research discover\|industry\|competitors\|prompts\|sources\|topics\|opportunities\|report` | market, prompt and opportunity discovery |
| `butter community mine` | real buyer questions from Reddit/Quora (in build) |
| `butter entity audit\|resolve\|graph\|inspect\|schema\|validate\|generate` | entity resolution + Schema.org JSON-LD |
| `butter product audit\|schema\|feed\|ucp` | product entities + agentic-commerce readiness (in build) |

## 4 · Technical / AX — can machines read the site?

| Command | What it does |
| :--- | :--- |
| `butter ax crawl\|audit\|agents\|robots\|sitemap\|structured-data\|crawler-logs\|coverage\|report` | technical discoverability |
| `butter crawl` | same-origin BFS crawl |
| `butter crawlers report` | which of 25 AI crawlers robots.txt allows/blocks |
| `butter aipolicy generate` | robots.txt AI rules + Content-Signal + RSL for a stance |
| `butter llmstxt generate\|validate` | llms.txt v2 + llms-full.txt |
| `butter seen audit` | 41-item SEEN audit (Structure/Evidence/Entity/Notability) |
| `butter score` | decomposable GEO score (5 components, never opaque) |
| `butter featurize audit` | citable-structure scoring (tables/lists/answer-first) (in build) |
| `butter publish check` | pre-publish / technical / post-publish checklist (in build) |

## 5 · Improve & execute — turn findings into change

| Command | What it does |
| :--- | :--- |
| `butter optimize audit\|content\|technical\|entity\|schema\|citations\|opportunities\|recommendations\|plan` | evidence-backed recommendations |
| `butter execute plan\|inspect\|approve\|run\|status\|rollback` | approval-gated changes |
| `butter presence audit` | which of 158 high-value directories you're missing from |

## 6 · Integrate & distribute

| Command | What it does |
| :--- | :--- |
| `butter export --type … --format html\|markdown\|json\|csv` | reports |
| `butter schedule list\|add\|remove\|run` | recurring measurement |
| `butter plugins list\|install` | plugin architecture |
| `butter api serve` | REST API |
| `butter mcp serve` | MCP server |
| `butter gsc report\|queries` | GSC / Bing / GA4 adapters (in build) |
| `butter referral classify\|regex` | AI referral tracking |
| `butter indexnow submit` | notify engines of URL changes |
| `butter doctor\|status\|config\|version\|providers` | system health |

## Providers

`mock` · `perplexity` · `anthropic` · `openai`/`openai_compat` · `gemini` ·
`openrouter` · `groq` · `ollama` (local) · `dataforseo` · `searchapi` · `brightdata`.

## Vendored data

`butter.data` — 158 platforms (with authority + per-crawler access) and 25 AI
crawlers, extracted CC0 from `deeflect/awesome-geo`.

## The through-line

`init → run → report` gives you a number. `measure/calibrate/plan` make it
defensible. `research/entity/ax/seen/score/presence` explain the why. `optimize/
execute/publish` turn it into action. `api/mcp/export` let anything else use it.
