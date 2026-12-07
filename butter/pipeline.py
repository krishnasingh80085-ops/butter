"""Audit pipeline — chains the four stages into one command.

    audit = site_audit.audit_site(domain)
    qs    = questions.generate(domain, audit=audit)
    px    = proxy.run(qs, domain, backend)
    ai    = collect_ai.collect(ai_questions, brand_names=..., ...)
    comps = competitor_profile.profile(top_domains, proxy_aggregate=px["aggregate"])
    data  = assemble(...)              # ReportData, see butter/contracts.py
    out   = report_build.build(data, out_dir)

This is the orchestrator's module. It owns the wiring and the editorial
derivations (fixes, pages to write, scorecard, roadmap, why-not-recommended,
limits). Every number comes from a prior stage; nothing here is invented.

CLI:
    butter audit site  --domain d
    butter audit questions --domain d [--out q.json]
    butter audit proxy --questions q.json --domain d [--backend ddg]
    butter audit competitors --domain d [--domains a.com,b.com]
    butter audit run --domain d [--brand NAME] [--services a,b] [--backend ddg]
                      [--out DIR] [--no-pdf] [--max-pages N] [--no-proxy]
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import sys
import urllib.request
from pathlib import Path

from . import site_audit, questions, proxy, search_backends, collect_ai, competitor_profile, report_build

UA = "ButterAEO/0.1 (+https://butter.local/bot)"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _now() -> str:
    return _dt.date.today().isoformat()


def _norm(domain: str) -> str:
    d = (domain or "").strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0].split(":")[0]
    return d.removeprefix("www.")


def _empty_proxy(n: int, backend: str, note: str = "") -> dict:
    agg = {"presence": 0, "presence_n": n, "top3": 0, "top3_n": n,
           "per_intent": {}, "share_of_voice": [], "source_map": []}
    if note:
        agg["note"] = note
    return {"backend": backend, "questions": [], "aggregate": agg}


def _empty_ai(engines, note: str = "not run") -> dict:
    return {"engines": list(engines), "runs": 0, "answers": [],
            "aggregate": {"per_engine": {}, "competitor_counts": {}, "blocked": note},
            "mock": True}


def _subset_by_intent(qs: list[dict], per_intent: int = 3) -> list[dict]:
    seen: dict[str, int] = {}
    out = []
    for q in qs:
        i = q.get("intent", "other")
        if seen.get(i, 0) < per_intent:
            out.append(q)
            seen[i] = seen.get(i, 0) + 1
    return out


def _check_llms(domain: str, timeout: int = 8) -> bool:
    url = f"https://{_norm(domain)}/llms.txt"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(2048).decode("utf-8", "replace")
            head = body.lstrip().lower()
            return r.status == 200 and len(body) > 20 and not head.startswith("<!doctype") and "<html" not in head
    except Exception:
        return False


def _has_pricing_page(audit: dict) -> bool:
    for p in audit.get("pages", []):
        blob = (p.get("url", "") + " " + p.get("title", "") + " " + p.get("desc", "")).lower()
        if any(k in blob for k in ("pricing", "cost", "fees", "/fee")):
            return True
    return False


# --------------------------------------------------------------------------- #
# derivations (editorial, from real numbers)
# --------------------------------------------------------------------------- #

def derive_fixes(audit: dict, px: dict, comps: list[dict], llms_ok: bool) -> list[dict]:
    site = audit.get("site", {})
    agg = px.get("aggregate", {})
    per = agg.get("per_intent", {})
    fixes: list[dict] = []

    def add(finding, action, impact, priority, owner, effort, kpi, done_when):
        fixes.append({"n": 0, "finding": finding, "action": action, "impact": impact,
                      "priority": priority, "owner": owner, "effort": effort,
                      "kpi": kpi, "done_when": done_when})

    thin = site.get("thin_pages", [])
    miss_alt = site.get("images_missing_alt", 0)
    multi = site.get("multi_h1_pages", [])
    schema_inv = site.get("schema_inventory", {})

    if per.get("best_lawyer", {}).get("presence", 0) == 0:
        add("No page answers the 'best lawyer / firm' question",
            "Publish a best-firm page built on real selection criteria, not self-claims",
            "Captures the highest-intent choice question", "Critical", "Paramam", "3-4 days",
            "Presence on best-lawyer prompts", "Client appears in top 10 for best-lawyer prompts")
    if per.get("cost", {}).get("presence", 0) == 0 and not _has_pricing_page(audit):
        add("No published pricing and no cost question answered",
            "Publish a cost page with flat fees or ranges per service",
            "Wins the cost question, removes a conversion blocker", "Critical", "Client", "2-3 days",
            "Rank/citations on cost prompts", "Cost page live and ranking")
    if thin:
        add(f"{len(thin)} thin category hub pages", 
            "Expand each hub to a full category guide with an FAQ and a comparison table",
            "Turns dead hubs into category owners", "Critical", "Paramam", "1 week",
            "Hub visibility", "No hub under 320 words")
    if not llms_ok:
        add("No llms.txt", "Ship llms.txt and llms-full.txt",
            "Cleaner agent access", "Medium", "Paramam", "1 hour",
            "200 on /llms.txt", "/llms.txt returns text")
    if miss_alt:
        add(f"{miss_alt} images without alt text", "Add descriptive alt text to every image",
            "Accessibility plus machine readability", "Medium", "Paramam", "3-4 hours",
            "Alt coverage", "0 images missing alt")
    if "Organization" not in schema_inv or "WebSite" not in schema_inv:
        add("Organization or WebSite schema missing", "Add Organization and WebSite schema with sameAs breadth",
            "Stronger knowledge-graph identity", "Medium", "Paramam", "half day",
            "Schema present", "Organization + WebSite on every page")
    if multi:
        add(f"{len(multi)} pages with more than one H1", "Merge duplicate H1s",
            "Cleaner structure for extraction", "Low", "Paramam", "2 hours",
            "Zero multi-H1 pages", "0 pages with multiple H1")
    # competitor llms presence
    comp_llms = sum(1 for c in comps if c.get("llms_txt_ok"))
    if comp_llms and not llms_ok:
        add(f"{comp_llms} competitors publish llms.txt, the client does not",
            "Match competitor agent-facing files", "Parity with rivals", "Medium", "Paramam", "1 hour",
            "llms.txt live", "/llms.txt returns text")

    # rank: Critical < High < Medium < Low
    order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    fixes.sort(key=lambda f: order.get(f["priority"], 9))
    for i, f in enumerate(fixes, 1):
        f["n"] = i
    return fixes


def derive_pages(qs: list[dict], px: dict, comps: list[dict], domain: str) -> list[dict]:
    per = px.get("aggregate", {}).get("per_intent", {})
    sov = px.get("aggregate", {}).get("share_of_voice", [])
    top3 = [s["domain"] for s in sov[:3] if s.get("domain")]
    pages = []

    def add(title, question, outline):
        pages.append({"title": title, "question": question,
                      "who_ranks_top3": top3, "outline": outline})

    if per.get("best_lawyer", {}).get("presence", 0) == 0:
        add("How to choose an immigration lawyer for your visa",
            "best immigration lawyer for startup founders",
            ["What to look for (case volume, visa-type focus, named attorney)",
             "Questions to ask before you sign", "Red flags", "How to compare firms", "CTA"])
    if per.get("cost", {}).get("presence", 0) == 0:
        add("What a visa lawyer costs: flat fees and ranges",
            "how much does an O-1 visa lawyer cost",
            ["Filing fees vs legal fees", "Flat fee table by visa type", "What changes the price",
             "Payment options", "Free assessment CTA"])
    if per.get("comparison", {}).get("presence", 0) == 0:
        add("O-1 vs EB-1A: which fits a founder",
            "O-1 vs EB-1A which is better for founders",
            ["Side-by-side table", "Timeline and cost", "Who qualifies for each", "How to choose"])
    if per.get("howto", {}).get("presence", 0) == 0:
        add("O-1 visa evidence checklist",
            "O-1 visa evidence checklist",
            ["The 8 criteria", "What counts as evidence", "Common mistakes", "Downloadable checklist"])
    if per.get("news", {}).get("presence", 0) == 0:
        add("H-1B policy changes and your backup plan",
            "H-1B $100,000 fee alternatives",
            ["What changed", "Who is affected", "O-1 and NIW alternatives", "Next steps"])
    if not pages:
        add("Role-specific landing page",
            "visa for my role",
            ["Who it is for", "Criteria", "Proof points", "FAQ", "CTA"])
    return pages[:14]


def derive_scorecard(px: dict, ai: dict) -> list[dict]:
    agg = px.get("aggregate", {})
    measured = bool(px.get("questions"))
    ranks = [q.get("client_rank") for q in px.get("questions", []) if q.get("client_rank")]
    avg_pos = round(sum(ranks) / len(ranks), 1) if ranks else None
    per_engine = ai.get("aggregate", {}).get("per_engine", {})
    cite = "not measured"
    if per_engine:
        parts = []
        for eng, d in per_engine.items():
            parts.append(f"{eng} {d.get('cited', 0)}/{d.get('n', 0)}")
        cite = ", ".join(parts) if parts else "not measured"
    lead = agg.get("share_of_voice", [{}])
    lead_pts = lead[0].get("points") if lead else None
    return [
        {"metric": "Prompt coverage", "baseline": (f"{agg.get('presence',0)}/{agg.get('presence_n',0)}" if measured else "not measured (proxy blocked)"), "target_day90": "proposed: +50% coverage"},
        {"metric": "Share of voice vs leader", "baseline": (f"{agg.get('share_ratio','?')}" if agg.get("share_ratio") else f"{lead_pts if lead_pts is not None else 'not measured'} pts to leader"), "target_day90": "proposed: close the gap by half"},
        {"metric": "Citation in AI answers", "baseline": cite, "target_day90": "proposed: measured monthly, up and to the right"},
        {"metric": "Average position when present", "baseline": str(avg_pos) if avg_pos else "not measured", "target_day90": "proposed: top 3"},
        {"metric": "Entity accuracy", "baseline": "not measured", "target_day90": "facts consistent across web"},
        {"metric": "Content coverage (thin hubs)", "baseline": "see found issues", "target_day90": "0 thin hubs"},
    ]


def derive_roadmap(fixes: list[dict], pages: list[dict]) -> dict:
    critical = [f["action"] for f in fixes if f["priority"] == "Critical"]
    medium = [f["action"] for f in fixes if f["priority"] in ("High", "Medium")]
    page_titles = [p["title"] for p in pages[:4]]
    return {
        "30": (critical or ["Ship llms.txt, schema, alt text"]) + page_titles,
        "60": medium or ["Publish the next set of pages and claim third-party profiles"],
        "90": ["Remeasure against the baseline", "Compare share of voice to competitors"],
    }


def derive_why_not(audit: dict, px: dict, comps: list[dict]) -> list[str]:
    agg = px.get("aggregate", {})
    per = agg.get("per_intent", {})
    why = []
    if per.get("best_lawyer", {}).get("presence", 0) == 0:
        why.append("When someone asks who the best lawyer is, no page of yours answers that question, so the engines name the firms that do.")
    if per.get("cost", {}).get("presence", 0) == 0:
        why.append("When someone asks what it costs, competitors publish real numbers and you do not, so they get cited.")
    thin = audit.get("site", {}).get("thin_pages", [])
    if thin:
        why.append(f"{len(thin)} of your category pages are too thin to be the best answer for their topic.")
    sov = agg.get("share_of_voice", [])
    if sov and sov[0].get("domain"):
        why.append(f"The leader ({sov[0]['domain']}) shows up far more often than you in the sources the answers are built from.")
    if comps:
        with_llms = sum(1 for c in comps if c.get("llms_txt_ok"))
        if with_llms:
            why.append(f"{with_llms} competitors publish an llms.txt so AI tools can read them cleanly. You do not.")
    if not why:
        why.append("Not enough measured data yet to name the reasons. Run the full audit with a search backend.")
    return why


def default_templates(domain: str, brand: str) -> dict:
    d = _norm(domain)
    website_schema = json.dumps({
        "@context": "https://schema.org", "@type": "WebSite", "name": brand,
        "url": f"https://{d}/",
        "@id": f"https://{d}/#website",
    }, indent=2)
    person_schema = json.dumps({
        "@context": "https://schema.org", "@type": "Person", "name": "Full Name",
        "jobTitle": "Director of Legal", "worksFor": {"@type": "Organization", "name": brand},
        "sameAs": ["https://www.linkedin.com/in/..."],
    }, indent=2)
    llms_txt = (f"# {brand}\n\n> One line on what {brand} does and who it serves.\n\n"
                f"## Key pages\n- [Home](https://{d}/): summary\n- [Services](https://{d}/): what we do\n"
                f"- [Pricing](https://{d}/pricing): fees or ranges\n- [Contact](https://{d}/contact)\n")
    cost_page = ("# What it costs\n\nProposed skeleton. Mark as proposed until verified.\n\n"
                 "## Government fees vs legal fees\n## Flat fee by service\n## What changes the price\n## Payment options\n")
    hub = ("# Category guide\n\nProposed skeleton.\n\n## Who this is for\n## Criteria\n"
           "## Comparison table\n## FAQ\n## Next step\n")
    return {"llms_txt": llms_txt, "website_schema": website_schema, "person_schema": person_schema,
            "cost_page": cost_page, "hub": hub}


def default_limits() -> list[str]:
    return [
        "Search results are a search proxy, not Google itself. They vary by place and time.",
        "Each question was run once unless repeats were requested. A single run is a snapshot.",
        "Not measured: Perplexity, Claude, the Gemini app, and real AI referral traffic without analytics access.",
        "Source panels are not always captured by the engines.",
        "Day 90 targets are proposals, not forecasts.",
        "Sites that return 403 to our script are shown as blocked to our script, not as blocking AI bots.",
    ]


# --------------------------------------------------------------------------- #
# assemble + run
# --------------------------------------------------------------------------- #

def assemble(brand, domain, audit, px, ai, comps, llms_ok) -> dict:
    return {
        "brand": brand, "domain": _norm(domain), "date": _now(), "mock": False,
        "site_audit": audit, "proxy": px, "ai": ai, "competitors": comps,
        "fixes": derive_fixes(audit, px, comps, llms_ok),
        "pages_to_write": derive_pages([], px, comps, domain),
        "templates": default_templates(domain, brand),
        "scorecard": derive_scorecard(px, ai),
        "roadmap": derive_roadmap(derive_fixes(audit, px, comps, llms_ok), derive_pages([], px, comps, domain)),
        "why_not_recommended": derive_why_not(audit, px, comps),
        "limits": default_limits(),
    }


def run_audit(domain, brand=None, services=None, max_pages=200, proxy_backend="ddg",
              do_proxy=True, do_ai=True, engines=("gemini",), runs=1, out_dir="audit_out",
              use_pdf=True, delay=0.0, competitor_domains=None, log=print) -> dict:
    brand = brand or _norm(domain)
    client = _norm(domain)
    log(f"[audit] crawling {domain} ...")
    audit = site_audit.audit_site(domain, max_pages=max_pages, delay=delay)
    log(f"[audit] {audit['site'].get('page_count',0)} pages, ready score {audit['site'].get('ready_score')}")

    qs = questions.generate(domain, services=services, audit=audit)
    log(f"[audit] {len(qs)} buyer questions across 8 intents")

    if do_proxy:
        try:
            backend = search_backends.get_backend(proxy_backend)
            # Probe once so a backend that is blocked from this host fails fast
            # instead of hanging for N questions x timeout.
            if qs:
                backend.search(qs[0]["prompt"], limit=1)
            log(f"[audit] search proxy via {proxy_backend} ...")
            px = proxy.run(qs, client, backend, delay=delay)
        except Exception as e:
            px = _empty_proxy(len(qs), proxy_backend, note=f"search backend blocked: {e}")
            log(f"[audit] proxy blocked: {e}")
    else:
        px = _empty_proxy(len(qs), "none", note="proxy skipped")
    log(f"[audit] presence {px['aggregate'].get('presence')}/{px['aggregate'].get('presence_n')}")

    # competitors from share of voice
    sov = px.get("aggregate", {}).get("share_of_voice", [])
    if competitor_domains:
        top_domains = list(competitor_domains)
    else:
        top_domains = [s["domain"] for s in sov[:12] if s.get("domain") and client not in s.get("domain", "")]
    comps = competitor_profile.profile(top_domains, proxy_aggregate=px.get("aggregate")) if top_domains else []
    log(f"[audit] profiled {len(comps)} competitors")

    # AI answers (degrades to blocked with no key)
    ai_qs = _subset_by_intent(qs, 3)
    brand_names = [brand] + ([client] if client != brand else [])
    comp_names = [c.get("domain", "").split(".")[0] for c in comps if c.get("domain")]
    if do_ai:
        try:
            ai = collect_ai.collect(ai_qs, engines=engines, runs=runs,
                                    brand_names=brand_names, competitor_names=comp_names,
                                    out_dir=str(Path(out_dir) / "answers"))
        except Exception as e:
            ai = _empty_ai(engines, note=f"collect failed: {e}")
    else:
        ai = _empty_ai(engines, note="ai collection skipped")

    llms_ok = _check_llms(client)
    data = assemble(brand, domain, audit, px, ai, comps, llms_ok)

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    data_path = Path(out_dir) / "audit-data.json"
    data_path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    log(f"[audit] data saved to {data_path}")

    report = report_build.build(data, out_dir, use_pdf=use_pdf)
    log(f"[audit] report: {report.get('html')} | pdf: {report.get('pdf')}")
    return {"data": data, "data_path": str(data_path), "report": report}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_site(args) -> int:
    a = site_audit.audit_site(args.domain, max_pages=args.max_pages, delay=args.delay)
    if args.json:
        print(json.dumps(a, indent=1))
    else:
        s = a["site"]
        print(f"site audit — {a['domain']}")
        print(f"  pages            {s.get('page_count')}")
        print(f"  ready score      {s.get('ready_score')}/100")
        print(f"  images no alt    {s.get('images_missing_alt')}/{s.get('images')}")
        print(f"  thin pages       {len(s.get('thin_pages', []))}")
        print(f"  multi-h1 pages   {len(s.get('multi_h1_pages', []))}")
    return 0


def cmd_questions(args) -> int:
    qs = questions.generate(args.domain, services=(args.services.split(",") if args.services else None))
    if args.out:
        questions.save(qs, args.out)
        print(f"wrote {len(qs)} questions to {args.out}")
    else:
        print(json.dumps(qs, indent=1))
    return 0


def cmd_proxy(args) -> int:
    qs = questions.load(args.questions)
    backend = search_backends.get_backend(args.backend)
    px = proxy.run(qs, _norm(args.domain), backend)
    print(json.dumps(px, indent=1))
    return 0


def cmd_competitors(args) -> int:
    doms = [d.strip() for d in (args.domains or "").split(",") if d.strip()]
    comps = competitor_profile.profile(doms)
    print(json.dumps(comps, indent=1))
    return 0


def cmd_run(args) -> int:
    services = [s.strip() for s in args.services.split(",")] if args.services else None
    res = run_audit(args.domain, brand=args.brand, services=services,
                    max_pages=args.max_pages, proxy_backend=args.backend,
                    do_proxy=not args.no_proxy, use_pdf=not args.no_pdf,
                    out_dir=args.out, delay=args.delay)
    print(f"html: {res['report'].get('html')}")
    print(f"pdf:  {res['report'].get('pdf')}")
    return 0


def register(sub) -> None:
    ap = sub.add_parser("audit", help="full AEO audit: crawl, questions, proxy, competitors, report")
    asub = ap.add_subparsers(dest="audit_cmd", metavar="CMD")

    s = asub.add_parser("site", help="crawl a site and score readiness")
    s.add_argument("--domain", required=True); s.add_argument("--max-pages", type=int, default=200)
    s.add_argument("--delay", type=float, default=0.0); s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_site)

    q = asub.add_parser("questions", help="generate buyer questions")
    q.add_argument("--domain", required=True); q.add_argument("--services"); q.add_argument("--out")
    q.set_defaults(func=cmd_questions)

    p = asub.add_parser("proxy", help="run the search proxy over saved questions")
    p.add_argument("--questions", required=True); p.add_argument("--domain", required=True)
    p.add_argument("--backend", default="ddg"); p.set_defaults(func=cmd_proxy)

    c = asub.add_parser("competitors", help="profile competitor domains")
    c.add_argument("--domain", required=True); c.add_argument("--domains", default="")
    c.set_defaults(func=cmd_competitors)

    r = asub.add_parser("run", help="run the whole audit and build the report")
    r.add_argument("--domain", required=True); r.add_argument("--brand")
    r.add_argument("--services"); r.add_argument("--backend", default="ddg")
    r.add_argument("--out", default="audit_out"); r.add_argument("--no-pdf", action="store_true")
    r.add_argument("--no-proxy", action="store_true"); r.add_argument("--max-pages", type=int, default=200)
    r.add_argument("--delay", type=float, default=0.0)
    r.set_defaults(func=cmd_run)


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    from .cli import build_parser
    args = build_parser().parse_args(argv)
    return getattr(args, "func", lambda a: 1)(args)


if __name__ == "__main__":
    sys.exit(main())
