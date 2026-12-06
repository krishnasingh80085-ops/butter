"""Evidence freshness monitor. Owner: agent C.

Flag stale facts (from fact dates + citation presence): pricing changed, statistic
outdated, product version changed, benchmark outdated, certification expired,
citation disappeared, comparison stale.

CLI: butter freshness [--json].
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .facts import ensure_facts_table, list_facts

_DATE_PREFIX_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

# category -> (flag kind, age threshold in days)
_CATEGORY_RULES = {
    "pricing": ("pricing_changed", 90),
    "statistics": ("statistic_outdated", 180),
    "products": ("product_version_changed", 180),
    "claims": ("comparison_stale", 180),
    "certifications": ("certification_expired", 365),
}


def _parse_date(text: str) -> date | None:
    if not text:
        return None
    s = str(text).strip()
    try:
        return datetime.fromisoformat(s).date()
    except Exception:
        pass
    m = _DATE_PREFIX_RE.match(s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            return None
    return None


def _age_days(d: date) -> int:
    return (datetime.now(timezone.utc).date() - d).days


def freshness_report(store) -> list[dict]:
    """Return flags (list of dicts) for stale/expired facts and dead citations."""
    ensure_facts_table(store)
    facts = list_facts(store)
    cited_urls = {r["url"] for r in store.query("SELECT url FROM citations")}
    page_urls = {r["url"] for r in store.query("SELECT url FROM pages")}

    flags: list[dict] = []
    for f in facts:
        d = _parse_date(f.get("date") or "")
        if d is None:
            continue
        age = _age_days(d)
        if age < 0:
            continue  # future-dated: not stale

        kind = None
        key = (f.get("key") or "").lower()
        if f["category"] == "certifications":
            if age > 365:
                kind = "certification_expired"
        elif f["category"] == "statistics":
            if "benchmark" in key and age > 180:
                kind = "benchmark_outdated"
            elif age > 180:
                kind = "statistic_outdated"
        else:
            rule = _CATEGORY_RULES.get(f["category"])
            if rule and age > rule[1]:
                kind = rule[0]
        if kind is None and age > 365:
            kind = "fact_stale"

        source = f.get("source") or ""
        if source and source not in cited_urls and source not in page_urls and age > 90:
            flags.append({
                "kind": "citation_disappeared",
                "field": f"{f['category']}/{f['key']}",
                "fact": f["value"],
                "date": f.get("date"),
                "age_days": age,
                "message": f"source {source} no longer cited",
                "confidence": 0.6,
            })

        if kind:
            flags.append({
                "kind": kind,
                "field": f"{f['category']}/{f['key']}",
                "fact": f["value"],
                "date": f.get("date"),
                "age_days": age,
                "message": f"{f['category']}/{f['key']} is {age} days old",
                "confidence": 0.8,
            })

    return flags


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _open_store():
    from .db import Store
    return Store(Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_freshness(args) -> int:
    with _open_store() as store:
        flags = freshness_report(store)
    lines = [f"{f['kind']}: {f['field']} ({f['age_days']}d) — {f['message']}"
             for f in flags] or ["all facts fresh"]
    if getattr(args, "json", False):
        print(json.dumps(flags, indent=2, ensure_ascii=False, default=str))
    else:
        for line in lines:
            print(line)
    return 0


def register(sub) -> None:
    p = sub.add_parser("freshness", help="evidence freshness monitor (Engine 04)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_freshness)
