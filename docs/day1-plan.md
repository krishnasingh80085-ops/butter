# Butter: Day 1 plan

Written 7 December 2026, before any new code. This is the read and assess step from section 4 of the build prompt. It lists what Butter does today, what is thin, the gap against the manual Compass audit, and the build order for days 2 to 7. The prompt says to send this back before writing code, so this file is the checkpoint.

## 1. What Butter is today, measured

The repo has breadth. 15,238 lines of Python, 54 test files, 68 top level commands in one package `butter/`. The command surface already covers a lot: crawl, ax, seen (41 item audit), score, crawlers (27 bot table), presence (158 directories), llmstxt, indexnow, referral, measure (Wilson and bootstrap), plan (sample size), calibrate, experiment, gsc, community, reporting, api, mcp, sched.

Breadth is not the problem. Trust is. I ran the deterministic commands on compassvisas.com on 7 December 2026 to see what they actually return:

| Command | Result | Verdict |
|---|---|---|
| `butter crawlers report` | 27 AI crawlers listed, all allowed, honestly labelled "robots.txt only, live HTTP not checked" | Real and useful |
| `butter seen audit` | 26/41 (Entity 5/11 weakest, Structure 10/10) | Real and deterministic |
| `butter score` | 100.0/100 on every component | Broken. A placeholder, not a measurement. |
| `butter run` | Mock provider | Fake numbers in the quick start |

The `score` command is the most misleading thing in the repo. It prints a perfect 100 while the real GEO Optimizer scores Compass at 77 on the homepage and 74.3 across 58 pages. A client who sees 100 gets lied to. This gets fixed first.

There is no reporter that emits a client document. `report` prints terminal metrics. There is no search-proxy runner (top 10 live results per question) and no AI-answer collector for ChatGPT or Google AI Mode wired for real use.

## 2. The target to reproduce (manual Compass audit, 7 December 2026)

These are the numbers from the hand-built audit. Butter has to match them or explain every gap. They are a target, not truth: search shifts by day and place, and each question was run once.

- 80 buyer questions across 8 intents, 10 each.
- Compass in the top 10 for 12 of 80 questions, top 3 for 7 of 80. About 15 percent presence, 7 percent share of voice against the leader.
- 0 of 10 "best lawyer" questions and 0 of 10 "cost" questions have Compass in the top 10.
- Visibility points by weighted rank: manifestlaw 277, beyondborderglobal 196, gojumpstart 113, Compass 104 (4th), tryalma 93.
- Google AI Mode cited Compass on 7 of 24 questions. ChatGPT (logged out, web search on) mentioned Compass on 0 of 24.
- All 58 sitemap URLs return 200. GEO Optimizer: homepage 77, average 74.3. Competitors 69 to 87.
- Robots allows all 27 AI crawlers. No llms.txt, no ai.txt, no RSS. No WebSite schema. sameAs is only LinkedIn and X. No Person or Review schema. Article schema on 24 of 24 blog posts.
- 135 of 255 images have no alt text. 3 posts have more than one H1. 8 of 11 /topic/ hub pages are under 320 words.
- 8 of 12 competitor sites checked have an llms.txt. Compass does not.

## 3. Gap: Butter today against each step

| Step in the manual method | Target | Butter today | What to build |
|---|---|---|---|
| 1. 80 questions, 8 intents | hand written | no site-driven generator | `butter questions`, reads the site, saves an editable file |
| 2. Search proxy, top 10 per question | hand run | none | `butter proxy` over SearXNG / DuckDuckGo / Brave, saves raw |
| 3. Real AI answers (ChatGPT, AI Mode) | 7/24, 0/24 | none | optional browser plugin plus free Gemini grounded |
| 4. Competitor profiling | 12 sites | partial (research, entity) | wire to proxy output, add llms.txt / schema / pricing checks |
| 5. Full site crawl | 58 pages | `crawl`, `ax` exist | consolidate, add per-page flags |
| 6. Schema and entity checks | manual | `entity`, `ax structured-data` | add sameAs audit and cross-page consistency |
| 7. 12 ranked fixes | manual | `optimize` partial | render as 12 fixes with done-when checks |
| 8. 14 pages to write | manual | none | outline generator tied to absent questions |
| 9. Templates | yes | `llmstxt` only | add WebSite, Person, cost page, hub skeleton |
| 10. Six-metric scorecard | manual | `measure` stats exist | wire to the report |
| 11. Why-not-recommended page | manual | none | new report section |
| 12. 30/60/90 roadmap | manual | none | new report section |
| 13. Honest limits page | manual | none | new report section, always last |

## 4. What is genuinely thin

1. `score` is a fake 100. Fix or replace with a real GEO Optimizer integration.
2. No real data path. `run` is mock, there is no search proxy, and no AI collectors are wired.
3. No client document. No PDF or HTML report, only terminal text.
4. No repeat-runs-with-range harness against a real engine. The manual audit ran each question once; this is its biggest weakness and Butter's clearest win.
5. Entity consistency is not implemented: cross-page and cross-profile fact mismatches are not detected.

## 5. Prior art verdict

Full ledger in `docs/prior-art.md`. The short version:

- Integrate `geo-optimizer-skill` (MIT) for readiness scoring. Do not rewrite it.
- Run SearXNG (AGPL) as a service for the search proxy. Do not embed its code.
- Take the method from `llm-browser` for ChatGPT and AI Mode (no license, so reimplement). Use free Gemini grounded from AI Studio as the safer engine, and Ollama or OpenRouter free models as the judge.
- Read elmo, oneglanse, aicw and goose-aeo for collection and output patterns. Butter's edge is honest statistics, not another collector.

## 6. Build order, days 2 to 7

- **Day 2, deterministic truth.** Replace the fake `score` with the geo-optimizer integration. Crawl all 58 pages and flag thin pages, multiple H1s, missing alt, missing dates or authors. Add sameAs and entity consistency checks. This alone reproduces the site-side targets: 77 and 74.3, 58/58 at 200, 135/255 alt, 8/11 thin hubs, 27 crawlers.
- **Day 3, questions and proxy.** `butter questions` from the site, 8 intents, saved and editable. `butter proxy` over SearXNG and DuckDuckGo and Brave. Reproduce 12/80 presence, 7/80 top 3, 0/10 best lawyer and 0/10 cost, and the visibility points with manifest 277 down to Compass 104.
- **Day 4, AI answers and judge.** Browser plugin for ChatGPT (logged out, web search on) and Google AI Mode, with screenshots, timestamps and 3 repeats. Free Gemini grounded. Ollama or OpenRouter free judge to label mentioned, recommended or cited.
- **Day 5, competitor profiling.** Wire the top competitors to the proxy, geo-optimizer, and their llms.txt, schema and pricing checks. Produce the competitor table and gap matrix.
- **Day 6, report generator.** HTML to PDF with the scorecard, gap table, why-not-recommended page, 12 fixes, 14 pages with outlines, templates, the 30/60/90 roadmap, and honest limits as the last page. Mock mode prints MOCK on every line.
- **Day 7, the Compass run.** Run end to end, diff against the manual targets, explain every difference, add the run as an example with permission, and write the one page plain English operator guide for a non technical agency.

## 7. Decisions needed before I write code

1. Search proxy for v1: run a local SearXNG in Docker, or start with direct DuckDuckGo and Brave fetches? Direct is faster to stand up; SearXNG ages better.
2. Real AI answers: is a throwaway ChatGPT account acceptable for the optional browser plugin (slow, against their terms, may be rate limited), with free Gemini grounded as the safe default? The other route is paying for one key.
3. Replace the fake `score` with `geo-optimizer-skill` as a dependency? I recommend yes. It is MIT and it is the tool the manual audit already used.
4. Permission to store the Compass AI answers in the repo as the worked example, or keep it anonymised?

My recommendation: say yes to 3 now, and let me do Day 2 first because it is free, deterministic, and already reproduces a real slice of the target. Then we decide the proxy and the browser plugin on real output, not on a plan.
