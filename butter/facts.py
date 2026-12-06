"""Canonical brand fact layer + claim-to-evidence graph. Owner: agent C.

Structured source of truth for company/products/pricing/features/locations/founders/
customers/certifications/claims/statistics; each fact is key -> {value, source,
date, confidence}. Backbone for contradiction, schema, execution.

CLI: butter facts show|add|evidence [--json].
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

FACTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT,
    category TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    source TEXT,
    date TEXT,
    confidence REAL
);
CREATE INDEX IF NOT EXISTS idx_facts_category ON facts(category);
"""

CATEGORIES = {
    "company", "products", "pricing", "features", "locations", "founders",
    "customers", "certifications", "claims", "statistics",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP = {
    "the", "a", "an", "and", "or", "but", "of", "for", "with", "without",
    "is", "are", "was", "were", "be", "been", "to", "in", "on", "at", "by",
    "as", "it", "its", "this", "that", "our", "your", "we", "they", "you",
    "has", "have", "had", "does", "do", "did", "not", "no", "yes", "can",
    "supports", "support", "offers", "offer", "provides", "provide",
}


def _tokens(text: str) -> set[str]:
    return {w for w in _TOKEN_RE.findall((text or "").lower())
            if len(w) >= 3 and w not in _STOP}


def ensure_facts_table(store) -> None:
    store.conn.executescript(FACTS_SCHEMA)
    store.conn.commit()


def add_fact(store, category: str, key: str, value: str, source: str = "",
             date: str = "", confidence: float = 1.0, project_id: str = "") -> int:
    """Insert a canonical fact. Returns the new fact id."""
    ensure_facts_table(store)
    cur = store.conn.execute(
        "INSERT INTO facts(project_id,category,key,value,source,date,confidence) "
        "VALUES(?,?,?,?,?,?,?)",
        (project_id or "", category, key, value, source, date, float(confidence)),
    )
    store.conn.commit()
    return int(cur.lastrowid)


def list_facts(store, category: str | None = None,
               project_id: str | None = None) -> list[dict]:
    """Return fact rows (optionally filtered), ordered by category then key."""
    ensure_facts_table(store)
    sql = "SELECT * FROM facts"
    conds: list[str] = []
    params: list = []
    if category:
        conds.append("category=?")
        params.append(category)
    if project_id:
        conds.append("project_id=?")
        params.append(project_id)
    if conds:
        sql += " WHERE " + " AND ".join(conds)
    sql += " ORDER BY category, key"
    return [dict(r) for r in store.conn.execute(sql, tuple(params)).fetchall()]


def claim_to_evidence(claim: str, store) -> dict:
    """Map a free-text claim to the best supporting fact.

    Returns {"source_page", "evidence", "date", "confidence"}. Confidence is 0.0
    and the others None when no fact overlaps the claim."""
    ensure_facts_table(store)
    tokens = _tokens(claim)
    if not tokens:
        return {"source_page": None, "evidence": None, "date": None, "confidence": 0.0}

    best = None
    best_score = 0
    for f in list_facts(store):
        f_tokens = _tokens(f"{f['category']} {f['key']} {f['value']}")
        score = len(tokens & f_tokens)
        if score > best_score:
            best_score = score
            best = f

    if best is None or best_score == 0:
        return {"source_page": None, "evidence": None, "date": None, "confidence": 0.0}

    return {
        "source_page": best["source"],
        "evidence": f"{best['category']}/{best['key']}: {best['value']}",
        "date": best["date"],
        "confidence": best["confidence"],
    }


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


def cmd_facts_show(args) -> int:
    with _open_store() as store:
        facts = list_facts(store, category=getattr(args, "category", None))
    lines = [f"{f['category']}/{f['key']:<20} = {f['value']}  "
             f"(source={f['source'] or '-'}, date={f['date'] or '-'}, "
             f"confidence={f['confidence']})" for f in facts]
    return _emit(args, facts, lines)


def cmd_facts_add(args) -> int:
    with _open_store() as store:
        fid = add_fact(store, args.category, args.key, args.value,
                       source=args.source, date=args.date,
                       confidence=args.confidence)
    obj = {"id": fid, "category": args.category, "key": args.key, "value": args.value}
    return _emit(args, obj, [f"added fact #{fid}: "
                             f"{args.category}/{args.key} = {args.value}"])


def cmd_facts_evidence(args) -> int:
    with _open_store() as store:
        ev = claim_to_evidence(args.claim, store)
    lines = [
        f"claim:      {args.claim}",
        f"source:     {ev['source_page'] or '-'}",
        f"evidence:   {ev['evidence'] or '-'}",
        f"date:       {ev['date'] or '-'}",
        f"confidence: {ev['confidence']}",
    ]
    return _emit(args, ev, lines)


def register(sub) -> None:
    p = sub.add_parser("facts", help="canonical brand fact layer (Engine 04)")
    esub = p.add_subparsers(dest="facts_cmd", metavar="COMMAND")

    s = esub.add_parser("show", help="list facts")
    s.add_argument("--category", help="filter by category")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_facts_show)

    a = esub.add_parser("add", help="add a fact")
    a.add_argument("category")
    a.add_argument("key")
    a.add_argument("value")
    a.add_argument("--source", default="")
    a.add_argument("--date", default="")
    a.add_argument("--confidence", type=float, default=1.0)
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_facts_add)

    e = esub.add_parser("evidence", help="map a claim to supporting evidence")
    e.add_argument("claim")
    e.add_argument("--json", action="store_true")
    e.set_defaults(func=cmd_facts_evidence)
