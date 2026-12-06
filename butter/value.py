"""Commercial prompt value model. Owner: agent A.
Score prompt value from commercial intent, product relevance, audience value,
conversion likelihood, market size, customer value. Report weighted visibility.
CLI: butter value [--json].
"""
from __future__ import annotations
import json
import os
from pathlib import Path

from .config import load_project
from .db import Store
from .research import _significant_terms, classify_intent

_INTENT_VALUE = {
    "commercial": 0.9, "comparative": 1.0, "navigational": 0.7, "informational": 0.3,
}

_BUY_SIGNALS = [
    "buy", "purchase", "price", "pricing", "cheap", "cheapest", "affordable",
    "discount", "deal", "trial", "demo", "features", "best", "top",
    "recommend", "worth it", "reviews", "review",
]

_AUDIENCE_VALUE = {
    "startup": 0.8, "startups": 0.8, "small business": 0.7, "enterprise": 1.0,
    "teams": 0.8, "team": 0.8, "agency": 0.9, "agencies": 0.9,
    "freelancer": 0.5, "freelancers": 0.5, "b2b": 0.9, "developers": 0.7,
}

_MARKET_SIZE = {
    "enterprise": 1.0, "small business": 0.6, "startup": 0.7, "startups": 0.7,
    "team": 0.5, "teams": 0.5, "freelancer": 0.3, "freelancers": 0.3,
    "students": 0.2, "individual": 0.2, "personal": 0.2,
}

_CUSTOMER_VALUE = {
    "enterprise": 1.0, "agency": 0.9, "agencies": 0.9, "b2b": 0.9,
    "real estate": 0.9, "legal": 0.9, "finance": 0.8, "healthcare": 0.8,
    "saas": 0.7, "freelancer": 0.4, "freelancers": 0.4, "student": 0.2,
    "students": 0.2, "personal": 0.2, "free": 0.1, "cheap": 0.2, "cheapest": 0.1,
}

_WEIGHTS = {
    "intent": 0.25, "relevance": 0.25, "audience": 0.15,
    "conversion": 0.15, "market": 0.10, "customer": 0.10,
}


def _max_term(term_map: dict[str, float], text: str) -> float:
    t = " " + (text or "").lower() + " "
    best = 0.5
    for k, v in term_map.items():
        if k in t:
            best = max(best, v)
    return best


def _relevance(text: str, project) -> float:
    if project is None:
        return 0.5
    brand_terms: set[str] = set()
    for name in project.all_brand_names():
        brand_terms |= _significant_terms(name)
    for term in _significant_terms(project.industry):
        brand_terms.add(term)
    for term in _significant_terms(project.description):
        brand_terms.add(term)
    for c in project.competitors:
        for n in c.all_names():
            brand_terms |= _significant_terms(n)
    if not brand_terms:
        return 0.5
    prompt_terms = _significant_terms(text)
    if not prompt_terms:
        return 0.5
    return round(min(1.0, len(prompt_terms & brand_terms) / len(prompt_terms)), 4)


def _components(prompt: str, project=None) -> dict:
    text = (prompt or "").strip()
    intent = classify_intent(text)
    c_intent = _INTENT_VALUE.get(intent, 0.3)
    c_relevance = _relevance(text, project)
    c_audience = _max_term(_AUDIENCE_VALUE, text)
    c_conversion = 0.6 if any(s in (" " + text.lower() + " ") for s in _BUY_SIGNALS) else 0.3
    c_market = _max_term(_MARKET_SIZE, text)
    c_customer = _max_term(_CUSTOMER_VALUE, text)
    score = (c_intent * _WEIGHTS["intent"] + c_relevance * _WEIGHTS["relevance"]
             + c_audience * _WEIGHTS["audience"] + c_conversion * _WEIGHTS["conversion"]
             + c_market * _WEIGHTS["market"] + c_customer * _WEIGHTS["customer"])
    return {
        "intent": round(c_intent, 3),
        "relevance": c_relevance,
        "audience": round(c_audience, 3),
        "conversion": round(c_conversion, 3),
        "market": round(c_market, 3),
        "customer": round(c_customer, 3),
        "score": round(min(1.0, max(0.0, score)), 4),
    }


def prompt_value(prompt: str, project=None) -> float:
    """Score a prompt's commercial value in [0, 1] (heuristic components)."""
    return _components(prompt, project)["score"]


def weighted_visibility(metrics, value_scores) -> dict:
    """Value-weighted visibility: sum(v*w) / sum(w). Accepts dicts or lists."""
    if isinstance(metrics, dict) and isinstance(value_scores, dict):
        keys = sorted(set(metrics) & set(value_scores))
        items = [(float(metrics[k]), float(value_scores[k])) for k in keys]
    else:
        m = list(metrics.values()) if isinstance(metrics, dict) else list(metrics)
        v = list(value_scores.values()) if isinstance(value_scores, dict) else list(value_scores)
        n = min(len(m), len(v))
        items = [(float(m[i]), float(v[i])) for i in range(n)]
    if not items:
        return {"weighted_visibility": 0.0, "unweighted_visibility": 0.0,
                "n": 0, "total_value": 0.0}
    total_value = sum(w for _, w in items)
    weighted = (sum(vis * w for vis, w in items) / total_value) if total_value else 0.0
    unweighted = sum(vis for vis, _ in items) / len(items)
    return {
        "weighted_visibility": round(weighted, 4),
        "unweighted_visibility": round(unweighted, 4),
        "n": len(items),
        "total_value": round(total_value, 4),
    }


def _config_path() -> Path:
    return Path(os.environ.get("BUTTER_CONFIG", "butter.json"))


def _db_path() -> Path:
    return Path(os.environ.get("BUTTER_DB", "butter.db"))


def _per_prompt_visibility(store, batch_id: str) -> dict[str, float]:
    rows = store.query(
        "SELECT a.id AS answer_id, a.prompt_text, m.is_brand "
        "FROM answers a LEFT JOIN mentions m ON m.answer_id = a.id "
        "WHERE a.batch_id = ? AND a.error IS NULL", (batch_id,))
    by_answer: dict[int, dict] = {}
    for r in rows:
        rec = by_answer.setdefault(r["answer_id"],
                                   {"prompt_text": r["prompt_text"], "mentioned": False})
        if r["is_brand"]:
            rec["mentioned"] = True
    agg: dict[str, dict] = {}
    for rec in by_answer.values():
        d = agg.setdefault(rec["prompt_text"], {"n": 0, "hits": 0})
        d["n"] += 1
        if rec["mentioned"]:
            d["hits"] += 1
    return {k: (v["hits"] / v["n"]) for k, v in agg.items() if v["n"]}


def cmd_value(args) -> int:
    try:
        project = load_project(_config_path())
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    scores = {p.text: prompt_value(p.text, project) for p in project.prompts}
    metrics: dict[str, float] = {}
    with Store(_db_path()) as store:
        batch = store.latest_batch(project.id)
        if batch:
            metrics = _per_prompt_visibility(store, batch["id"])
    wv = weighted_visibility(metrics, scores)
    payload = {"prompt_values": scores, "weighted": wv}
    if getattr(args, "json", False):
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    if not scores:
        print("no prompts — add one first: butter prompt add \"...\"")
        return 0
    for text, score in scores.items():
        print(f"  {score:.2f}  {text}")
    print(f"weighted visibility: {wv['weighted_visibility'] * 100:.1f}%  "
          f"(unweighted {wv['unweighted_visibility'] * 100:.1f}%, n={wv['n']})")
    return 0


def register(sub) -> None:
    p = sub.add_parser("value", help="score commercial value of prompts")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(func=cmd_value)
