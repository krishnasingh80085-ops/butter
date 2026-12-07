"""Competitor profiling for the AEO report. Owner: agent C.

For each competitor domain: what schema it ships, whether pricing and reviews are
visible on the homepage, whether llms.txt is a real and valid file, sitemap size,
how many AI crawlers robots.txt allows, and a decomposable ready score. Proxy
visibility numbers (questions appeared, top 3, visibility points) are copied from
the search-proxy aggregate when one is supplied, never guessed.

Honesty rules (docs/DECISIONS.md):
  - A site that refuses our script is "blocked to our script". It is never
    described as blocking AI bots unless robots.txt actually says so.
  - A score that could not be measured is None, not 0.
  - With an injected fetcher the ready score is not measured (it crawls live), so
    it stays None and the numbers come only from the pages we were given.

stdlib only.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from . import ax, crawlers, geoscore, llmstxt
from .crawl import fetch_page

DEFAULT_TIMEOUT = 10

BLOCKED_STATUSES = (401, 403, 429)
BLOCKED_NOTE = "blocked to our script"

_HTML_RE = re.compile(r"^\s*(?:<!doctype\s+html|<html|<head|<body)", re.IGNORECASE)
_SCRIPT_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_LOC_RE = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.IGNORECASE)

# $ amount, or an explicit price word. Kept narrow so "cost-effective" prose
# does not alone count as visible pricing.
_PRICE_RE = re.compile(
    r"\$\s?\d[\d,.]*"
    r"|\b(?:pricing|price list|fees?|hourly rate|flat fee|retainer|costs?)\b",
    re.IGNORECASE,
)
_REVIEW_RE = re.compile(
    r"\b(?:reviews?|ratings?|testimonials?|stars|rated|rated \d)\b", re.IGNORECASE
)

_GOV_RE = re.compile(r"\b(?:government|ministry|municipal|federal agency|public authority)\b",
                     re.IGNORECASE)
_MEDIA_RE = re.compile(r"\b(?:news|magazine|journal|editorial|press|breaking)\b",
                       re.IGNORECASE)
_FIRM_RE = re.compile(
    r"\b(?:law firms?|attorneys?|lawyers?|solicitors?|advocates?|legal services|"
    r"chambers|practice areas?|counsel)\b",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------- #
# fetching
# --------------------------------------------------------------------------- #

def _normalize_domain(domain: str) -> str:
    d = (domain or "").strip().lower().replace("\\", "/")
    if "://" in d:
        d = urlparse(d).hostname or ""
    else:
        d = d.split("/", 1)[0]
    if d:
        d = d.split("@", 1)[-1].split(":", 1)[0]
    return d.removeprefix("www.")


def _default_fetch(url: str) -> tuple[int, str]:
    try:
        status, data, _ctype = fetch_page(url, timeout=DEFAULT_TIMEOUT)
        return status, data.decode("utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001 - recorded as status 0, never raised
        return 0, str(e)


def _get(fetch, url: str) -> tuple[int, str]:
    """fetch(url) -> (status, html). Normalises bytes, bare strings and errors."""
    getter = fetch or _default_fetch
    try:
        result = getter(url)
    except Exception as e:  # noqa: BLE001
        return 0, str(e)
    if isinstance(result, tuple):
        status = result[0] if result else 0
        body = result[1] if len(result) > 1 else ""
    else:
        status, body = 200, result
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8", errors="replace")
    try:
        status = int(status or 0)
    except (TypeError, ValueError):
        status = 0
    return status, str(body or "")


# --------------------------------------------------------------------------- #
# extraction
# --------------------------------------------------------------------------- #

def _visible_text(html: str) -> str:
    text = _SCRIPT_RE.sub(" ", html or "")
    text = _TAG_RE.sub(" ", text)
    return " ".join(text.split())


def _title_of(html: str) -> str:
    m = _TITLE_RE.search(html or "")
    return " ".join(m.group(1).split()) if m else ""


def _collect_types(node, out: set[str], depth: int = 0) -> None:
    if node is None or depth > 6:
        return
    if isinstance(node, list):
        for item in node:
            _collect_types(item, out, depth + 1)
        return
    if not isinstance(node, dict):
        return
    kind = node.get("@type")
    if isinstance(kind, str):
        out.add(kind)
    elif isinstance(kind, list):
        for value in kind:
            if isinstance(value, str):
                out.add(value)
    for key in ("@graph", "mainEntity", "mainEntityOfPage", "itemListElement",
                "author", "publisher", "review", "aggregateRating"):
        if key in node:
            _collect_types(node[key], out, depth + 1)


def _schema_types(html: str) -> list[str]:
    found: set[str] = set()
    for block in ax.extract_jsonld(html or ""):
        _collect_types(block.get("json"), found)
    return sorted(found)


def _pricing_visible(text: str) -> bool:
    return bool(_PRICE_RE.search(text or ""))


def _review_visible(text: str) -> bool:
    return bool(_REVIEW_RE.search(text or ""))


def _llms_txt_ok(domain: str, fetch) -> bool:
    """True only for a real, valid llms.txt (an HTML page does not count)."""
    status, body = _get(fetch, f"https://{domain}/llms.txt")
    if status != 200:
        return False
    text = (body or "").strip()
    if not text or _HTML_RE.match(text):
        return False
    try:
        return bool(llmstxt.validate_llmstxt(text).get("ok"))
    except Exception:  # noqa: BLE001 - malformed input is simply not ok
        return False


def _sitemap_size(domain: str, fetch) -> int:
    url = f"https://{domain}/sitemap.xml"
    if fetch is None:
        try:
            return len(ax.fetch_sitemap_urls(url))
        except Exception:
            return 0
    status, body = _get(fetch, url)
    if status != 200:
        return 0
    return len(_LOC_RE.findall(body or ""))


def _robots_ai_allowed(domain: str, fetch) -> int:
    """Number of the vendored AI crawler tokens that robots.txt allows at root."""
    if fetch is None:
        try:
            rows = crawlers.crawler_access(domain)
        except Exception:
            return 0
        return sum(1 for r in rows if r.get("status") == "allowed")
    status, body = _get(fetch, f"https://{domain}/robots.txt")
    if status != 200:
        return 0
    try:
        statuses = crawlers.token_statuses(body)
    except Exception:
        return 0
    return sum(1 for s in statuses.values() if s == "allowed")


def _ready_score(domain: str, fetch) -> float | None:
    """GEO ready score, or None when it cannot be measured on this path."""
    if fetch is not None:
        return None  # an injected fetcher means no live crawl, so nothing to score
    try:
        result = geoscore.geo_score(domain)
        total = result.get("total")
        if isinstance(total, (int, float)):
            return float(total)
    except Exception:
        pass
    return None


def _type_of(domain: str, html: str, text: str, schema_types: list[str]) -> str:
    kinds = set(schema_types)
    title = _title_of(html)
    head = f"{title} {text[:1500]}".lower()
    if domain.endswith(".gov") or _GOV_RE.search(head):
        return "government"
    if "marketplace" in head or "Marketplace" in kinds:
        return "marketplace"
    if "directory" in head or "listing" in head:
        return "directory"
    if "NewsArticle" in kinds or "NewsMediaOrganization" in kinds or _MEDIA_RE.search(title):
        return "media"
    if "BlogPosting" in kinds or "Blog" in kinds:
        return "blog"
    if _FIRM_RE.search(head) or kinds & {"LegalService", "Attorney", "LawFirm"}:
        return "firm"
    return "firm"


# --------------------------------------------------------------------------- #
# proxy numbers
# --------------------------------------------------------------------------- #

def _as_int(value) -> int:
    try:
        if value is None:
            return 0
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return 0


def _proxy_fields(domain: str, aggregate) -> tuple[int, int, int]:
    """(questions_appeared, top3, visibility_points) from the proxy aggregate.

    Accepts the ProxyResult aggregate shapes: a per-domain mapping, a
    ``per_domain``/``by_domain`` mapping, or a ``share_of_voice`` list of rows.
    Anything missing is 0, never a guess.
    """
    if not isinstance(aggregate, dict) or not domain:
        return (0, 0, 0)
    candidates = (domain, "www." + domain)

    entry = None
    for key in candidates:
        if isinstance(aggregate.get(key), dict):
            entry = aggregate[key]
            break

    if entry is None:
        for group in ("per_domain", "by_domain", "domains"):
            rows = aggregate.get(group)
            if isinstance(rows, dict):
                for key in candidates:
                    if isinstance(rows.get(key), dict):
                        entry = rows[key]
                        break
                if entry is not None:
                    break

    if entry is None:
        for group in ("share_of_voice", "competitors", "rows"):
            rows = aggregate.get(group)
            if isinstance(rows, list):
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    host = _normalize_domain(str(row.get("domain") or row.get("host") or ""))
                    if host == domain:
                        entry = row
                        break

    if not isinstance(entry, dict):
        return (0, 0, 0)
    questions = _as_int(entry.get("questions_appeared", entry.get("questions")))
    top3 = _as_int(entry.get("top3", entry.get("top_3")))
    points = _as_int(entry.get("visibility_points", entry.get("points")))
    return (questions, top3, points)


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def _domain_list(domains) -> list[str]:
    raw = [domains] if isinstance(domains, str) else list(domains or [])
    out: list[str] = []
    for item in raw:
        d = _normalize_domain(str(item or ""))
        if d and d not in out:
            out.append(d)
    return out


def _profile_one(domain: str, fetch, proxy_aggregate) -> dict:
    note = ""
    status, body = _get(fetch, f"https://{domain}/")

    if status in BLOCKED_STATUSES:
        note = BLOCKED_NOTE
        html = ""
    elif status == 0:
        note = "unreachable to our script"
        html = ""
    elif status != 200:
        note = f"homepage returned {status}"
        html = ""
    else:
        html = body or ""

    text = _visible_text(html)
    schema_types = _schema_types(html) if html else []
    pricing = _pricing_visible(text) if html else False
    reviews = _review_visible(text) if html else False
    llms_ok = _llms_txt_ok(domain, fetch) if not note else False
    sitemap = _sitemap_size(domain, fetch) if not note else 0
    robots_ok = _robots_ai_allowed(domain, fetch) if not note else 0
    ready = _ready_score(domain, fetch) if not note else None
    kind = _type_of(domain, html, text, schema_types) if html else "unknown"

    questions, top3, points = _proxy_fields(domain, proxy_aggregate)

    return {
        "domain": domain,
        "type": kind,
        "llms_txt_ok": bool(llms_ok),
        "sitemap_size": sitemap,
        "robots_ai_allowed": robots_ok,
        "schema_types": schema_types,
        "pricing_visible": bool(pricing),
        "review_visible": bool(reviews),
        "ready_score": ready,
        "questions_appeared": questions,
        "top3": top3,
        "visibility_points": points,
        "note": note,
    }


def profile(domains, fetch=None, proxy_aggregate=None) -> list[dict]:
    """Profile each competitor domain into a CompetitorProfile dict.

    ``fetch`` is an injectable ``fetch(url) -> (status, html)``; with it supplied
    the ready score is left None because no live crawl happens. ``proxy_aggregate``
    is the search proxy's aggregate dict, used only to copy visibility counts.
    """
    return [_profile_one(d, fetch, proxy_aggregate) for d in _domain_list(domains)]
