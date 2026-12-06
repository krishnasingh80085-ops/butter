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
