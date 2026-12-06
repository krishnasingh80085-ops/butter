"""Citation dependency graph + opportunity + source replacement. Owner: agent C.

Builds prompt->answer->claim->citation->page->entity edges from stored runs; finds
pages repeatedly involved where competitors win; detects citation acquisition
opportunities and source replacement (competitor cited N times, you 0, and what
kind of asset to create).

CLI: butter citegraph [--json] · butter citopp [--json].
"""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

_SENTENCE_RE = re.compile(r"[^.!?\n]+[.!?]?")

# Prompt-intent -> asset type needed to displace a competitor citation.
_INTENT_HINTS = [
    (("vs", "versus", "compar", "alternative", "alternatives"), "comparison page"),
    (("pricing", "price", "cost", "cheap", "affordable"), "pricing page"),
    (("review", "best", "top", "rated"), "review / case-study page"),
    (("feature", "features", "integration", "api"), "features / integration page"),
    (("security", "compliance", "soc", "iso", "gdpr"), "security / compliance page"),
]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.findall(text or "") if len(s.strip()) >= 2]


def _answer_winner(mentions: list[dict]) -> str:
    """'brand' | 'competitor' | 'none' from a single answer's mention rows."""
    brand_pos = None
    comp_pos = None
    for m in mentions:
        pos = m.get("position") or 999
        if m["is_brand"]:
            if brand_pos is None or pos < brand_pos:
                brand_pos = pos
        else:
            if comp_pos is None or pos < comp_pos:
                comp_pos = pos
    if brand_pos is not None and comp_pos is not None:
        return "brand" if brand_pos <= comp_pos else "competitor"
    if brand_pos is not None:
        return "brand"
    if comp_pos is not None:
        return "competitor"
    return "none"


def build_citation_graph(store) -> dict:
    """Return {"nodes": [...], "edges": [...]} linking
    prompt->answer->claim->citation->page->entity."""
    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    def add_node(nid: str, kind: str, label: str) -> None:
        if nid not in nodes:
            nodes[nid] = {"id": nid, "kind": kind, "label": label}

    def add_edge(src: str, dst: str, relation: str) -> None:
        edges.append({"source": src, "target": dst, "relation": relation})

    mentions_by_answer: dict[int, list[dict]] = defaultdict(list)
    for r in store.query("SELECT * FROM mentions"):
        mentions_by_answer[r["answer_id"]].append(dict(r))
    citations_by_answer: dict[int, list[dict]] = defaultdict(list)
    for r in store.query("SELECT * FROM citations"):
        citations_by_answer[r["answer_id"]].append(dict(r))

    answers = store.query("SELECT * FROM answers WHERE error IS NULL")
    for a in answers:
        aid = a["id"]
        prompt_id = f"prompt:{a['prompt_id']}"
        answer_id = f"answer:{aid}"
        add_node(prompt_id, "prompt", (a["prompt_text"] or "")[:120])
        add_node(answer_id, "answer", (a["text"] or "")[:120])
        add_edge(prompt_id, answer_id, "prompt->answer")

        claims = _sentences(a["text"] or "")
        for i, sentence in enumerate(claims):
            cid = f"{answer_id}:claim:{i}"
            add_node(cid, "claim", sentence[:160])
            add_edge(answer_id, cid, "answer->claim")

        cites = citations_by_answer.get(aid, [])
        for c in cites:
            url = c["url"]
            cite_id = f"citation:{c['id']}"
            page_id = f"page:{url}"
            add_node(cite_id, "citation", url)
            add_node(page_id, "page", url)
            # Attach the citation to the claim sentence that mentions its domain,
            # otherwise to the first claim (or the answer if there are no claims).
            target = f"{answer_id}:claim:0" if claims else answer_id
            for i, sentence in enumerate(claims):
                if c["domain"] and c["domain"] in sentence:
                    target = f"{answer_id}:claim:{i}"
                    break
            add_edge(target, cite_id, "claim->citation")
            add_edge(cite_id, page_id, "citation->page")

        for m in mentions_by_answer.get(aid, []):
            ent_id = f"entity:{m['entity']}"
            add_node(ent_id, "entity", m["entity"])
            for c in cites:
                add_edge(f"page:{c['url']}", ent_id, "page->entity")

    return {"nodes": list(nodes.values()), "edges": edges}


def losing_pages(store) -> list[dict]:
    """Pages repeatedly involved where competitors win more often than the brand."""
    mentions_by_answer: dict[int, list[dict]] = defaultdict(list)
    for r in store.query("SELECT * FROM mentions"):
        mentions_by_answer[r["answer_id"]].append(dict(r))

    cit_rows = store.query(
        "SELECT c.url, c.domain, c.answer_id FROM citations c "
        "JOIN answers a ON a.id=c.answer_id WHERE a.error IS NULL")

    by_url: dict[str, set[int]] = defaultdict(set)
    for r in cit_rows:
        by_url[r["url"]].add(r["answer_id"])

    out: list[dict] = []
    for url, answer_ids in by_url.items():
        comp_wins = 0
        brand_wins = 0
        for aid in answer_ids:
            w = _answer_winner(mentions_by_answer.get(aid, []))
            if w == "competitor":
                comp_wins += 1
            elif w == "brand":
                brand_wins += 1
        if comp_wins > brand_wins:
            out.append({
                "url": url,
                "domain": urlparse(url).netloc,
                "cited_count": len(answer_ids),
                "competitor_wins": comp_wins,
                "brand_wins": brand_wins,
                "status": "losing",
            })
    out.sort(key=lambda x: (-x["competitor_wins"], -x["cited_count"], x["url"]))
    return out


def citation_opportunities(store) -> list[dict]:
    """Per source domain: where competitors are cited and the brand is not."""
    rows = store.query(
        "SELECT c.domain, c.category, c.is_brand, c.answer_id FROM citations c "
        "JOIN answers a ON a.id=c.answer_id WHERE a.error IS NULL")
    by_domain: dict[str, dict] = defaultdict(
        lambda: {"answers": set(), "competitor": 0, "brand": 0})
    for r in rows:
        d = by_domain[r["domain"]]
        d["answers"].add(r["answer_id"])
        if r["category"] == "competitor":
            d["competitor"] += 1
        if r["is_brand"]:
            d["brand"] += 1

    out = []
    for domain, d in by_domain.items():
        out.append({
            "source": domain,
            "relevant_answers": len(d["answers"]),
            "competitor_cited": d["competitor"],
            "brand_cited": d["brand"],
            "opportunity": d["competitor"] > 0 and d["brand"] == 0,
        })
    out.sort(key=lambda x: (-x["competitor_cited"], -x["relevant_answers"], x["source"]))
    return out


def source_replacement(store) -> list[dict]:
    """Competitor domains to displace: cited count, brand count, asset type."""
    brand_row = store.query("SELECT COUNT(*) AS n FROM citations WHERE is_brand=1")
    brand_cited = brand_row[0]["n"] if brand_row else 0

    by_comp: dict[str, dict] = defaultdict(
        lambda: {"count": 0, "answers": set(), "prompts": set()})
    for r in store.query(
            "SELECT c.domain, c.answer_id, a.prompt_text FROM citations c "
            "JOIN answers a ON a.id=c.answer_id "
            "WHERE a.error IS NULL AND c.category='competitor'"):
        d = by_comp[r["domain"]]
        d["count"] += 1
        d["answers"].add(r["answer_id"])
        d["prompts"].add((r["prompt_text"] or "").lower())

    out = []
    for domain, d in by_comp.items():
        text = " ".join(d["prompts"])
        asset = "targeted landing page"
        for hints, name in _INTENT_HINTS:
            if any(h in text for h in hints):
                asset = name
                break
        out.append({
            "competitor": domain,
            "cited_count": d["count"],
            "brand_cited": brand_cited,
            "asset_type_needed": asset,
        })
    out.sort(key=lambda x: (-x["cited_count"], x["competitor"]))
    return out


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _open_store():
    from .db import Store
    return Store(Path(os.environ.get("BUTTER_DB", "butter.db")))


def _emit(args, obj, human_lines: list[str]) -> int:
    if getattr(args, "json", False):
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        for line in human_lines:
            print(line)
    return 0


def cmd_citegraph(args) -> int:
    with _open_store() as store:
        graph = build_citation_graph(store)
    lines = [f"nodes: {len(graph['nodes'])}", f"edges: {len(graph['edges'])}"]
    for e in graph["edges"]:
        lines.append(f"  {e['source']} --{e['relation']}--> {e['target']}")
    return _emit(args, graph, lines)


def cmd_citop(args) -> int:
    with _open_store() as store:
        opps = citation_opportunities(store)
        repl = source_replacement(store)
    obj = {"opportunities": opps, "source_replacement": repl}
    lines = []
    for o in opps:
        if o["opportunity"]:
            lines.append(f"opportunity: {o['source']} "
                         f"({o['competitor_cited']} competitor cites, 0 brand)")
    for r in repl:
        lines.append(f"replace {r['competitor']} (cited {r['cited_count']}x) "
                     f"-> build {r['asset_type_needed']}")
    return _emit(args, obj, lines)


def register(sub) -> None:
    g = sub.add_parser("citegraph", help="citation dependency graph (Engine 04)")
    g.add_argument("--json", action="store_true")
    g.set_defaults(func=cmd_citegraph)

    o = sub.add_parser("citop", help="citation opportunities + source replacement")
    o.add_argument("--json", action="store_true")
    o.set_defaults(func=cmd_citop)
