"""Entity contradiction engine. Owner: agent C.

Scan first-party facts (the canonical facts table) against third-party sources
(answers citing non-own domains) for conflicting values (price, uptime, headcount,
etc.), flagging {field, official_value, thirdparty_value, source, confidence}.
Deterministic: numeric/money values are extracted from both sides and compared.

CLI: butter contradict [--json].
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .facts import ensure_facts_table, list_facts

_MONEY_RE = re.compile(r"\$\s*([\d][\d,]*(?:\.\d+)?)")
_NUM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")

# Category -> topical hint tokens used to decide whether a third-party statement is
# about a given fact.
CATEGORY_HINTS = {
    "pricing": {"price", "pricing", "cost", "costs", "plan", "plans", "charge",
                "charges", "fee", "fees", "per seat", "per user", "per month",
                "month", "annual", "$"},
    "statistics": {"statistic", "statistics", "stat", "stats", "uptime", "revenue",
                   "users", "customers", "percent", "%"},
    "company": {"employee", "employees", "headcount", "founded", "team", "people"},
    "products": {"product", "products", "edition", "plan", "version", "tier"},
    "founders": {"founder", "founders", "founded", "ceo", "cofounder"},
    "locations": {"location", "locations", "office", "hq", "headquarter",
                  "headquarters"},
    "certifications": {"certification", "certified", "compliant", "compliance",
                       "soc", "iso", "hipaa", "gdpr"},
    "customers": {"customer", "customers", "client", "clients", "case study"},
    "features": {"feature", "features", "supports", "integration", "integrations",
                 "api"},
    "claims": {"claim", "claims", "guarantee", "guarantees"},
}


def _money(text: str) -> list[float]:
    return [float(m.replace(",", "")) for m in _MONEY_RE.findall(text or "")]


def _numbers(text: str) -> list[float]:
    return [float(m) for m in _NUM_RE.findall(text or "")]


def _conflicts(official: list[float], third: list[float]) -> bool:
    return any(all(abs(t - o) > 1e-6 for o in official) for t in third)


def _third_party_statements(store) -> list[dict]:
    rows = store.query(
        "SELECT a.text, c.domain, c.url FROM answers a "
        "JOIN citations c ON c.answer_id=a.id "
        "WHERE a.error IS NULL AND c.category != 'own'")
    out: list[dict] = []
    seen: set[tuple] = set()
    for r in rows:
        text = (r["text"] or "").strip()
        if not text:
            continue
        key = (text[:120], r["domain"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"text": text, "source": r["domain"], "url": r["url"]})
    return out


def detect_contradictions(store) -> list[dict]:
    """Compare first-party facts vs third-party statements; return flags."""
    ensure_facts_table(store)
    facts = list_facts(store)
    statements = _third_party_statements(store)
    flags: list[dict] = []

    for f in facts:
        off_money = _money(f["value"])
        off_nums = _numbers(f["value"])
        if not off_money and not off_nums:
            continue
        hints = CATEGORY_HINTS.get(f["category"], set()) | {
            (f["key"] or "").lower(), (f["category"] or "").lower()}

        for stmt in statements:
            text = stmt["text"].lower()
            if not any(h and h in text for h in hints):
                continue
            t_money = _money(stmt["text"])
            t_nums = _numbers(stmt["text"])
            if off_money and t_money and _conflicts(off_money, t_money):
                flags.append({
                    "field": f"{f['category']}/{f['key']}",
                    "official_value": f["value"],
                    "thirdparty_value": f"${t_money[0]:g}",
                    "source": stmt["source"],
                    "confidence": 0.8,
                })
            elif off_nums and t_nums and _conflicts(off_nums, t_nums):
                flags.append({
                    "field": f"{f['category']}/{f['key']}",
                    "official_value": f["value"],
                    "thirdparty_value": f"{t_nums[0]:g}",
                    "source": stmt["source"],
                    "confidence": 0.6,
                })

    # De-duplicate on (field, source) keeping the first flag.
    seen: set[tuple] = set()
    deduped: list[dict] = []
    for fl in flags:
        key = (fl["field"], fl["source"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(fl)
    return deduped


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _open_store():
    from .db import Store
    return Store(Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_contradict(args) -> int:
    with _open_store() as store:
        flags = detect_contradictions(store)
    lines = [
        f"{f['field']}: official={f['official_value']} vs "
        f"{f['thirdparty_value']} (source={f['source']}, "
        f"confidence={f['confidence']})" for f in flags
    ] or ["no contradictions detected"]
    if getattr(args, "json", False):
        print(json.dumps(flags, indent=2, ensure_ascii=False, default=str))
    else:
        for line in lines:
            print(line)
    return 0


def register(sub) -> None:
    p = sub.add_parser("contradict", help="detect entity contradictions (Engine 04)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_contradict)
