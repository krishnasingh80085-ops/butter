"""Directory-presence audit — 158 free platforms. Owner: agent C.

Data: `butter.data.load_platforms()` (name, url, category, authority, link_type,
effort, ai_access, indexable, sample_profile). For a brand domain, detect which
high-authority platforms already host a profile (via `sample_profile` if present,
otherwise a best-effort heuristic clearly labelled "heuristic"), and report the gaps
sorted by authority so the operator knows exactly where to get listed next.

CLI: `butter presence audit --domain d [--category c] [--top n] [--json]`
"""
from __future__ import annotations

import json
import sys
from urllib.parse import urlparse

from . import crawl as crawl_module
from .data import load_platforms

_MAX_PAGES = 25
_MIN_TOKEN = 3  # ignore platform names shorter than this (e.g. "X", "AI")


def _domain_root(domain: str) -> str:
    """Strip a domain down to its brand root label: acme.com -> acme."""
    d = (domain or "").strip().lower().replace("\\", "/")
    if "://" in d:
        d = d.split("://", 1)[1]
    d = d.split("/", 1)[0].split("@", 1)[-1].split(":", 1)[0]
    d = d.removeprefix("www.")
    labels = [l for l in d.split(".") if l]
    return labels[0] if labels else ""


def _host_of(url: str) -> str:
    h = urlparse(url or "").hostname or ""
    return h.lower().removeprefix("www.")


def _name_token(name: str) -> str | None:
    n = (name or "").strip().lower()
    return n if len(n) >= _MIN_TOKEN else None


def _text_blob(pages) -> str:
    parts: list[str] = []
    for p in pages or []:
        parts.append(p.get("title") or "")
        parts.append(p.get("meta_description") or "")
        parts.append(p.get("url") or "")
        parts.extend(p.get("internal_links") or [])
    return " ".join(parts).lower()


def _hosts_in_pages(pages) -> set[str]:
    hosts: set[str] = set()
    for p in pages or []:
        urls = [p.get("url"), p.get("canonical")] + list(p.get("internal_links") or [])
        for u in urls:
            h = _host_of(u or "")
            if h:
                hosts.add(h)
    return hosts


def _entry(p: dict, detection: str | None = None, matched_via: str | None = None) -> dict:
    e = {
        "name": p.get("name", ""),
        "url": p.get("url", ""),
        "category": p.get("category", ""),
        "authority": int(p.get("authority") or 0),
        "link_type": p.get("link_type", ""),
        "effort": p.get("effort", ""),
        "indexable": p.get("indexable", False),
        "sample_profile": p.get("sample_profile", ""),
    }
    if detection is not None:
        e["detection"] = detection
        e["matched_via"] = matched_via
    return e


def presence_audit(domain: str, category: str | None = None, top: int | None = None,
                   platforms: list[dict] | None = None,
                   pages: list[dict] | None = None) -> dict:
    """Audit directory presence for a brand domain.

    Returns `{"listed": [...], "gaps": [...], "summary": {...}}`. `listed` and `gaps`
    are platform entries (name, url, category, authority, ...); `listed` entries also
    carry `detection="heuristic"` and `matched_via` ("crawl" | "sample_profile").
    Gaps are sorted by authority descending (optionally truncated to `top`).
    """
    if platforms is None:
        platforms = load_platforms()
    if pages is None:
        pages = crawl_module.crawl(
            domain, f"https://{domain}", max_pages=_MAX_PAGES, respect_robots=True,
        )
    platforms = list(platforms or [])
    if category:
        platforms = [p for p in platforms if (p.get("category") or "") == category]

    root = _domain_root(domain)
    text = _text_blob(pages)
    hosts = _hosts_in_pages(pages)

    listed: list[dict] = []
    gaps: list[dict] = []
    for p in platforms:
        name_tok = _name_token(p.get("name"))
        host = _host_of(p.get("url"))
        sample = (p.get("sample_profile") or "").strip().lower()

        matched: str | None = None
        if (name_tok and name_tok in text) or (host and host in hosts):
            matched = "crawl"
        elif root and len(root) >= _MIN_TOKEN and sample and root in sample:
            matched = "sample_profile"

        if matched:
            listed.append(_entry(p, detection="heuristic", matched_via=matched))
        else:
            gaps.append(_entry(p))

    listed.sort(key=lambda e: e["authority"], reverse=True)
    gaps.sort(key=lambda e: e["authority"], reverse=True)
    full_gaps = list(gaps)
    if top is not None:
        gaps = gaps[:max(0, int(top))]

    by_category: dict[str, dict[str, int]] = {}
    def bump(cat: str, which: str) -> None:
        d = by_category.setdefault(cat or "uncategorized", {"listed": 0, "gaps": 0})
        d[which] += 1
    for e in listed:
        bump(e["category"], "listed")
    for e in full_gaps:
        bump(e["category"], "gaps")

    summary = {
        "domain": domain,
        "total_platforms": len(platforms),
        "listed_count": len(listed),
        "gap_count": len(full_gaps),
        "by_category": by_category,
    }
    return {"listed": listed, "gaps": gaps, "summary": summary}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _print(result: dict) -> None:
    s = result["summary"]
    print(f"presence audit: {s['domain']}")
    print(f"  listed: {s['listed_count']}   gaps: {s['gap_count']}   "
          f"total: {s['total_platforms']}")
    print()
    if result["listed"]:
        print("listed (heuristic — no live lookup):")
        for e in result["listed"]:
            print(f"  - {e['name']:<26} {e['category']}  (via {e['matched_via']})")
        print()
    if result["gaps"]:
        print("gaps (by authority — where to get listed next):")
        for e in result["gaps"]:
            print(f"  {e['authority']:>3}  {e['name']:<26} {e['category']}")


def cmd_audit(args) -> int:
    result = presence_audit(args.domain, category=getattr(args, "category", None),
                            top=getattr(args, "top", None))
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    _print(result)
    return 0


def register(sub) -> None:
    p = sub.add_parser("presence", help="directory-presence audit across 158 free platforms")
    sp = p.add_subparsers(dest="sub", metavar="SUB")

    a = sp.add_parser("audit", help="detect which platforms already reference the domain")
    a.add_argument("--domain", required=True, help="brand domain, e.g. example.com")
    a.add_argument("--category", help="restrict to one platform category")
    a.add_argument("--top", type=int, default=None, help="show only the top N gaps by authority")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_audit)
