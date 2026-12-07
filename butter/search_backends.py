"""Search backends for the Butter search proxy (stdlib only).

A backend turns a query into a ranked list of result dicts:

    {"rank": 1, "url": "...", "domain": "example.com", "title": "..."}

Backends return at most ``limit`` hits (10 by default). The DuckDuckGo backend
reads the plain HTML endpoint with a browser user agent. It is a proxy for
search visibility, never Google itself, and markup can change: parsing is
tolerant and returns [] rather than inventing results.

Bing needs an API key. Without one it raises ``SearchError("blocked: no
credentials ...")``. No backend ever fabricates a result.
"""
from __future__ import annotations

import os
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

DEFAULT_LIMIT = 10
DEFAULT_TIMEOUT = 15

_MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au",
    "co.in", "com.br", "co.nz", "co.za", "com.sg", "com.mx", "co.jp",
    "com.hk", "com.cn",
}


class SearchError(RuntimeError):
    """Raised when a backend cannot return results (blocked, no key, HTTP error)."""


def domain_of(url: str) -> str:
    """Hostname of a URL, lowercased, without a leading www."""
    try:
        host = (urlparse(url or "").hostname or "").lower().strip(".")
    except Exception:
        return ""
    return host.removeprefix("www.")


def registrable_domain(host: str) -> str:
    """Best-effort registrable domain, so www and subdomains merge.

    Not a full public suffix list. Handles the common multi-part suffixes plus
    unknown two-label country endings by taking the last three labels when the
    second to last is a short generic label.
    """
    host = (host or "").lower().strip(".")
    if not host:
        return ""
    labels = host.split(".")
    if len(labels) <= 2:
        return host
    if ".".join(labels[-2:]) in _MULTI_PART_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _clean_href(href: str) -> str:
    href = (href or "").strip()
    if not href:
        return ""
    if href.startswith("/l/?"):
        # Relative DuckDuckGo redirect form.
        qs = parse_qs(urlparse(href).query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    host = (parsed.hostname or "").lower()
    if host.endswith("duckduckgo.com") or host == "duck.com":
        qs = parse_qs(parsed.query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
        return ""
    if parsed.scheme not in ("http", "https"):
        return ""
    return href


class _DDGParser(HTMLParser):
    """Collect result anchors from DuckDuckGo HTML (html and lite variants)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict] = []
        self._href = ""
        self._parts: list[str] = []
        self._active = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag != "a":
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if "result__a" in classes or "result-link" in classes:
            self._href = attrs.get("href") or ""
            self._parts = []
            self._active = True

    def handle_data(self, data: str) -> None:
        if self._active:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._active:
            self._active = False
            url = _clean_href(self._href)
            title = " ".join("".join(self._parts).split())
            if url:
                self.results.append({"url": url, "title": title})
            self._href = ""
            self._parts = []


def parse_ddg_html(html: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
    """Parse a DuckDuckGo HTML results page into ranked hit dicts."""
    parser = _DDGParser()
    try:
        parser.feed(html or "")
    except Exception:
        return []
    hits: list[dict] = []
    seen: set[str] = set()
    for item in parser.results:
        url = item["url"]
        if not url or url in seen:
            continue
        host = domain_of(url)
        if not host:
            continue
        seen.add(url)
        hits.append({
            "rank": len(hits) + 1,
            "url": url,
            "domain": host,
            "title": item["title"],
        })
        if len(hits) >= limit:
            break
    return hits


class DuckDuckGoBackend:
    """DuckDuckGo HTML endpoint. No key. Tolerant of markup drift.

    The plain GET form is often answered with an HTTP 202 challenge, so the
    primary path is a form POST to the html endpoint, with the lite endpoint as
    a fallback. If every attempt is blocked it raises SearchError; an empty
    result is never presented as a measured zero.
    """

    name = "ddg"

    HTML_ENDPOINT = "https://html.duckduckgo.com/html/"
    LITE_ENDPOINT = "https://lite.duckduckgo.com/lite/"

    def __init__(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout

    def _request(self, url: str, data: bytes | None = None) -> str:
        headers = {
            "User-Agent": BROWSER_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = Request(url, data=data, headers=headers)
        with urlopen(req, timeout=self.timeout) as resp:
            status = int(getattr(resp, "status", getattr(resp, "code", 200)) or 200)
            body = resp.read()
        if status != 200:
            raise SearchError(f"duckduckgo returned HTTP {status}")
        return body.decode("utf-8", errors="replace")

    def search(self, query: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
        query = (query or "").strip()
        if not query:
            return []
        form = urlencode({"q": query}).encode()
        last_error = ""
        try:
            hits = parse_ddg_html(self._request(self.HTML_ENDPOINT, data=form), limit)
            if hits:
                return hits
        except Exception as e:  # noqa: BLE001 - try the fallback endpoint
            last_error = str(e)
        try:
            url = self.LITE_ENDPOINT + "?" + urlencode({"q": query})
            hits = parse_ddg_html(self._request(url), limit)
            if hits:
                return hits
        except Exception as e:  # noqa: BLE001
            last_error = str(e)
        if last_error:
            raise SearchError(f"search failed: {last_error}")
        return []


class BingBackend:
    """Bing Web Search API. Requires a key; refuses to fake results without one."""

    name = "bing"

    def __init__(self, api_key: str | None = None,
                 endpoint: str = "https://api.bing.microsoft.com/v7.0/search",
                 timeout: int = DEFAULT_TIMEOUT) -> None:
        self.api_key = (api_key or os.environ.get("BING_API_KEY") or "").strip()
        self.endpoint = endpoint
        self.timeout = timeout

    def search(self, query: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
        if not self.api_key:
            raise SearchError(
                "blocked: no credentials. Set BING_API_KEY or pass api_key to "
                "BingBackend. No results were invented."
            )
        query = (query or "").strip()
        if not query:
            return []
        url = self.endpoint + "?" + urlencode({"q": query, "count": limit})
        req = Request(url, headers={
            "Ocp-Apim-Subscription-Key": self.api_key,
            "Accept": "application/json",
            "User-Agent": BROWSER_USER_AGENT,
        })
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                status = int(getattr(resp, "status", getattr(resp, "code", 200)) or 200)
                data = resp.read()
        except Exception as e:  # noqa: BLE001
            raise SearchError(f"bing request failed: {e}") from e
        if status != 200:
            raise SearchError(f"bing returned HTTP {status}")
        import json
        try:
            payload = json.loads(data.decode("utf-8", errors="replace"))
        except Exception as e:  # noqa: BLE001
            raise SearchError(f"bing returned invalid JSON: {e}") from e
        hits: list[dict] = []
        for item in (payload.get("webPages", {}) or {}).get("value", []) or []:
            link = item.get("url", "")
            host = domain_of(link)
            if not link or not host:
                continue
            hits.append({
                "rank": len(hits) + 1,
                "url": link,
                "domain": host,
                "title": item.get("name", ""),
            })
            if len(hits) >= limit:
                break
        return hits


class MockBackend:
    """Canned results keyed by exact query, for offline tests and demos."""

    name = "mock"

    def __init__(self, results_map: dict | None = None) -> None:
        self.results_map = dict(results_map or {})

    def search(self, query: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
        raw = (self.results_map.get(query)
               or self.results_map.get((query or "").lower())
               or [])
        hits: list[dict] = []
        for idx, item in enumerate(raw):
            if isinstance(item, str):
                item = {"url": item}
            if not isinstance(item, dict):
                continue
            url = item.get("url", "")
            host = (item.get("domain") or domain_of(url)).lower().removeprefix("www.")
            if not url or not host:
                continue
            hits.append({
                "rank": int(item.get("rank") or idx + 1),
                "url": url,
                "domain": host,
                "title": item.get("title", ""),
            })
            if len(hits) >= limit:
                break
        return hits


_BACKENDS = {
    "ddg": DuckDuckGoBackend,
    "mock": MockBackend,
    "bing": BingBackend,
}


def get_backend(name: str = "ddg", **kwargs):
    """Factory: 'ddg' (default), 'mock', 'bing'."""
    key = (name or "ddg").strip().lower()
    aliases = {"duckduckgo": "ddg", "duck": "ddg", "test": "mock"}
    key = aliases.get(key, key)
    if key not in _BACKENDS:
        raise ValueError(f"unknown search backend: {name!r} (use ddg, mock or bing)")
    cls = _BACKENDS[key]
    if cls is MockBackend:
        results_map = kwargs.pop("results_map", None)
        if results_map is None:
            results_map = kwargs.pop("results", None)
        return cls(results_map or {})
    return cls(**kwargs)
