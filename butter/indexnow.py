"""IndexNow submission. Owner: agent D.

Notify participating search engines of added/updated/deleted URLs (up to 10,000 per
request) via the IndexNow API. Requires a key hosted at the domain root
(or the search engine's own key). Non-interactive; `--dry-run` is the default so no
live submission happens without an explicit `--no-dry-run`.

CLI: `butter indexnow submit --domain d --urls file.txt [--key k] [--no-dry-run] [--json]`
"""
from __future__ import annotations

import json
import os
import warnings
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

MAX_URLS = 10_000
DEFAULT_HOST = "api.indexnow.org"
TIMEOUT = 30


def _normalize_domain(domain: str) -> str:
    """Strip scheme/trailing slash so the host is a bare domain name."""
    d = (domain or "").strip()
    for prefix in ("https://", "http://"):
        if d.lower().startswith(prefix):
            d = d[len(prefix):]
    return d.rstrip("/")


def submit_indexnow(domain: str, urls, key: str, host: str = DEFAULT_HOST,
                    dry_run: bool = True) -> dict:
    """Build and (optionally) POST an IndexNow submission.

    ``dry_run=True`` (default) returns the payload + target URL WITHOUT any
    network call. Only ``dry_run=False`` performs the POST.

    Validation: ``key`` required, ``urls`` non-empty, capped at 10,000 (extra
    URLs are truncated with a warning).
    """
    if not key:
        raise ValueError("key is required")
    if isinstance(urls, str):
        urls = [urls]
    urls = [u for u in (urls or []) if u and str(u).strip()]
    if not urls:
        raise ValueError("at least one URL is required")

    truncated = False
    if len(urls) > MAX_URLS:
        warnings.warn(
            f"IndexNow caps submissions at {MAX_URLS} URLs; "
            f"{len(urls) - MAX_URLS} URL(s) were dropped.",
            stacklevel=2,
        )
        urls = urls[:MAX_URLS]
        truncated = True

    hostname = _normalize_domain(domain)
    payload = {
        "host": hostname,
        "key": key,
        "keyLocation": f"https://{hostname}/{key}.txt",
        "urlList": list(urls),
    }
    target_url = f"https://{host}/indexnow"

    result = {
        "dry_run": bool(dry_run),
        "target_url": target_url,
        "payload": payload,
        "url_count": len(urls),
        "truncated": truncated,
    }
    if dry_run:
        return result

    body = json.dumps(payload).encode("utf-8")
    req = Request(
        target_url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    raw = b""
    status = 200
    try:
        with urlopen(req, timeout=TIMEOUT) as resp:
            status = int(getattr(resp, "status", getattr(resp, "code", 200)) or 200)
            raw = resp.read()
    except HTTPError as e:
        status = int(getattr(e, "code", 0) or 0)
        raw = e.read() if hasattr(e, "read") else b""

    response = None
    if raw:
        text = raw.decode("utf-8", errors="replace").strip()
        if text:
            try:
                response = json.loads(text)
            except (ValueError, TypeError):
                response = text

    result["status"] = status
    result["ok"] = status in (200, 202)
    result["response"] = response
    return result


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _read_urls(path: str) -> list[str]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return [ln.strip() for ln in text.splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def cmd_submit(args) -> int:
    key = args.key or os.environ.get("INDEXNOW_KEY", "")
    try:
        urls = _read_urls(args.urls)
    except OSError as e:
        print(f"error: {e}")
        return 1

    try:
        result = submit_indexnow(args.domain, urls, key,
                                 dry_run=not args.no_dry_run)
    except ValueError as e:
        print(f"error: {e}")
        return 1

    p = result["payload"]
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    else:
        tag = "[dry-run]" if result["dry_run"] else "[LIVE]"
        print(f"{tag} {result['target_url']}")
        print(f"domain:      {p['host']}")
        print(f"key:         {p['key']}")
        print(f"keyLocation: {p['keyLocation']}")
        suffix = " (truncated to 10000)" if result["truncated"] else ""
        print(f"urls:        {result['url_count']}{suffix}")
        if not result["dry_run"]:
            print(f"status:      {result['status']} "
                  f"{'ok' if result['ok'] else 'FAILED'}")
            if result.get("response") is not None:
                print(f"response:    {json.dumps(result['response'])}")

    return 0 if (result["dry_run"] or result["ok"]) else 1


def register(sub) -> None:
    p = sub.add_parser("indexnow", help="IndexNow URL submission")
    isub = p.add_subparsers(dest="indexnow_cmd", metavar="COMMAND")

    s = isub.add_parser("submit", help="submit URLs to IndexNow (dry-run by default)")
    s.add_argument("--domain", required=True, help="domain, e.g. example.com")
    s.add_argument("--urls", required=True, help="file with one URL per line")
    s.add_argument("--key", help="IndexNow key (or INDEXNOW_KEY env var)")
    s.add_argument("--no-dry-run", action="store_true",
                   help="actually POST (default is a dry-run)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_submit)
