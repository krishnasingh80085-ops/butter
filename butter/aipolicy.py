"""AI access-policy generator. Owner: agent B.

Generate, for a brand's chosen AI stance, the correct robots.txt rules (per-crawler
disallow/allow, the `__usage_ai-training` group), a Content-Signal line, and RSL 1.0
headers. Stances: search-only, no-training, all, none. Reuse `butter.data.load_crawlers()`
for the full token list.

CLI: `butter aipolicy generate --stance <search-only|no-training|all|none> [--json]`
"""
from __future__ import annotations

import json

from .data import load_crawlers

STANCES = ("search-only", "no-training", "all", "none")

# search-only also lets through Mistral's user-triggered fetcher (no auto crawl/training).
_EXTRA_SEARCH_ALLOW = ("MistralAI-User",)

_AI_TRAINING_GROUP = "__usage_ai-training"


def _check_stance(stance: str) -> str:
    s = (stance or "").strip().lower()
    if s not in STANCES:
        raise ValueError(f"unknown stance {stance!r} — expected one of {list(STANCES)}")
    return s


def _ua_tokens(crawlers: list[dict], group: str) -> list[str]:
    return [c["ua"] for c in crawlers if c["group"] == group]


def _ua_blocks(tokens: list[str], directive: str) -> list[str]:
    """One User-agent + directive block per token (unambiguous for parsers)."""
    lines: list[str] = []
    for i, token in enumerate(tokens):
        if i:
            lines.append("")
        lines.append(f"User-agent: {token}")
        lines.append(directive)
    return lines


def generate_robots(stance: str) -> str:
    """Robots.txt body for a stance. 'all' returns '' (empty => allow everything)."""
    s = _check_stance(stance)
    crawlers = load_crawlers()
    if s == "all":
        return ""

    search = _ua_tokens(crawlers, "search")
    training = _ua_tokens(crawlers, "training")
    all_tokens = [c["ua"] for c in crawlers]

    lines = [f"# butter aipolicy — stance: {s}"]
    if s == "search-only":
        lines.append("# allow AI search crawlers; block AI training crawlers")
        lines.append("")
        lines += _ua_blocks(search + list(_EXTRA_SEARCH_ALLOW), "Allow: /")
        lines.append("")
        lines += _ua_blocks(training, "Disallow: /")
    elif s == "no-training":
        lines.append("# allow all crawlers; opt out of AI training")
        lines.append("")
        lines += ["User-agent: *", "Allow: /", ""]
        lines += _ua_blocks([_AI_TRAINING_GROUP], "Disallow: /")
    elif s == "none":
        lines.append("# disallow all AI crawlers")
        lines.append("")
        lines += _ua_blocks(all_tokens, "Disallow: /")
    return "\n".join(lines) + "\n"


def content_signal(stance: str) -> str:
    """A single Content-Signal header line for a stance."""
    s = _check_stance(stance)
    value = {
        "search-only": "crawlable=search",
        "no-training": "no-training",
        "all": "crawlable=*",
        "none": "disallow",
    }[s]
    return f"Content-Signal: {value}"


def rsl_headers(stance: str) -> dict[str, str]:
    """RSL 1.0 HTTP headers for a stance (Content-Usage-Policy + X-Robots-Tag)."""
    s = _check_stance(stance)
    return {
        "search-only": {"Content-Usage-Policy": "search-only",
                        "X-Robots-Tag": "ai-search"},
        "no-training": {"Content-Usage-Policy": "no-training",
                        "X-Robots-Tag": "noai-training"},
        "all": {"Content-Usage-Policy": "allow-all"},
        "none": {"Content-Usage-Policy": "disallow-all",
                 "X-Robots-Tag": "noai, noimageai"},
    }[s]


def cmd_generate(args) -> int:
    stance = args.stance
    try:
        robots = generate_robots(stance)
        signal = content_signal(stance)
        headers = rsl_headers(stance)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps({
            "stance": stance,
            "robots": robots,
            "content_signal": signal,
            "rsl_headers": headers,
        }, indent=2, ensure_ascii=False))
        return 0

    print(f"# stance: {stance}")
    print()
    print("robots.txt:")
    print(robots if robots else "# (empty — everything is allowed)")
    print()
    print("content-signal:")
    print(signal)
    print()
    print("RSL headers:")
    for k, v in headers.items():
        print(f"  {k}: {v}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("aipolicy", help="generate AI access policy (robots.txt + signals)")
    g = p.add_subparsers(dest="sub", metavar="SUB")
    gen = g.add_parser("generate", help="generate robots.txt for a stance")
    gen.add_argument("--stance", required=True, choices=list(STANCES),
                     help="one of: " + ", ".join(STANCES))
    gen.add_argument("--json", action="store_true")
    gen.set_defaults(func=cmd_generate)
