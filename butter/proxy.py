"""Search proxy runner: how visible a domain is for buyer questions.

For each generated buyer question we run a plain web search through a backend
and record the top ten results: whether the client domain appears, at what
rank, who shares the result page, and what kind of source each result is.

This is a search proxy, not Google itself and not an AI answer engine. Results
vary per run; report counts and shares, not a single yes or no. Output carries
``backend`` so no reader mistakes the source. stdlib only.
"""
from __future__ import annotations

import time

from .contracts import ProxyResult
from .search_backends import domain_of, registrable_domain

PROXY_LABEL = "search proxy"

_GOV_TLDS = (".gov", ".mil", ".gc.ca")
_GOV_MULTI = (
    ".gov.uk", ".gov.au", ".gov.in", ".gov.nz", ".gov.za", ".gov.br",
    ".gob.mx", ".gob.es", ".gouv.fr", ".bund.de",
)

_DIRECTORY_DOMAINS = {
    "yelp.com", "avvo.com", "findlaw.com", "clutch.co", "g2.com", "capterra.com",
    "thumbtack.com", "justdial.com", "trustpilot.com", "glassdoor.com",
    "indeed.com", "nolo.com", "lawyers.com", "martindale.com", "reddit.com",
    "quora.com", "producthunt.com", "goodfirms.co", "sortlist.com",
}

_MEDIA_DOMAINS = {
    "forbes.com", "techcrunch.com", "nytimes.com", "reuters.com", "bloomberg.com",
    "bbc.com", "bbc.co.uk", "cnn.com", "theguardian.com", "wsj.com",
    "businessinsider.com", "inc.com", "entrepreneur.com", "law.com",
    "abajournal.com", "axios.com", "wired.com", "ft.com", "economist.com",
}

_BLOG_DOMAINS = {
    "medium.com", "substack.com", "blogspot.com", "wordpress.com", "dev.to",
    "hashnode.com", "ghost.io", "tumblr.com", "quora.com",
}


def visibility_points(rank: int) -> int:
    """Points earned at a rank: rank 1 earns 10, rank 10 earns 1, off page 0."""
    try:
        r = int(rank)
    except (TypeError, ValueError):
        return 0
    if r < 1 or r > 10:
        return 0
    return 11 - r


def _host_matches(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


def classify_source(host: str) -> str:
    """Heuristic source type: government, directory, media, blog, or firm."""
    host = (host or "").lower().strip(".")
    if not host:
        return "firm"
    if host.endswith(_GOV_TLDS) or any(host.endswith(s) for s in _GOV_MULTI):
        return "government"
    if any(_host_matches(host, d) for d in _DIRECTORY_DOMAINS):
        return "directory"
    if any(_host_matches(host, d) for d in _MEDIA_DOMAINS):
        return "media"
    if any(_host_matches(host, d) for d in _BLOG_DOMAINS):
        return "blog"
    labels = host.split(".")
    if labels and labels[0] in ("blog", "news"):
        return "blog"
    if "directory" in host or "list" in labels:
        return "directory"
    return "firm"


def _normalize_domain(domain: str) -> str:
    d = (domain or "").strip().lower()
    d = d.removeprefix("https://").removeprefix("http://")
    d = d.split("/")[0]
    return d.removeprefix("www.")


def _is_client(host: str, domain: str) -> bool:
    if not host or not domain:
        return False
    host = host.removeprefix("www.")
    return host == domain or host.endswith("." + domain)


def _normalize_hits(raw_hits, limit: int) -> list[dict]:
    hits: list[dict] = []
    for idx, raw in enumerate(raw_hits or []):
        if not isinstance(raw, dict):
            continue
        url = raw.get("url", "")
        if not url:
            continue
        host = domain_of(url) or (raw.get("domain") or "").lower().removeprefix("www.")
        try:
            rank = int(raw.get("rank") or idx + 1)
        except (TypeError, ValueError):
            rank = idx + 1
        hits.append({
            "rank": rank,
            "url": url,
            "domain": host,
            "title": raw.get("title", ""),
        })
        if len(hits) >= limit:
            break
    return hits


def run(questions: list[dict], domain: str, backend, limit: int = 10,
        delay: float = 0.0) -> ProxyResult:
    """Run every question through the search backend and aggregate visibility.

    Returns a ProxyResult dict shaped in butter/contracts.py. ``backend`` records
    which backend produced the results; the aggregate is a search proxy.
    """
    client = _normalize_domain(domain)
    out_questions: list[dict] = []
    presence = 0
    top3 = 0
    per_intent: dict[str, dict] = {}
    points_by_domain: dict[str, int] = {}
    source_counts: dict[str, int] = {}
    source_hosts: dict[str, str] = {}

    total = len(questions)
    errors = 0
    for idx, q in enumerate(questions):
        prompt = q.get("prompt", "")
        intent = q.get("intent", "")
        errored = False
        try:
            raw_hits = backend.search(prompt, limit=limit)
        except TypeError:
            try:
                raw_hits = backend.search(prompt)
            except Exception:
                raw_hits = []
                errored = True
        except Exception:
            raw_hits = []
            errored = True
        if errored:
            errors += 1
        hits = _normalize_hits(raw_hits, limit)

        ranks = [h["rank"] for h in hits if _is_client(h["domain"], client)]
        present = bool(ranks)
        client_rank = min(ranks) if ranks else None
        if present:
            presence += 1
            if client_rank is not None and client_rank <= 3:
                top3 += 1

        if not errored:
            bucket = per_intent.setdefault(intent, {"presence": 0, "n": 0})
            bucket["n"] += 1
            if present:
                bucket["presence"] += 1

        for h in hits:
            reg = registrable_domain(h["domain"])
            if not reg:
                continue
            points_by_domain[reg] = points_by_domain.get(reg, 0) + visibility_points(h["rank"])
            source_counts[reg] = source_counts.get(reg, 0) + 1
            source_hosts.setdefault(reg, h["domain"])

        out_questions.append({
            "id": q.get("id", ""),
            "intent": intent,
            "prompt": prompt,
            "top": hits,
            "client_present": present,
            "client_rank": client_rank,
        })

        if delay and idx < total - 1:
            time.sleep(delay)

    share_of_voice = [
        {"domain": d, "points": p}
        for d, p in sorted(points_by_domain.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    source_map = [
        {
            "domain": d,
            "count": c,
            "type": classify_source(source_hosts.get(d, d)),
        }
        for d, c in sorted(source_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    aggregate = {
        "presence": presence,
        "presence_n": total - errors,
        "top3": top3,
        "top3_n": total - errors,
        "per_intent": per_intent,
        "share_of_voice": share_of_voice,
        "source_map": source_map,
        "label": PROXY_LABEL,
        "attempted": total,
        "errors": errors,
        "blocked": bool(total and errors == total),
    }
    backend_name = getattr(backend, "name", None) or type(backend).__name__
    return {
        "backend": backend_name,
        "questions": out_questions,
        "aggregate": aggregate,
    }
