"""Citation entailment checker. Owner: agent C (Entity/Citation).

Does the cited page actually support the claim?

    entail(claim, cited_url) -> {"verdict", "provenance", "confidence", "reason"}

verdict is one of strong | weak | unknown. Deterministic heuristic (URL path /
keyword overlap with claim tokens) is used unless OPENAI_API_KEY or
ANTHROPIC_API_KEY is set, in which case a best-effort LLM judgement is POSTed via
urllib and provenance is "llm". Any LLM failure falls back to the deterministic
heuristic rather than raising.

CLI: butter entail --claim "..." --url "..." [--json].
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Generic verbs and stopwords that carry no topical signal.
STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "of", "for", "with", "without",
    "is", "are", "was", "were", "be", "been", "to", "in", "on", "at", "by",
    "as", "it", "its", "this", "that", "you", "your", "our", "we", "they",
    "not", "no", "yes", "has", "have", "had", "do", "does", "did", "can",
    "will", "would", "should", "could", "supports", "support", "supported",
    "offers", "offer", "provides", "provide", "includes", "include",
    "features", "feature", "allows", "allow", "enables", "enable", "let",
}


def _claim_keywords(claim: str) -> set[str]:
    words = _TOKEN_RE.findall((claim or "").lower())
    return {w for w in words if len(w) >= 3 and w not in STOPWORDS}


def _url_tokens(url: str) -> set[str]:
    try:
        parts = urlparse(url or "")
    except Exception:
        return set()
    text = f"{parts.netloc} {parts.path}"
    return set(_TOKEN_RE.findall(text.lower()))


def _llm_available() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"))


def _llm_entail(claim: str, url: str) -> dict:
    """Best-effort LLM verdict. Raises on any error so the caller can fall back."""
    system = (
        "You decide whether a cited URL supports a factual claim. "
        "Reply with exactly one word: strong, weak, or unknown."
    )
    user = f"Claim: {claim}\nCited URL: {url}"

    openai_key = os.environ.get("OPENAI_API_KEY")
    if openai_key:
        payload = {
            "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": 5,
            "temperature": 0,
        }
        req = Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {openai_key}",
                     "Content-Type": "application/json"},
        )
        reply = json.loads(urlopen(req, timeout=30).read().decode("utf-8"))
        verdict = reply["choices"][0]["message"]["content"].strip().lower()
    else:
        anthropic_key = os.environ["ANTHROPIC_API_KEY"]
        payload = {
            "model": os.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
            "max_tokens": 5,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        req = Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={"x-api-key": anthropic_key,
                     "anthropic-version": "2023-06-01",
                     "Content-Type": "application/json"},
        )
        reply = json.loads(urlopen(req, timeout=30).read().decode("utf-8"))
        verdict = reply["content"][0]["text"].strip().lower()

    for v in ("strong", "weak", "unknown"):
        if v in verdict:
            return {"verdict": v, "provenance": "llm", "confidence": 0.9,
                    "reason": "llm judgement"}
    return {"verdict": "unknown", "provenance": "llm", "confidence": 0.5,
            "reason": "unparseable llm verdict"}


def entail(claim: str, cited_url: str) -> dict:
    """Return {verdict: strong|weak|unknown, provenance: llm|deterministic, ...}."""
    if _llm_available():
        try:
            return _llm_entail(claim, cited_url)
        except Exception:
            pass  # network/auth/model failure -> deterministic heuristic

    keywords = _claim_keywords(claim or "")
    url_tokens = _url_tokens(cited_url or "")

    if not keywords:
        return {"verdict": "unknown", "provenance": "deterministic",
                "confidence": 0.0, "reason": "no claim keywords"}
    if not url_tokens:
        return {"verdict": "unknown", "provenance": "deterministic",
                "confidence": 0.0, "reason": "no url tokens"}

    matched = {k for k in keywords if any(k in t or t in k for t in url_tokens)}
    if matched:
        return {"verdict": "strong", "provenance": "deterministic",
                "confidence": 0.7, "reason": f"matched {sorted(matched)}"}
    return {"verdict": "weak", "provenance": "deterministic", "confidence": 0.4,
            "reason": "no keyword overlap between claim and url"}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_entail(args) -> int:
    result = entail(args.claim, args.url)
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{result['verdict']:<8} ({result['provenance']})  {args.url}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("entail", help="does a cited URL support a claim? (Engine 04)")
    p.add_argument("--claim", required=True, help="the factual claim")
    p.add_argument("--url", required=True, help="the cited URL")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_entail)
