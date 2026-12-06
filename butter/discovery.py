"""Emerging prompt discovery. Owner: agent A.
Ingest raw questions from Reddit (search.json, no key) / GSC / support (adapters);
dedupe -> cluster -> intent -> value. Credential-gated for GSC/support. Provenance
on every result. CLI: butter discover --source reddit --topic x [--json].
"""
from __future__ import annotations
import json
import os
import re
from pathlib import Path

from .cluster import cluster
from .community import mine_queries
from .research import classify_intent
from .value import prompt_value


def _normalize(text: str) -> str:
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return " ".join(t.split())


def _mine(topic: str, sources, limit: int) -> list[dict]:
    sources = [sources] if isinstance(sources, str) else list(sources or [])
    rows: list[dict] = []
    for src in sources:
        if src == "reddit":
            rows.extend(mine_queries(topic, "reddit", limit))
        elif src in ("gsc", "bing", "ga4"):
            rows.extend(_mine_search_console(src, topic, limit))
        else:
            rows.extend(mine_queries(topic, src, limit))
    return rows


def _mine_search_console(src: str, topic: str, limit: int) -> list[dict]:
    from . import gsc
    adapter = gsc.ADAPTERS[src]
    if not adapter.available():
        return [{"text": "", "source": src, "provenance": "blocked: no credentials"}]
    domain = (topic or "").strip() if "." in (topic or "") else ""
    if not domain:
        return [{"text": "", "source": src,
                 "provenance": "blocked: topic is not a domain"}]
    try:
        rows = adapter.query_search_performance(domain, days=28)
    except Exception as e:  # noqa: BLE001 - honest surfacing
        return [{"text": "", "source": src, "provenance": f"error: {e}"}]
    out: list[dict] = []
    for r in rows:
        q = (r.get("query") or "").strip()
        if not q:
            continue
        out.append({"text": q, "source": src, "provenance": f"{src}-api"})
        if len(out) >= limit:
            break
    return out


def discover(topic: str, sources="reddit", limit: int = 25, project=None) -> dict:
    """Ingest raw queries, dedupe, cluster, tag intent, and score value."""
    raw = _mine(topic, sources, limit)
    blocked = [r.get("source") for r in raw
               if (r.get("provenance") or "").startswith("blocked")]
    seen: set[str] = set()
    deduped: list[dict] = []
    for r in raw:
        text = (r.get("text") or "").strip()
        key = _normalize(text)
        if not text or key in seen:
            continue
        seen.add(key)
        deduped.append({"text": text, "source": r.get("source"),
                        "provenance": r.get("provenance")})

    prompts = [r["text"] for r in deduped]
    clusters = cluster(prompts)
    idx_to_label: dict[int, str] = {}
    for label, idxs in clusters.items():
        for i in idxs:
            idx_to_label[i] = label

    queries: list[dict] = []
    for i, r in enumerate(deduped):
        queries.append({
            "text": r["text"],
            "intent": classify_intent(r["text"]),
            "value": round(prompt_value(r["text"], project), 3),
            "cluster": idx_to_label.get(i, "misc"),
            "source": r["source"],
            "provenance": r["provenance"],
        })

    return {
        "topic": topic,
        "n": len(queries),
        "queries": queries,
        "clusters": {label: len(idxs) for label, idxs in clusters.items()},
        "blocked_sources": sorted(set(blocked)),
    }


def cmd_discover(args) -> int:
    project = None
    try:
        from .config import load_project
        project = load_project(Path(os.environ.get("BUTTER_CONFIG", "butter.json")))
    except Exception:
        project = None
    result = discover(args.topic, sources=args.source,
                      limit=getattr(args, "limit", 25), project=project)
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    print(f"discover '{result['topic']}' — {result['n']} query(ies)")
    if result["blocked_sources"]:
        print(f"  blocked sources: {', '.join(result['blocked_sources'])}")
    for q in result["queries"]:
        print(f"  [{q['intent']:<13}] (v={q['value']:.2f}) [{q['cluster']}] {q['text']}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("discover", help="mine, cluster and score emerging prompts")
    p.add_argument("--source", default="reddit",
                   choices=["reddit", "quora", "forums", "gsc", "bing", "ga4"],
                   help="ingestion source (default reddit)")
    p.add_argument("--topic", required=True, help="topic to mine, e.g. 'crm for startups'")
    p.add_argument("--limit", type=int, default=25, help="max queries per source (default 25)")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(func=cmd_discover)
