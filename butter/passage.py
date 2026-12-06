"""Passage-level optimization + citation-gap content briefs. Owner: agent D.

Instead of 'improve your pricing page', emit page+section-level changes with the
prompt cluster and evidence; and turn citation gaps into full content briefs
(page, intent, questions, claims, evidence, structure, citations, success
criteria).

CLI: butter passage [--json] · butter brief [--json].
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from .config import load_project, slugify
from .db import Store
from .models import strip_scheme
from .recommend import load_recommendations

_STOP = {"the", "and", "for", "with", "that", "what", "best", "how", "to",
         "your", "you", "are", "which", "this", "from", "why", "can", "does",
         "vs", "versus", "most", "good", "top", "our", "their", "its", "need",
         "a", "an", "of", "in", "on", "is"}


def _slug(s: str) -> str:
    return slugify(s) or "resource"


def _cluster_for(text: str) -> str:
    """Coarse prompt cluster label derived from the dominant tokens."""
    words = [w for w in re.findall(r"[a-z]{3,}", (text or "").lower())
             if w not in _STOP]
    return "-".join(words[:3]) if words else "general"


def _site(project) -> str:
    brand_domains = project.brand_domains()
    return next(iter(sorted(brand_domains)), strip_scheme(project.website) or project.id)


def _page_section(rec: dict, site: str) -> tuple[str, str]:
    kind = rec.get("kind") or "content"
    evidence = rec.get("evidence") or []
    ev = evidence[0] if evidence else {}
    domain = (ev.get("domain") or ev.get("competitor_domain") or "").strip()
    if kind == "schema":
        return f"https://{site}/", "structured data (sitewide)"
    if kind == "entity":
        return f"https://{site}/about", "entity profile + sameAs links"
    if kind == "citation":
        target = domain or "resources"
        return f"https://{site}/resources/{_slug(target)}", "citable resource section"
    if kind in ("content", "technical"):
        return f"https://{site}/resources/{_slug(rec.get('title') or 'guide')}", \
               "comparison / evidence section"
    return f"https://{site}/", "content"


def _prompt_cluster_for_rec(rec: dict, evidence: list[dict]) -> str:
    text = " ".join(str(v) for ev in evidence for v in ev.values())
    if not text.strip():
        text = rec.get("title") or ""
    return _cluster_for(text)


def _citation_passages(store: Store, project, site: str) -> list[dict]:
    brand_domains = project.brand_domains()
    comp_domains = project.competitor_domains()
    rows = store.query(
        "SELECT c.domain, c.category, COUNT(*) AS n FROM citations c "
        "JOIN answers a ON a.id = c.answer_id JOIN batches b ON b.id = a.batch_id "
        "WHERE b.project_id = ? GROUP BY c.domain ORDER BY n DESC", (project.id,))
    out: list[dict] = []
    for r in rows:
        domain = (r["domain"] or "").lower()
        if domain in brand_domains:
            continue
        if domain in comp_domains or (r["category"] or "") in ("social", "review", "institutional"):
            out.append({
                "page": f"https://{site}/resources/{_slug(domain)}",
                "section": "citation-winning evidence section",
                "problem": f"{domain} is cited {r['n']} time(s); your domains are not the cited source.",
                "prompt_cluster": _cluster_for(domain),
                "suggested_change": (f"Publish a citable resource that supersedes {domain} "
                                     "for this topic."),
                "evidence": [{"cited_domain": domain, "count": r["n"],
                              "category": r["category"]}],
            })
    return out


def passage_optimizations(store: Store, project) -> list[dict]:
    """Page + section level fixes with evidence, from recommendations + citations."""
    site = _site(project)
    out: list[dict] = []
    for rec in load_recommendations(store, project.id):
        evidence = list(rec.get("evidence") or [])
        page, section = _page_section(rec, site)
        out.append({
            "page": page,
            "section": section,
            "problem": rec.get("problem") or "",
            "prompt_cluster": _prompt_cluster_for_rec(rec, evidence),
            "suggested_change": rec.get("proposed_change") or "",
            "evidence": evidence,
            "recommendation_id": rec.get("id"),
        })
    out.extend(_citation_passages(store, project, site))
    return out


def _extract_claims(text: str) -> list[str]:
    sents = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    out: list[str] = []
    pat = re.compile(r"\b(is|are|has|offers|provides|recommended|best|cheap|"
                     r"expensive|easy|enterprise|secure|scalable|sso|soc2)\b", re.I)
    for s in sents:
        if len(s) > 30 and pat.search(s):
            out.append(s[:240])
    return out[:8]


def _build_brief(g: dict) -> dict:
    domain = g.get("domain") or "your-domain.com"
    return {
        "page": f"/resources/{_slug(domain)}",
        "intent": "informational" if not g.get("questions") else "commercial",
        "questions": list(g.get("questions") or [])[:10] or ["[no tracked questions yet]"],
        "claims": list(g.get("claims") or [])[:10],
        "evidence": {"cited_domain": domain, "category": g.get("category"),
                     "citation_count": g.get("count", 0)},
        "structure": ["H1: answer the core question",
                      "H2: definition + comparison",
                      "H2: evidence + data",
                      "H2: FAQ (schema)"],
        "citations": [f"https://{domain}"],
        "success_criteria": [
            "cited by an AI answer for a tracked question",
            "outranks a competitor source in citation share",
        ],
    }


def citation_briefs(store: Store) -> list[dict]:
    """Full content briefs derived from citation gaps in the store."""
    rows = store.query(
        "SELECT c.domain, c.category, COUNT(*) AS n, a.prompt_text, a.text "
        "FROM citations c JOIN answers a ON a.id = c.answer_id "
        "JOIN batches b ON b.id = a.batch_id "
        "GROUP BY c.domain, a.prompt_text ORDER BY n DESC")
    groups: dict[str, dict] = {}
    for r in rows:
        domain = r["domain"] or "unknown"
        g = groups.setdefault(domain, {"domain": domain, "category": r["category"],
                                       "count": 0, "questions": [], "claims": []})
        g["count"] += r["n"]
        if r["prompt_text"] and r["prompt_text"] not in g["questions"]:
            g["questions"].append(r["prompt_text"])
        for claim in _extract_claims(r["text"] or ""):
            if claim not in g["claims"]:
                g["claims"].append(claim)

    briefs = [_build_brief(g) for g in groups.values()]
    if not briefs:
        briefs.append(_build_brief({"domain": "your-domain.com", "category": "own",
                                    "count": 0, "questions": [], "claims": []}))
    return briefs


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _paths() -> tuple[Path, Path]:
    return (Path(os.environ.get("BUTTER_CONFIG", "butter.json")),
            Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_passage(args) -> int:
    cfg, db = _paths()
    try:
        project = load_project(cfg)
        with Store(db) as store:
            out = passage_optimizations(store, project)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    if not out:
        print("no passage optimizations.")
        return 0
    for p in out:
        print(f"{p['page']} :: {p['section']}")
        print(f"   problem: {p['problem']}")
    return 0


def cmd_brief(args) -> int:
    _, db = _paths()
    try:
        with Store(db) as store:
            out = citation_briefs(store)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    for b in out:
        print(f"{b['page']}  ({b['intent']})  {len(b['questions'])} questions, "
              f"{len(b['claims'])} claims")
    return 0


def register(sub) -> None:
    p = sub.add_parser("passage", help="page+section passage optimizations")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_passage)

    b = sub.add_parser("brief", help="content briefs from citation gaps")
    b.add_argument("--json", action="store_true")
    b.set_defaults(func=cmd_brief)
