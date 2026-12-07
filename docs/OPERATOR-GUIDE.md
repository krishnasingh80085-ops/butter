# How to run a Butter audit for a client

Plain English. No jargon. This is the page an agency reads before it runs Butter for the first time.

## What Butter does

Butter audits how easily AI assistants can find, read and recommend a business, then writes a report a client can act on. It does four things in one command: reads every page of the client's site, writes the buyer questions people actually type, checks who shows up for those questions, and builds the report.

## Run it once

Install once (Python 3.11 or newer):

```bash
git clone https://github.com/maximally0/butter
cd butter
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

Then, for any client:

```bash
butter audit run --domain clientdomain.com --brand "Client Name" \
  --services "service one,service two,service three" --out ./client-audit
```

Replace the domain, the brand name and the services. The `--services` list is the handful of things the client sells. Butter uses those to write the buyer questions.

It takes a few minutes. It writes three files into `./client-audit`:

- `report.html` and `report.pdf`, the report you send the client.
- `audit-data.json`, every number the report used, so anything can be re-checked.

## What the report contains

- Summary and four key numbers.
- Where the brand shows up in search, per question type.
- What the AI engines say, per engine.
- Competitor share of voice.
- Technical access, schema and trust signals.
- The content gap.
- A ranked fix list with a "done when" check on every line.
- Pages to write, with outlines.
- Copy-paste templates.
- A 30, 60 and 90 day plan.
- A measurement scorecard.
- A plain page on why AI is not recommending the client.
- An honest limits page, always last.

## When the report says "blocked" or "not measured"

Two things need a key or a clean network, and Butter will not fake them:

- Real AI answers. Without a model key the AI section says "blocked: no credentials". Add a Gemini key (free tier) to fill it in.
- The search proxy. Some networks block the free search engines. If the proxy is blocked, the scorecard reads "not measured" and the report says so. Run it from a normal office or home connection, or add a search key.

The site crawl, the schema and entity checks, the score, the questions and the fix list always work with no key.

## Repeat it monthly

Run the same command once a month and keep each `audit-data.json`. Compare the scorecard month to month. That is how you show the work moved the number, not just that you did work.
