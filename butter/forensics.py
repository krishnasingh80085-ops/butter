"""Answer change forensics + cross-surface divergence. Owner: agent B.
When visibility moves, attribute it: which providers, prompt clusters, competitors,
citations, appearing/disappearing entities. Also a cross-model mention/recommend/
citation/position matrix (never averaged). CLI: butter forensics --batch A --batch B [--json] · butter divergence [--json].
"""
from __future__ import annotations

import json
import os
import statistics
from pathlib import Path


def _load_recs(store, batch_id=None) -> list[dict]:
    """One record per non-error answer: mention flags, position, competitors, citations."""
    if batch_id:
        ans = store.query(
            "SELECT id, prompt_id, provider, model FROM answers "
            "WHERE batch_id=? AND error IS NULL", (batch_id,))
        mrows = store.query(
            "SELECT m.answer_id, m.entity, m.is_brand, m.position, m.sentiment "
            "FROM mentions m JOIN answers a ON a.id=m.answer_id WHERE a.batch_id=?",
            (batch_id,))
        crows = store.query(
            "SELECT c.answer_id, c.is_brand, c.domain, c.category "
            "FROM citations c JOIN answers a ON a.id=c.answer_id WHERE a.batch_id=?",
            (batch_id,))
    else:
        ans = store.query(
            "SELECT id, prompt_id, provider, model FROM answers WHERE error IS NULL")
        mrows = store.query(
            "SELECT m.answer_id, m.entity, m.is_brand, m.position, m.sentiment FROM mentions m")
        crows = store.query(
            "SELECT c.answer_id, c.is_brand, c.domain, c.category FROM citations c")

    by_answer = {}
    for a in ans:
        by_answer[a["id"]] = {
            "id": a["id"], "prompt_id": a["prompt_id"], "provider": a["provider"],
            "model": a["model"], "mentioned": False, "position": None, "sentiment": None,
            "competitors": set(), "entities": set(), "brand_citations": 0,
        }
    for m in mrows:
        rec = by_answer.get(m["answer_id"])
        if rec is None:
            continue
        rec["entities"].add(m["entity"])
        if m["is_brand"]:
            rec["mentioned"] = True
            if rec["position"] is None or (m["position"] is not None
                                           and m["position"] < rec["position"]):
                rec["position"] = m["position"]
            if rec["sentiment"] is None:
                rec["sentiment"] = m["sentiment"]
        else:
            rec["competitors"].add(m["entity"])
    for c in crows:
        rec = by_answer.get(c["answer_id"])
        if rec is None:
            continue
        if c["is_brand"]:
            rec["brand_citations"] += 1
    return list(by_answer.values())


def _summary(recs: list[dict]) -> dict:
    n = len(recs)
    mentioned = sum(1 for r in recs if r["mentioned"])
    recommended = sum(1 for r in recs if r["mentioned"] and r["sentiment"] == "positive")
    brand_cited = sum(1 for r in recs if r["brand_citations"] > 0)
    competitors: set = set()
    entities: set = set()
    for r in recs:
        competitors |= r["competitors"]
        entities |= r["entities"]
    return {
        "n": n,
        "mention_rate": round(mentioned / n, 4) if n else 0.0,
        "recommendation_rate": round(recommended / n, 4) if n else 0.0,
        "brand_citation_rate": round(brand_cited / n, 4) if n else 0.0,
        "competitors": competitors,
        "entities": entities,
    }


def _compare_groups(recs_a: list[dict], recs_b: list[dict], key: str) -> list[dict]:
    def rate(recs, k):
        g = [r for r in recs if r[key] == k]
        return (sum(1 for r in g if r["mentioned"]) / len(g)) if g else None

    keys = sorted({r[key] for r in recs_a} | {r[key] for r in recs_b})
    out = []
    for k in keys:
        ra, rb = rate(recs_a, k), rate(recs_b, k)
        delta = round(rb - ra, 4) if (ra is not None and rb is not None) else None
        out.append({
            key: k, "a_rate": ra, "b_rate": rb, "delta": delta,
            "a_n": sum(1 for r in recs_a if r[key] == k),
            "b_n": sum(1 for r in recs_b if r[key] == k),
        })
    out.sort(key=lambda x: abs(x["delta"]) if x["delta"] is not None else 0, reverse=True)
    return out


def forensics(store, batch_a: str, batch_b: str) -> dict:
    """Attribute a visibility delta between two batches to providers, clusters,
    competitors, citations and appearing/disappearing entities."""
    recs_a = _load_recs(store, batch_a)
    recs_b = _load_recs(store, batch_b)
    sa = _summary(recs_a)
    sb = _summary(recs_b)
    return {
        "batch_a": {"id": batch_a, "n": sa["n"], "mention_rate": sa["mention_rate"],
                    "recommendation_rate": sa["recommendation_rate"]},
        "batch_b": {"id": batch_b, "n": sb["n"], "mention_rate": sb["mention_rate"],
                    "recommendation_rate": sb["recommendation_rate"]},
        "visibility_delta": round(sb["mention_rate"] - sa["mention_rate"], 4),
        "affected_providers": _compare_groups(recs_a, recs_b, "provider"),
        "affected_clusters": _compare_groups(recs_a, recs_b, "prompt_id"),
        "competitors": {
            "appeared": sorted(sb["competitors"] - sa["competitors"]),
            "disappeared": sorted(sa["competitors"] - sb["competitors"]),
            "in_both": sorted(sa["competitors"] & sb["competitors"]),
        },
        "citations": {
            "a_brand_citation_rate": sa["brand_citation_rate"],
            "b_brand_citation_rate": sb["brand_citation_rate"],
            "delta": round(sb["brand_citation_rate"] - sa["brand_citation_rate"], 4),
        },
        "entities": {
            "appeared": sorted(sb["entities"] - sa["entities"]),
            "disappeared": sorted(sa["entities"] - sb["entities"]),
        },
    }


def divergence(store) -> dict:
    """Cross-model matrix (never averaged): per provider:model mention/recommend/
    citation rates and mean brand position."""
    recs = _load_recs(store)
    groups: dict = {}
    for r in recs:
        groups.setdefault((r["provider"] or "", r["model"] or ""), []).append(r)
    matrix = {}
    for key in sorted(groups):
        g = groups[key]
        n = len(g)
        mention = sum(1 for r in g if r["mentioned"]) / n if n else 0.0
        recommendation = (sum(1 for r in g if r["mentioned"] and r["sentiment"] == "positive")
                          / n) if n else 0.0
        citation = sum(1 for r in g if r["brand_citations"] > 0) / n if n else 0.0
        positions = [r["position"] for r in g if r["position"] is not None]
        label = f"{key[0]}" + (f":{key[1]}" if key[1] else "")
        matrix[label] = {
            "mention": round(mention, 4), "recommendation": round(recommendation, 4),
            "citation": round(citation, 4),
            "position": round(statistics.mean(positions), 2) if positions else None,
            "n": n,
        }
    return {"matrix": matrix}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _db_path() -> Path:
    return Path(os.environ.get("BUTTER_DB", "butter.db"))


def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps({k: v for k, v in payload.items() if k != "_lines"}, indent=2))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_forensics(args) -> int:
    try:
        from .db import Store
        if len(args.batch) != 2:
            print("error: forensics needs exactly two --batch values (A and B)")
            return 1
        with Store(_db_path()) as store:
            result = forensics(store, args.batch[0], args.batch[1])
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    lines = [
        f"A ({result['batch_a']['id']}): mention rate {result['batch_a']['mention_rate']:.1%}",
        f"B ({result['batch_b']['id']}): mention rate {result['batch_b']['mention_rate']:.1%}",
        f"visibility delta: {result['visibility_delta']:+.1%}",
    ]
    for p in result["affected_providers"]:
        lines.append(f"  provider {p['provider']}: {p['a_rate']} -> {p['b_rate']} "
                     f"(delta {p['delta']})")
    if result["competitors"]["appeared"]:
        lines.append(f"  competitors appeared: {result['competitors']['appeared']}")
    if result["entities"]["disappeared"]:
        lines.append(f"  entities disappeared: {result['entities']['disappeared']}")
    _emit({**result, "_lines": lines}, args)
    return 0


def cmd_divergence(args) -> int:
    try:
        from .db import Store
        with Store(_db_path()) as store:
            result = divergence(store)
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    lines = ["DIVERGENCE (never averaged)", "=" * 40]
    for label, m in result["matrix"].items():
        lines.append(f"{label:<24} mention={m['mention']:.0%} rec={m['recommendation']:.0%} "
                     f"cit={m['citation']:.0%} pos={m['position']} n={m['n']}")
    _emit({**result, "_lines": lines}, args)
    return 0


def register(sub) -> None:
    f = sub.add_parser("forensics", help="attribute a visibility delta across two batches")
    f.add_argument("--batch", action="append", default=[], help="batch id (pass twice: A and B)")
    f.add_argument("--json", action="store_true")
    f.set_defaults(func=cmd_forensics)

    d = sub.add_parser("divergence", help="cross-model mention/recommend/citation/position matrix")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_divergence)
