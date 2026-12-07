# Prior art for Butter

One line per repo from section 5 of the build prompt: what it does, what Butter should take, what Butter should do differently. Read on 7 December 2026. Star counts and licenses as seen that day. Butter's edge everywhere is honest statistics (repeat runs, ranges, saved raw data), not rebuilding collectors.

## AI visibility trackers

- **elmohq/elmo** (813 stars, MIT). Open source AEO/GEO tracking across ChatGPT, Claude, Perplexity and Gemini, with a web app. Take: how it organises answer collection and presents "visibility". Differ: Butter leads with calibrated statistics and a cited audit, not a dashboard of single samples.
- **danishashko/geo-aeo-tracker** (340, MIT). Self-hosted AI visibility tracker and AEO checker. Take: the clean question-set structure and simple scoring screen. Differ: every Butter number carries a sample size and a range.
- **ankit373/citegeo** (3, MIT). Self-hosted GEO tracker built around citations. Take: citation-first framing. Differ: pair citations with the search proxy so we can say where the citation came from.
- **eduardmur/ai-visibility-tracker** (1, MIT). One Vercel AI Gateway key, one-click deploy. Take: the single-key simplicity for a first run. Differ: Butter must also work with zero paid keys.
- **Open-Source-SEO-Tools/ai-visibility-tracker** (7, AGPL-3.0). Self-hosted brand and citation tracker. Read only: AGPL, so study the approach and write our own.
- **hellowalt/aeo-radar** (26, MIT) and **alanfeng99/aeo-radar** (0, MIT). Two repos, same name, AEO monitors. Take: the recurring monitor loop. Differ: fold monitoring into Butter's scheduler with saved baselines.
- **redemptia/redemptia** (1, MIT). AEO/GEO helper. Low signal at this size, skip.
- **oneglanse/oneglanse** (275, MIT). AI visibility, AEO and GEO tracker across engines. Take: the multi-engine prompt matrix layout.
- **jakubsuchy/traceaio** (15, Apache-2.0). Research, monitor and action LLM search visibility. Take: the "action" layer that turns findings into tasks.
- **aichatwatch/aicw-ai-mentions** (25, MIT). CLI and MCP server that tracks mentions across ChatGPT, Claude, Gemini, Grok. Take: CLI plus MCP exposure, and the mention-detection idea.
- **gooseworks-ai/goose-aeo** (32, MIT). AEO toolkit (CLI and dashboard) built for agents like Claude Code. Take: being callable by an agent.
- **opencited/opencited** (2, no license). Open source AEO. No license, so read only, take nothing.
- **ansvisor/ansvisor** (267, MIT). AI marketing platform for AI search. Take: the "win in AI answers" framing of output.
- **beenruuu/Mentha** (25, MIT). AEO/GEO platform that audits and optimises conversational visibility. Take: auditing whole conversations, not single prompts.
- **IliasSami/prism-geo** (1, MIT). Self-hosted GEO/AEO tracker. Low signal, skip.
- **pupok462/open-geo** (32, MIT). Measures whether a brand shows up in AI answers. Take: the simplest possible presence check as a first slice.

## Site audit

- **Auriti-Labs/geo-optimizer-skill** (1,457, MIT). The GEO engine behind GeoReady. Scores any site 0 to 100 for AI readiness and runs audit, access, perception, lint, fanout and schema checks. This is the tool that produced the Compass 77 and 74.3 scores. Integrate it (`pip install geo-optimizer-skill`), do not rewrite it.

## Browser automation of AI sites

- **tikendraw/llm-browser** (0, no license). Drives Claude, ChatGPT and Gemini from the terminal using free browser accounts, with network interception plus a DOM fallback. Take: the method (persistent profile, SSE capture, DOM polling, stabilise before reading). No license, so reimplement, do not copy.
- **academici/perplexity-web-mcp** (0, MIT). Perplexity over a web session as an MCP server. Take: the web-session pattern for engines with no free API.
- **jeffrey-nz/browser-ai-bridge** (12, MIT). Uses ChatGPT, Gemini, Grok, DeepSeek, Copilot, Mistral and Perplexity through a browser. Take: the multi-engine bridge shape for the optional plugin.

## Search and data

- **searxng/searxng** (40,277, AGPL-3.0). Self-hosted metasearch that fronts Bing, DuckDuckGo and Brave. Use it as a running service for the search proxy. Do not embed its code; AGPL.
- **commoncrawl.org** (site, not a repo). Free web archive. Use the CDX index API to check whether the client's and competitors' pages sit in the data models train on, without downloading the whole crawl.
