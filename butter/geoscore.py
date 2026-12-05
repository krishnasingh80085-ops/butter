"""Decomposable GEO score. Owner: agent A.

A reference-likelihood score over explicit components — crawl access, authority,
query fit, indexability, link value — mirroring the awesome-geo scoring model.
NEVER emit a single opaque 0-100: always print the component scores so the number
is auditable. Reuse `butter.data.load_crawlers`, `butter.data.load_platforms`,
`butter.crawl` and `butter.ax` signals.

Components (each 0-1):
- crawl_access — fraction of the 25 vendored AI crawlers allowed by robots.txt.
- authority     — Open-PageRank-style score mapped from a known platform's DR, else
                  estimated from page count + title/meta presence.
- query_fit     — title + meta description quality across crawled pages.
- indexability  — canonical presence (or a platform's indexable flag).
- link_value    — internal-link density across crawled pages.

CLI: `butter score --domain d [--json]` -> components + total.
"""
from __future__ import annotations

import json
import re
import urllib.request
from urllib.parse import urlparse

from . import crawl
from .data import load_crawlers, load_platforms

N_COMPONENTS = 5


def normalize_domain(domain: str) -> str:
    d = (domain or "").strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = d.split("/")[0].split(":")[0].strip()
    return d.removeprefix("www.")


# --------------------------------------------------------------------------- #
# fetching
# --------------------------------------------------------------------------- #

def _fetch_robots(domain: str, timeout: int = 5) -> tuple[int, str]:
    url = f"https://{normalize_domain(domain)}/robots.txt"
    req = urllib.request.Request(url, headers={"User-Agent": crawl.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", getattr(resp, "code", 200)) or 200)
            data = resp.read()
            text = data.decode("utf-8", errors="replace") if isinstance(data, (bytes, bytearray)) else str(data)
        return status, text
    except Exception:
        return 0, ""


def _match_platform(domain: str, platforms: list[dict]) -> dict | None:
    dom = normalize_domain(domain)
    for p in platforms:
        host = (urlparse(p.get("url", "")).hostname or "").lower().removeprefix("www.")
        if host == dom:
            return p
    return None


# --------------------------------------------------------------------------- #
# components
# --------------------------------------------------------------------------- #

def _crawler_allowed(ua: str, rules: list[dict]) -> bool:
    """Whether a crawler token is allowed at the root path, given robots rules."""
    token = (ua or "").strip().lower()
    own = [r for r in rules if r.get("agent") == token]
    if own:
        return crawl.path_allowed("/", own)
    wild = [r for r in rules if r.get("agent") == "*"]
    if wild:
        return crawl.path_allowed("/", wild)
    return True


def _crawl_access(domain: str, timeout: int = 5) -> float:
    status, text = _fetch_robots(domain, timeout)
    rules = crawl.parse_robots(text)["rules"] if status == 200 else []
    crawlers = load_crawlers()
    if not crawlers:
        return 0.0
    allowed = sum(1 for c in crawlers if _crawler_allowed(c.get("ua", ""), rules))
    return allowed / len(crawlers)


def _authority(platform: dict | None, pages: list[dict]) -> float:
    if platform is not None:
        dr = platform.get("authority")
        if isinstance(dr, (int, float)):
            return min(1.0, max(0.0, float(dr) / 100.0))
    n_ok = len([p for p in pages if p.get("status") == 200])
    has_title = any(p.get("title") for p in pages)
    has_meta = any(p.get("meta_description") for p in pages)
    score = 0.0
    if has_title:
        score += 0.3
    if has_meta:
        score += 0.2
    score += 0.1 * min(n_ok, 5)
    return min(1.0, score)


def _query_fit(pages: list[dict]) -> float:
    ok = [p for p in pages if p.get("status") == 200]
    if not ok:
        return 0.0
    score = 0.0
    score += 0.4 * (sum(1 for p in ok if p.get("title")) / len(ok))
    score += 0.3 * (sum(1 for p in ok if p.get("meta_description")) / len(ok))
    titles = [p.get("title") for p in ok if p.get("title")]
    if titles:
        good = sum(1 for t in titles if 10 <= len(t) <= 70)
        score += 0.3 * (good / len(titles))
    return min(1.0, score)


def _indexability(platform: dict | None, pages: list[dict]) -> float:
    if platform is not None and "indexable" in platform:
        return 1.0 if platform.get("indexable") else 0.0
    ok = [p for p in pages if p.get("status") == 200]
    if not ok:
        return 0.0
    return sum(1 for p in ok if p.get("canonical")) / len(ok)


def _link_value(pages: list[dict]) -> float:
    uniq: set[str] = set()
    for p in pages:
        for link in (p.get("internal_links") or []):
            uniq.add(link)
    return min(1.0, len(uniq) / 20.0)


# --------------------------------------------------------------------------- #
# score
# --------------------------------------------------------------------------- #

def geo_score(domain: str, max_pages: int = 10, timeout: int = 5) -> dict:
    """Compute the decomposable GEO score for a domain.

    Returns {domain, components: {crawl_access, authority, query_fit,
    indexability, link_value}, total: 0-100, n_components}.
    """
    dom = normalize_domain(domain)
    start_url = f"https://{dom}"
    pages = crawl.crawl(dom, start_url, max_pages=max_pages, delay=0.0,
                        respect_robots=False, timeout=timeout)

    platforms = load_platforms()
    platform = _match_platform(dom, platforms)

    components = {
        "crawl_access": _crawl_access(dom, timeout),
        "authority": _authority(platform, pages),
        "query_fit": _query_fit(pages),
        "indexability": _indexability(platform, pages),
        "link_value": _link_value(pages),
    }
    components = {k: round(v, 4) for k, v in components.items()}
    total = round(100.0 * sum(components.values()) / len(components), 1)

    return {
        "domain": dom,
        "components": components,
        "total": total,
        "n_components": len(components),
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_geo_score(args) -> int:
    try:
        result = geo_score(args.domain)
    except Exception as e:  # noqa: BLE001 - surface any failure to the user
        print(f"error: score failed: {e}")
        return 1

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    c = result["components"]
    print(f"GEO score — {result['domain']}")
    for key, value in c.items():
        print(f"  {key:<14} {value:.3f}")
    print(f"  {'total':<14} {result['total']}/100  ({result['n_components']} components)")
    return 0


def register(sub) -> None:
    p = sub.add_parser("score", help="decomposable GEO score for a domain")
    p.add_argument("--domain", required=True, help="domain to score, e.g. example.com")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(func=cmd_geo_score)
