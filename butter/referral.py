"""AI referral tracking. Owner: agent D.

Classify server-log referrers and user-agents into AI referral sources (ChatGPT,
Perplexity, Copilot, Gemini, Claude, Grok, ...) with purpose, and generate a GA4
regex segment for AI traffic. Reuse `butter.data.load_crawlers()` for the source table.

CLI: `butter referral classify --log file` · `butter referral regex [--json]`
"""
from __future__ import annotations

import re

from .data import load_crawlers

# --------------------------------------------------------------------------- #
# AI referrer source table: source -> {domains, ua substrings}.
# Domains feed both referrer classification and the GA4 regex segment; ua
# substrings are a fallback when a bot token is not in the crawler table.
# --------------------------------------------------------------------------- #

AI_REFERRERS = {
    "chatgpt": {
        "domains": ["chatgpt.com", "chat.openai.com"],
        "ua": ["chatgpt-user", "oai-searchbot", "gptbot", "oai-adsbot",
               "chatgpt", "openai"],
    },
    "perplexity": {
        "domains": ["perplexity.ai", "perplexity.com"],
        "ua": ["perplexitybot", "perplexity-user", "perplexity"],
    },
    "copilot": {
        "domains": ["copilot.microsoft.com", "copilot.cloud.microsoft",
                    "bing.com/copilot", "bing.com/chat"],
        "ua": ["bingbot", "copilot"],
    },
    "google": {
        "domains": ["gemini.google.com", "google.com/gemini"],
        "ua": ["google-extended", "google-cloudvertexbot", "google-agent",
               "gemini"],
    },
    "claude": {
        "domains": ["claude.ai"],
        "ua": ["claudebot", "claude-searchbot", "claude-user", "claude"],
    },
    "grok": {
        "domains": ["grok.com", "x.com/i/grok"],
        "ua": ["grokbot", "grok"],
    },
}

# company (from the crawler table) -> referral source slug
_COMPANY_SOURCE = {
    "OpenAI": "chatgpt",
    "Perplexity": "perplexity",
    "Microsoft": "copilot",
    "Google": "google",
    "Anthropic": "claude",
    "Meta": "generic",
    "Apple": "generic",
    "Amazon": "generic",
    "Mistral": "generic",
    "DuckDuckGo": "generic",
    "Common Crawl": "generic",
    "ByteDance": "generic",
}

# crawler token -> crawler dict, longest tokens first so specific bots win.
_CRAWLERS = load_crawlers()
_CRAWLER_BY_TOKEN = sorted(
    ((c.get("ua") or "").lower(), c) for c in _CRAWLERS if c.get("ua")
)
_CRAWLER_BY_TOKEN.sort(key=lambda kv: len(kv[0]), reverse=True)

_QUOTED = re.compile(r'"([^"]*)"')
_REQUEST_LINE = re.compile(r"^\S+\s+\S+\s+HTTP/\d")


def _parse_line(line: str) -> tuple[str, str]:
    """Extract (referrer, user_agent) from a combined/nginx-style log line.

    Tolerant: takes the last two double-quoted fields (referrer, then UA) and
    drops a trailing quoted request line if it is the last quoted field.
    """
    groups = _QUOTED.findall(line or "")
    if groups and _REQUEST_LINE.match(groups[-1]):
        groups = groups[:-1]
    ua = groups[-1] if groups else ""
    referrer = groups[-2] if len(groups) >= 2 else ""
    if referrer == "-":
        referrer = ""
    return referrer, ua


def _match_crawler(ua: str):
    u = (ua or "").lower()
    for token, crawler in _CRAWLER_BY_TOKEN:
        if token and token in u:
            return crawler
    return None


def _source_for_company(company: str) -> str:
    return _COMPANY_SOURCE.get(company, "generic")


def _match_ua_substring(ua: str) -> str | None:
    u = (ua or "").lower()
    for source, cfg in AI_REFERRERS.items():
        for sub in cfg["ua"]:
            if sub and sub.lower() in u:
                return source
    return None


def _match_referrer(referrer: str) -> str | None:
    r = (referrer or "").lower()
    for source, cfg in AI_REFERRERS.items():
        for dom in cfg["domains"]:
            if dom.lower() in r:
                return source
    return None


def classify_log(lines) -> list[dict]:
    """Classify log lines into AI referral sources.

    Accepts a single string or an iterable of strings. Each result is
    ``{source, url, ua, purpose}`` where ``url`` is the referrer URL and
    ``purpose`` is the crawler ``group`` (search/training/user/other) when it
    can be derived from the crawler table, otherwise "referral" (matched by
    referrer domain), "unknown" (matched by UA substring), or "unknown" for
    non-AI traffic.
    """
    if isinstance(lines, str):
        lines = [lines]
    out: list[dict] = []
    for line in lines:
        referrer, ua = _parse_line(line)
        crawler = _match_crawler(ua)
        if crawler is not None:
            out.append({
                "source": _source_for_company(crawler.get("company")),
                "url": referrer,
                "ua": ua,
                "purpose": crawler.get("group") or "unknown",
            })
            continue
        source = _match_ua_substring(ua)
        if source:
            out.append({"source": source, "url": referrer, "ua": ua,
                        "purpose": "unknown"})
            continue
        source = _match_referrer(referrer)
        if source:
            out.append({"source": source, "url": referrer, "ua": ua,
                        "purpose": "referral"})
            continue
        out.append({"source": "unknown", "url": referrer, "ua": ua,
                    "purpose": "unknown"})
    return out


def ga4_regex() -> str:
    """Return a single regex alternation matching the AI referrer domains.

    Intended for a GA4 audience segment on the page referrer dimension, e.g.
    ``(chatgpt\\.com|perplexity\\.ai|bing\\.com/copilot|gemini\\.google\\.com|claude\\.ai)``.
    """
    domains: list[str] = []
    seen: set[str] = set()
    for cfg in AI_REFERRERS.values():
        for d in cfg["domains"]:
            e = re.escape(d)
            if e not in seen:
                seen.add(e)
                domains.append(e)
    return "(" + "|".join(domains) + ")"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_classify(args) -> int:
    from pathlib import Path
    try:
        lines = Path(args.log).read_text(
            encoding="utf-8", errors="replace").splitlines()
    except OSError as e:
        print(f"error: {e}")
        return 1
    records = classify_log(lines)
    if getattr(args, "json", False):
        import json
        print(json.dumps(records, indent=2, ensure_ascii=False))
    else:
        for r in records:
            url = r["url"] or "-"
            print(f"{r['source']:<11} {r['purpose']:<10} {url}  "
                  f"[{r['ua'][:60]}]")
    return 0


def cmd_regex(args) -> int:
    rx = ga4_regex()
    if getattr(args, "json", False):
        import json
        print(json.dumps({"regex": rx}, indent=2))
    else:
        print(rx)
    return 0


def register(sub) -> None:
    p = sub.add_parser("referral", help="AI referral tracking from server logs")
    rsub = p.add_subparsers(dest="referral_cmd", metavar="COMMAND")

    c = rsub.add_parser("classify", help="classify log lines into AI referral sources")
    c.add_argument("--log", required=True, help="server log file (combined/nginx)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_classify)

    r = rsub.add_parser("regex", help="print a GA4 regex segment for AI referrer domains")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_regex)
