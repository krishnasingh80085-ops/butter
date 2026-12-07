"""Semantic answer judge — shared primitive. Owner: agent B.
judge(question, answer_text, context) -> {decision, confidence, provenance}. Uses an
LLM via urllib when OPENAI_API_KEY/ANTHROPIC_API_KEY is set; otherwise returns a
deterministic heuristic with provenance='deterministic'. NEVER the sole arbiter of a
billed metric — supplements deterministic parsing. Imported by entail/gap/narrative.
CLI: butter judge --question "..." --answer "..." [--json].
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlparse

DECISIONS = ("supports", "contradicts", "neutral", "insufficient")

POSITIVE = {
    "best", "leading", "top", "excellent", "great", "recommended", "recommend",
    "strong", "reliable", "robust", "trusted", "favorite", "favourite",
    "superior", "solid", "impressive", "popular", "powerful", "worth",
    "outstanding", "win", "wins",
}
NEGATIVE = {
    "worst", "poor", "bad", "avoid", "slow", "unreliable", "weak", "limited",
    "lacking", "expensive", "overpriced", "risky", "disappointing", "worse",
    "fails", "failing", "complaints", "issues", "problematic",
}

_STOP = {
    "the", "and", "for", "are", "what", "how", "why", "does", "with", "this",
    "that", "your", "about", "which", "should", "would", "from", "have",
    "their", "when", "where", "who", "will", "can", "you", "they", "them",
    "not", "than", "then", "there", "into", "over", "under", "between",
}


def _content_terms(text: str) -> set[str]:
    words = re.findall(r"[a-z]{3,}", (text or "").lower())
    return {w for w in words if w not in _STOP}


def _sentiment(text: str) -> str:
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    pos = len(words & POSITIVE)
    neg = len(words & NEGATIVE)
    if pos > neg:
        return "positive"
    if neg > pos:
        return "negative"
    return "neutral"


def _mentions(text: str, name: str | None) -> int:
    if not name:
        return 0
    pat = re.compile(r"(?<![a-z0-9])" + re.escape(name.lower()) + r"(?![a-z0-9])")
    return len(pat.findall((text or "").lower()))


def _sentence_window(text: str, index: int) -> str:
    start = max(text.rfind(".", 0, index), text.rfind("\n", 0, index), 0)
    candidates = [i for i in (text.find(".", index), text.find("\n", index)) if i != -1]
    end = min(candidates) if candidates else len(text)
    return text[start + 1:end].strip() or text[max(0, index - 80):index + 120]


def _sentiment_around(text: str, name: str) -> str:
    idx = (text or "").lower().find(name.lower())
    if idx < 0:
        return "neutral"
    return _sentiment(_sentence_window(text, idx))


def _deterministic_judge(question: str, answer_text: str, context=None) -> dict:
    q_terms = _content_terms(question)
    text = (answer_text or "").lower()
    if not text.strip():
        return {"decision": "insufficient", "confidence": 0.0,
                "provenance": "deterministic", "reason": "empty answer"}
    a_terms = set(re.findall(r"[a-z]{3,}", text))
    if not q_terms:
        return {"decision": "neutral", "confidence": 0.5,
                "provenance": "deterministic", "reason": "no question terms"}
    overlap = q_terms & a_terms
    coverage = len(overlap) / len(q_terms)
    sent = _sentiment(text)
    if coverage == 0.0:
        return {"decision": "insufficient", "confidence": 0.1,
                "provenance": "deterministic", "reason": "no term overlap"}
    if sent == "positive":
        decision, conf = "supports", 0.5 + 0.5 * coverage
    elif sent == "negative":
        decision, conf = "contradicts", 0.5 + 0.5 * coverage
    else:
        decision, conf = "neutral", 0.5 + 0.5 * coverage
    return {"decision": decision, "confidence": round(min(1.0, conf), 4),
            "provenance": "deterministic",
            "reason": f"{coverage:.0%} term overlap, {sent} sentiment"}


def _judge_prompt(question: str, answer_text: str, context=None) -> str:
    parts = [
        "You are a semantic judge. Decide whether the answer supports, contradicts, "
        "or is neutral/insufficient relative to the question.",
        f"Question: {question}",
        f"Answer: {answer_text}",
    ]
    if context:
        parts.append(f"Context: {context}")
    parts.append('Respond with only JSON: {"decision": "supports|contradicts|neutral|insufficient", '
                 '"confidence": <0..1>}')
    return "\n".join(parts)


def _parse_decision(content: str) -> dict:
    decision, confidence = "neutral", 0.5
    try:
        data = json.loads(content)
        if isinstance(data, dict):
            decision = str(data.get("decision", decision)).strip().lower()
            try:
                confidence = float(data.get("confidence", confidence))
            except (TypeError, ValueError):
                pass
    except Exception:
        m = re.search(r'"decision"\s*:\s*"(supports|contradicts|neutral|insufficient)"',
                      content or "")
        if m:
            decision = m.group(1)
        mc = re.search(r'"confidence"\s*:\s*([0-9.]+)', content or "")
        if mc:
            try:
                confidence = float(mc.group(1))
            except ValueError:
                pass
    if decision not in DECISIONS:
        decision = "neutral"
    confidence = max(0.0, min(1.0, confidence))
    return {"decision": decision, "confidence": round(confidence, 4)}


def _openai_judge(key: str, question: str, answer_text: str, context=None) -> dict:
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": _judge_prompt(question, answer_text, context)}],
        "temperature": 0.0,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions", data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    parsed = _parse_decision(content)
    return {"decision": parsed["decision"], "confidence": parsed["confidence"],
            "provenance": "llm", "model": data.get("model", model)}


def _anthropic_judge(key: str, question: str, answer_text: str, context=None) -> dict:
    model = os.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
    payload = json.dumps({
        "model": model,
        "max_tokens": 300,
        "messages": [{"role": "user", "content": _judge_prompt(question, answer_text, context)}],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=payload,
        headers={"Content-Type": "application/json", "x-api-key": key,
                 "anthropic-version": "2023-06-01"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = "".join(b.get("text", "") for b in (data.get("content") or [])
                      if isinstance(b, dict) and b.get("type") == "text")
    parsed = _parse_decision(content)
    return {"decision": parsed["decision"], "confidence": parsed["confidence"],
            "provenance": "llm", "model": data.get("model", model)}


def judge(question: str, answer_text: str, context=None) -> dict:
    """Semantic judge: LLM when a key is present, deterministic heuristic otherwise.

    Never raises for a missing key, and never lets an LLM be the sole arbiter of a
    billed metric — network/parse failures fall back to the deterministic heuristic.
    """
    if os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"):
        try:
            key = os.environ.get("OPENAI_API_KEY")
            if key:
                return _openai_judge(key, question, answer_text, context)
            return _anthropic_judge(os.environ.get("ANTHROPIC_API_KEY"),
                                    question, answer_text, context)
        except Exception:
            pass  # fall back to deterministic on any network/parse error
    return _deterministic_judge(question, answer_text, context)


# --------------------------------------------------------------------------- #
# classify: offline brand mention / recommendation / citation detector
# --------------------------------------------------------------------------- #
#
# Deterministic by default: regex plus keyword windows, no network. Set
# BUTTER_JUDGE=ollama to let a local model refine the same four fields; on any
# error the offline result stands, so a judge run never fails for lack of a model.

RECOMMENDATION_PHRASES = (
    "best", "recommend", "recommended", "recommends", "top choice", "top pick",
    "should hire", "go with", "first choice", "great choice", "ideal choice",
)

_NEGATION_RE = re.compile(
    r"(?:^|[^a-z0-9])(?:not|never|avoid|isn't|aren't|wasn't|don't|doesn't|cannot|can't)"
    r"(?:\W|$)|n't\b",
    re.IGNORECASE,
)


def _as_names(value) -> list[str]:
    """Coerce a name argument (str, iterable, None) to a clean list of strings."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    out: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return out


def _name_pattern(name: str) -> re.Pattern:
    """Word-boundary pattern for a possibly multi-word name; spaces/hyphens loose."""
    parts = [re.escape(p) for p in re.split(r"[\s\-]+", (name or "").strip()) if p]
    return re.compile(
        r"(?<![a-z0-9])" + r"[\s\-]+".join(parts) + r"(?![a-z0-9])",
        re.IGNORECASE,
    )


def _name_hit(text: str, name: str) -> bool:
    if not text or not name or not name.strip():
        return False
    return bool(_name_pattern(name).search(text))


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]


def _recommended_for(text: str, name: str) -> bool:
    """True when a recommendation phrase shares a sentence with the brand name.

    A phrase immediately preceded by a negation ("not the best", "isn't a top
    pick") does not count.
    """
    if not text or not name or not name.strip():
        return False
    pattern = _name_pattern(name)
    for sentence in _sentences(text):
        if not pattern.search(sentence):
            continue
        low = sentence.lower()
        for phrase in RECOMMENDATION_PHRASES:
            for m in re.finditer(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", low):
                before = low[max(0, m.start() - 40):m.start()]
                if _NEGATION_RE.search(before):
                    continue
                return True
    return False


def _citation_tokens(names: list[str]) -> tuple[set[str], set[str]]:
    """Split names into explicit domains and single-token host labels."""
    domains: set[str] = set()
    labels: set[str] = set()
    for name in names:
        n = (name or "").strip().lower()
        if not n:
            continue
        if "." in n and not re.search(r"\s", n):
            domains.add(n.removeprefix("www.").rstrip("/"))
            continue
        # A multi-word name gives no reliable host, so it is not used for citation.
        if re.search(r"\s", n):
            continue
        slug = re.sub(r"[^a-z0-9]", "", n)
        if len(slug) >= 3:
            labels.add(slug)
    return domains, labels


def _host_of(source: str) -> str:
    s = (source or "").strip()
    if not s:
        return ""
    try:
        parsed = urlparse(s if "://" in s else "https://" + s)
        host = (parsed.hostname or "").lower()
    except Exception:
        host = ""
    if not host:
        host = s.lower().split("/", 1)[0]
    return host.removeprefix("www.")


def _cited(sources, names: list[str]) -> bool:
    """True when a brand domain appears in the grounding sources / urls list."""
    domains, labels = _citation_tokens(names)
    if not domains and not labels:
        return False
    for raw in _as_names(sources):
        host = _host_of(raw)
        if not host:
            continue
        if host in domains:
            return True
        if any(host.endswith("." + d) for d in domains):
            return True
        parts = host.split(".")
        if host in labels or any(part in labels for part in parts[:-1]):
            return True
    return False


def _ollama_classify(answer_text: str, brands: list[str], competitors: list[str],
                     sources, offline: dict) -> dict | None:
    """Optional local-model refinement. Returns None unless it parses cleanly."""
    base = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    model = os.environ.get("OLLAMA_MODEL", "llama3.1")
    prompt = (
        "Read the answer and the brand names. Reply with JSON only: "
        '{"mentioned": bool, "recommended": bool, "cited": bool, '
        '"competitors": [str]}. A brand is recommended only if the answer '
        "clearly advises using it.\n"
        f"Brands: {', '.join(brands) or '(none)'}\n"
        f"Competitors: {', '.join(competitors) or '(none)'}\n"
        f"Sources: {', '.join(_as_names(sources)) or '(none)'}\n"
        f"Answer: {answer_text}"
    )
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False,
                          "format": "json"}).encode("utf-8")
    req = urllib.request.Request(f"{base}/api/generate", data=payload,
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    parsed = json.loads(data.get("response") or "{}")
    if not isinstance(parsed, dict):
        return None
    found = parsed.get("competitors")
    known = {c.lower(): c for c in competitors}
    picked = [known[str(c).strip().lower()] for c in (found or [])
              if str(c).strip().lower() in known]
    return {
        "mentioned": bool(parsed.get("mentioned", offline["mentioned"])),
        "recommended": bool(parsed.get("recommended", offline["recommended"])),
        "cited": bool(parsed.get("cited", offline["cited"])),
        "competitors": picked or offline["competitors"],
    }


def classify(answer_text: str, brand_names, competitor_names=(), sources=None) -> dict:
    """Offline classification of one AI answer for a brand.

    Returns ``{"mentioned", "recommended", "cited", "competitors"}``:
      - mentioned: a brand name occurs in the answer text.
      - recommended: a brand name shares a sentence with a recommendation phrase
        ("best", "recommend", "should hire", "top choice", "go with", ...),
        unless that phrase is negated.
      - cited: a brand domain occurs in ``sources`` (a list of urls); False when no
        sources are supplied.
      - competitors: the competitor names that occur in the answer.

    Deterministic and offline unless BUTTER_JUDGE=ollama, in which case a local
    model may refine the same fields and the offline result is the fallback.
    """
    text = answer_text or ""
    brands = _as_names(brand_names)
    competitors = _as_names(competitor_names)

    verdict = {
        "mentioned": any(_name_hit(text, b) for b in brands),
        "recommended": any(_recommended_for(text, b) for b in brands),
        "cited": _cited(sources, brands),
        "competitors": [],
    }
    seen: set[str] = set()
    brand_keys = {re.sub(r"[^a-z0-9]", "", b.lower()) for b in brands}
    for name in competitors:
        key = re.sub(r"[^a-z0-9]", "", name.lower())
        if not key or key in seen or key in brand_keys:
            continue
        if _name_hit(text, name):
            seen.add(key)
            verdict["competitors"].append(name)

    if os.environ.get("BUTTER_JUDGE", "").strip().lower() == "ollama":
        try:
            refined = _ollama_classify(text, brands, competitors, sources, verdict)
            if refined:
                return refined
        except Exception:
            pass  # offline verdict stands
    return verdict


def recommend(question: str, answer: str, brand: str, competitor: str) -> bool | None:
    """True if the brand is recommended, False if the competitor is, None if unclear."""
    text = answer or ""
    b = _mentions(text, brand)
    c = _mentions(text, competitor)
    if not b and not c:
        return None
    b_pos = b > 0 and _sentiment_around(text, brand) == "positive"
    c_pos = c > 0 and _sentiment_around(text, competitor) == "positive"
    if b_pos and not c_pos:
        return True
    if c_pos and not b_pos:
        return False
    return None


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps({k: v for k, v in payload.items() if k != "_lines"}, indent=2))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_judge(args) -> int:
    result = judge(args.question, args.answer, args.context or None)
    payload = {"result": result}
    lines = [
        f"decision:     {result['decision']}",
        f"confidence:   {result['confidence']}",
        f"provenance:   {result['provenance']}"
        + (f" ({result['model']})" if result.get("model") else ""),
    ]
    if args.brand:
        rec = recommend(args.question, args.answer, args.brand, args.competitor or "")
        payload["recommendation"] = rec
        lines.append(f"recommend:    {rec} (brand={args.brand} vs competitor={args.competitor})")
    _emit({**payload, "_lines": lines}, args)
    return 0


def register(sub) -> None:
    p = sub.add_parser("judge", help="semantic answer judge")
    p.add_argument("--question", required=True)
    p.add_argument("--answer", required=True)
    p.add_argument("--context", default="")
    p.add_argument("--brand", default="")
    p.add_argument("--competitor", default="")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_judge)
