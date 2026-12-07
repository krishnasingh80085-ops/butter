"""Real site audit for the Butter pipeline. Owner: agent A.

Crawls a domain (sitemap first, breadth-first from '/' as fallback), parses each
page for the signals an AI answer engine needs, and returns the ``SiteAudit``
contract from ``butter.contracts``: per-page ``PageRecord`` dicts plus a site
aggregate with a decomposed readiness score.

Everything is injectable through ``fetch(url) -> (status, html)`` so the whole
module runs offline in tests. The default fetch is plain ``urllib`` using
``butter.crawl.USER_AGENT``.

CLI:
    python -m butter.site_audit example.com --max-pages 50 --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.request import Request, urlopen

from .ax import extract_jsonld
from .crawl import DEFAULT_TIMEOUT, USER_AGENT, parse_robots

# A page under this many visible words is too thin for an answer engine to quote.
THIN_WORDS = 320

# Alt text that technically exists but tells a crawler nothing.
GENERIC_ALT = {"image", "photo", "picture", "img", "graphic", "screenshot", "icon"}

ARTICLE_TYPES = {
    "Article",
    "BlogPosting",
    "NewsArticle",
    "TechArticle",
    "Report",
    "LiveBlogPosting",
    "AnalysisNewsArticle",
}

# Path fragments that mark an editorial page (where dates and authors matter).
BLOG_MARKERS = (
    "/blog", "/article", "/articles", "/news", "/insight", "/insights",
    "/post", "/posts", "/resource", "/resources", "/guide", "/guides",
)

# Asset extensions that are never HTML pages.
SKIP_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp", ".avif",
    ".pdf", ".zip", ".gz", ".tar", ".mp4", ".mov", ".webm", ".mp3", ".wav",
    ".css", ".js", ".json", ".xml", ".rss", ".txt", ".woff", ".woff2", ".ttf",
)

_DATE_RE = re.compile(r"\b20\d{2}\b")
_AUTHOR_RE = re.compile(r"(?i)\b(written\s+by|byline|author)\b")


def normalize_domain(domain: str) -> str:
    """Strip scheme, path and a leading www from a domain or URL."""
    d = (domain or "").strip().lower()
    d = re.sub(r"^[a-z]+://", "", d)
    d = d.split("/")[0].split("?")[0].split("#")[0].strip()
    d = d.split(":")[0].strip()
    return d.removeprefix("www.")


def _same_site(url: str, domain: str) -> bool:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    dom = normalize_domain(domain)
    return bool(host and dom) and (host == dom or host.endswith("." + dom))


def _is_page_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    if not parsed.hostname:
        return False
    path = (parsed.path or "/").lower()
    if any(path.endswith(ext) for ext in SKIP_EXTENSIONS):
        return False
    if any(frag in path for frag in ("/wp-json", "/cdn-cgi", "/feed")):
        return False
    return True


def _is_blog_path(url: str) -> bool:
    path = urlparse(url).path.lower()
    return any(marker in path for marker in BLOG_MARKERS)


# --------------------------------------------------------------------------- #
# HTML parsing
# --------------------------------------------------------------------------- #

class _AuditParser(HTMLParser):
    """Extract title, meta, headings, images, tables, links and visible text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.meta_description = ""
        self.meta_author = False
        self.meta_date = False
        self.time_datetime = False
        self.h1s: list[str] = []
        self.images = 0
        self.images_missing_alt = 0
        self.tables = 0
        self.links: list[str] = []
        self._text: list[str] = []
        self._in_title = False
        self._head_depth = 0
        self._skip_depth = 0
        self._h1_depth = 0
        self._h1_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "head":
            self._head_depth += 1
        elif tag == "body":
            # Be tolerant of pages that never close <head>.
            self._head_depth = 0
            self._in_title = False
        elif tag in ("script", "style", "noscript"):
            self._skip_depth += 1
        elif tag == "meta":
            name = (a.get("name") or a.get("property") or "").lower()
            content = (a.get("content") or "").strip()
            if name == "description" and not self.meta_description:
                self.meta_description = content
            elif name in ("author", "article:author", "byl", "dc.creator"):
                self.meta_author = True
            elif name in (
                "article:published_time", "article:modified_time", "date",
                "pubdate", "publish-date", "publish_date", "dc.date",
            ):
                self.meta_date = True
        elif tag == "img":
            self.images += 1
            alt = a.get("alt")
            if alt is None or not alt.strip() or alt.strip().lower() in GENERIC_ALT:
                self.images_missing_alt += 1
        elif tag == "h1":
            self._h1_depth += 1
            self._h1_buf = []
        elif tag == "table":
            self.tables += 1
        elif tag == "time":
            if a.get("datetime"):
                self.time_datetime = True
        elif tag == "a":
            href = a.get("href")
            if href:
                self.links.append(href)
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if "author" in rel:
                self.meta_author = True

    def handle_startendtag(self, tag: str, attrs) -> None:
        # Self-closing <img/> in XHTML never gets a matching end tag.
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        elif tag == "head":
            self._head_depth = max(0, self._head_depth - 1)
        elif tag in ("script", "style", "noscript"):
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag == "h1" and self._h1_depth > 0:
            self._h1_depth -= 1
            text = " ".join("".join(self._h1_buf).split())
            if text:
                self.h1s.append(text)
            self._h1_buf = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._head_depth > 0 or self._skip_depth > 0:
            return
        if self._h1_depth > 0:
            self._h1_buf.append(data)
        self._text.append(data)

    @property
    def title(self) -> str:
        return " ".join("".join(self.title_parts).split())

    @property
    def text(self) -> str:
        return " ".join(" ".join(self._text).split())


def _jsonld_walk(blocks: list[dict]) -> tuple[list[str], list[str], bool, bool]:
    """Return (types, sameAs urls, saw date key, saw author key) from JSON-LD."""
    types: list[str] = []
    sameas: list[str] = []
    has_date = False
    has_author = False

    def walk(node) -> None:
        nonlocal has_date, has_author
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, str):
                types.append(t)
            elif isinstance(t, list):
                types.extend(x for x in t if isinstance(x, str))
            if "datePublished" in node or "dateModified" in node:
                has_date = True
            if "author" in node:
                has_author = True
            sa = node.get("sameAs")
            if isinstance(sa, str):
                sameas.append(sa)
            elif isinstance(sa, list):
                sameas.extend(x for x in sa if isinstance(x, str))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for block in blocks:
        walk(block.get("json"))
    return types, sameas, has_date, has_author


def parse_page(url: str, status: int, html: str) -> tuple[dict, dict]:
    """Parse one page into a PageRecord plus extras (sameAs, discovered links)."""
    parser = _AuditParser()
    if html:
        try:
            parser.feed(html)
        except Exception:
            pass

    text = parser.text
    words = len(text.split())
    types, sameas, ld_date, ld_author = _jsonld_walk(extract_jsonld(html or ""))
    has_date = ld_date or parser.meta_date or parser.time_datetime or bool(_DATE_RE.search(text))
    has_author = ld_author or parser.meta_author or bool(_AUTHOR_RE.search(text))

    issues: list[str] = []
    if status >= 400 or status == 0:
        issues.append("http_error")
    else:
        if words < THIN_WORDS:
            issues.append("thin")
        if len(parser.h1s) > 1:
            issues.append("multi_h1")
        if parser.images_missing_alt > 0:
            issues.append("no_alt")
        if _is_blog_path(url) and not (set(types) & ARTICLE_TYPES):
            issues.append("no_article_schema")
        if not has_date:
            issues.append("missing_date")
        if not has_author:
            issues.append("missing_author")

    record = {
        "url": url,
        "status": status,
        "title": parser.title,
        "desc": parser.meta_description,
        "h1_count": len(parser.h1s),
        "h1": parser.h1s[0] if parser.h1s else "",
        "words": words,
        "images": parser.images,
        "images_missing_alt": parser.images_missing_alt,
        "schema_types": types,
        "has_date": has_date,
        "has_author": has_author,
        "tables": parser.tables,
        "issues": issues,
    }
    extras = {"sameas": sameas, "links": parser.links, "text": text}
    return record, extras


# --------------------------------------------------------------------------- #
# fetching and discovery
# --------------------------------------------------------------------------- #

def default_fetch(url: str, timeout: int = DEFAULT_TIMEOUT) -> tuple[int, str]:
    """Fetch a URL with the Butter user agent. Returns (status, body); 0 on error."""
    req = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xml,*/*"},
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", getattr(resp, "code", 200)) or 200)
            data = resp.read()
        body = data.decode("utf-8", errors="replace") if isinstance(data, (bytes, bytearray)) else str(data)
        return status, body
    except Exception:
        return 0, ""


_LOC_RE = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.IGNORECASE | re.DOTALL)


def _sitemap_candidates(domain: str, fetch) -> list[str]:
    base = f"https://{domain}"
    sitemaps: list[str] = []
    status, text = fetch(f"{base}/robots.txt")
    if status == 200 and text:
        sitemaps = list(parse_robots(text).get("sitemaps", []))
    if not sitemaps:
        sitemaps = [
            f"{base}/sitemap.xml",
            f"{base}/sitemap_index.xml",
            f"{base}/wp-sitemap.xml",
        ]
    return sitemaps


def _urls_from_sitemaps(sitemaps: list[str], fetch, max_sitemaps: int = 6) -> list[str]:
    """Collect <loc> page URLs, following one level of sitemap index."""
    urls: list[str] = []
    seen: set[str] = set()
    pending = list(sitemaps)
    fetched = 0
    while pending and fetched < max_sitemaps:
        sm = pending.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        fetched += 1
        status, text = fetch(sm)
        if status != 200 or not text:
            continue
        is_index = "<sitemapindex" in text.lower()
        for loc in _LOC_RE.findall(text):
            loc = loc.strip()
            if not loc:
                continue
            if is_index:
                if loc not in seen:
                    pending.append(loc)
            elif not urlparse(loc).path.lower().endswith((".xml", ".xml.gz")):
                urls.append(loc)
    return urls


def _dedupe(urls: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def discover(domain: str, max_pages: int, fetch, delay: float = 0.0) -> tuple[list[str], dict]:
    """Return (urls, cache) for a domain, sitemap first then BFS from '/'.

    ``cache`` maps url -> (status, html) for pages fetched during BFS so the
    audit loop does not fetch them twice.
    """
    base = f"https://{domain}/"
    sitemap_urls = _urls_from_sitemaps(_sitemap_candidates(domain, fetch), fetch)
    sitemap_urls = [u for u in sitemap_urls if _same_site(u, domain) and _is_page_url(u)]
    if sitemap_urls:
        urls = _dedupe([base] + sitemap_urls)[:max_pages]
        return urls, {}

    # Fallback: breadth-first crawl using the same injectable fetch.
    cache: dict[str, tuple[int, str]] = {}
    queue: list[str] = [base]
    seen: set[str] = {base}
    urls: list[str] = []
    while queue and len(urls) < max_pages:
        url = queue.pop(0)
        status, html = fetch(url)
        cache[url] = (status, html)
        if status != 200 or not html:
            continue
        urls.append(url)
        _, extras = parse_page(url, status, html)
        for href in extras["links"]:
            link = urldefrag(urljoin(url, href))[0]
            if link in seen or not _same_site(link, domain) or not _is_page_url(link):
                continue
            seen.add(link)
            queue.append(link)
        if delay and queue and len(urls) < max_pages:
            time.sleep(delay)
    return urls, cache


# --------------------------------------------------------------------------- #
# aggregate
# --------------------------------------------------------------------------- #

def _ratio(part: int, whole: int) -> float:
    return (part / whole) if whole else 0.0


def _aggregate(domain: str, pages: list[dict], extras: list[dict]) -> dict:
    analyzable = [p for p in pages if p["status"] == 200 and p["words"] > 0]
    n = len(analyzable)

    schema_inventory: dict[str, int] = {}
    sameas: list[str] = []
    for p, extra in zip(pages, extras):
        if p["status"] != 200:
            continue
        for t in sorted(set(p["schema_types"])):
            schema_inventory[t] = schema_inventory.get(t, 0) + 1
        sameas.extend(extra.get("sameas", []))

    if n:
        content_depth = _ratio(sum(1 for p in analyzable if p["words"] >= THIN_WORDS), n)
        headings = _ratio(sum(1 for p in analyzable if p["h1_count"] == 1), n)
        total_images = sum(p["images"] for p in analyzable)
        image_alt = 1.0 - _ratio(sum(p["images_missing_alt"] for p in analyzable), total_images)
        schema = _ratio(sum(1 for p in analyzable if p["schema_types"]), n)
        freshness = _ratio(sum(1 for p in analyzable if p["has_date"]), n)
        authorship = _ratio(sum(1 for p in analyzable if p["has_author"]), n)
        components = {
            "content_depth": round(content_depth, 4),
            "headings": round(headings, 4),
            "image_alt": round(image_alt, 4),
            "schema": round(schema, 4),
            "freshness": round(freshness, 4),
            "authorship": round(authorship, 4),
        }
        blog = [p for p in analyzable if _is_blog_path(p["url"])]
        if blog:
            article = sum(
                1 for p in blog if set(p["schema_types"]) & ARTICLE_TYPES
            )
            components["article_schema"] = round(_ratio(article, len(blog)), 4)
        ready_score = round(100.0 * sum(components.values()) / len(components), 1)
    else:
        components = {
            "content_depth": 0.0,
            "headings": 0.0,
            "image_alt": 0.0,
            "schema": 0.0,
            "freshness": 0.0,
            "authorship": 0.0,
        }
        ready_score = 0.0

    return {
        "page_count": len(pages),
        "images": sum(p["images"] for p in pages),
        "images_missing_alt": sum(p["images_missing_alt"] for p in pages),
        "thin_pages": [p["url"] for p in pages if "thin" in p["issues"]],
        "multi_h1_pages": [p["url"] for p in pages if "multi_h1" in p["issues"]],
        "schema_inventory": schema_inventory,
        "sameas": _dedupe(sameas),
        "ready_score": ready_score,
        "ready_components": components,
    }


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def audit_site(
    domain: str,
    max_pages: int = 200,
    delay: float = 0.0,
    fetch=None,
) -> dict:
    """Audit a domain and return the SiteAudit contract.

    ``fetch(url)`` must return ``(status: int, html: str)``; default is a real
    HTTP GET with the Butter user agent. Pages come from the sitemap when one is
    found (robots.txt then /sitemap.xml), otherwise from a breadth-first crawl
    starting at '/'. No network happens when a fetch is injected.
    """
    dom = normalize_domain(domain)
    if not dom:
        raise ValueError("audit_site needs a domain, e.g. example.com")
    fetch = fetch or default_fetch

    urls, cache = discover(dom, max_pages, fetch, delay=delay)
    pages: list[dict] = []
    extras: list[dict] = []
    for i, url in enumerate(urls[:max_pages]):
        if url in cache:
            status, html = cache[url]
        else:
            status, html = fetch(url)
            if delay and i < len(urls) - 1:
                time.sleep(delay)
        record, extra = parse_page(url, status, html or "")
        pages.append(record)
        extras.append(extra)

    site = _aggregate(dom, pages, extras)
    return {"domain": dom, "pages": pages, "site": site}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="butter-site-audit",
        description="Audit a site's AI-readiness signals and print the SiteAudit JSON.",
    )
    parser.add_argument("domain", help="domain to audit, e.g. example.com")
    parser.add_argument("--max-pages", type=int, default=200)
    parser.add_argument("--delay", type=float, default=0.0)
    parser.add_argument("--json", action="store_true", help="emit the full JSON")
    parser.add_argument("--out", help="write the JSON to this path")
    args = parser.parse_args(argv)

    result = audit_site(args.domain, max_pages=args.max_pages, delay=args.delay)
    payload = json.dumps(result, indent=2, ensure_ascii=False)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(payload)
    if args.json or args.out:
        if not args.out:
            print(payload)
        return 0

    site = result["site"]
    print(f"site audit for {result['domain']}")
    print(f"  pages            {site['page_count']}")
    print(f"  images           {site['images']} ({site['images_missing_alt']} missing alt)")
    print(f"  thin pages       {len(site['thin_pages'])}")
    print(f"  multi-h1 pages   {len(site['multi_h1_pages'])}")
    print(f"  schema types     {', '.join(site['schema_inventory']) or 'none'}")
    print(f"  ready score      {site['ready_score']}/100")
    for name, value in site["ready_components"].items():
        print(f"    {name:<15} {value:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
