"""Prompt mutation + robustness. Owner: agent A.
mutate(prompt) -> controlled semantic variants (best X / X for beginners / X vs Y /
cheapest X / X worth it). robustness(variants_results) -> {mentioned, recommended,
cited} survival fractions + robustness score. CLI: butter mutate <prompt> · butter robustness.
"""
from __future__ import annotations
import json
import os
import re
from pathlib import Path

from .config import load_project
from .db import Store

_LEAD_QUALIFIERS = [
    "best", "top", "cheapest", "cheap", "most", "leading", "good", "great",
    "what is", "what's", "what are", "whats", "how to", "how do i", "how can i",
    "how do", "which", "why", "the", "a", "an", "is", "are", "should i",
    "can you", "can i", "recommend", "recommended", "suggest",
]
_LEAD_VERBS = [
    "choose", "select", "find", "buy", "get", "use", "grow", "manage",
    "implement", "automate", "scale", "optimize", "adopt",
]


def _subject(prompt: str) -> str:
    """Extract the core subject of a prompt (drops qualifiers/audience/compare)."""
    t = (prompt or "").strip().rstrip("?!.").strip()
    changed = True
    while changed:
        changed = False
        low = t.lower()
        for lead in _LEAD_QUALIFIERS + _LEAD_VERBS:
            if low.startswith(lead + " "):
                t = t[len(lead):].strip()
                changed = True
                break
        if not changed:
            for art in ("a ", "an ", "the "):
                if t.lower().startswith(art):
                    t = t[len(art):].strip()
                    changed = True
                    break
    t = re.sub(r"\bworth\s+it\b$", "", t, flags=re.IGNORECASE).strip().rstrip("?!.").strip()
    for sep in (" vs ", " versus "):
        if sep in t:
            t = t.split(sep)[0].strip()
    if " for " in t:
        t = t.split(" for ")[0].strip()
    return t or (prompt or "").strip()


def mutate(prompt: str, competitors: list[str] | None = None) -> list[str]:
    """Generate ~6 controlled semantic variants of a prompt."""
    x = _subject(prompt).strip()
    if not x:
        return []
    y = (list(competitors)[0] if competitors else "alternatives")
    variants = [
        f"best {x}",
        f"top {x}",
        f"{x} for beginners",
        f"{x} for a 10-person company",
        f"{x} vs {y}",
        f"cheapest {x}",
        f"is {x} worth it",
    ]
    out: list[str] = []
    seen: set[str] = set()
    for v in variants:
        k = v.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(v)
    return out


def _truthy(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return bool(v)


def robustness(results: list[dict]) -> dict:
    """Survival fractions across mutated variants + a 0-1 robustness score."""
    results = list(results or [])
    n = len(results)

    def frac(key: str) -> float:
        return (sum(1 for r in results if _truthy(r.get(key))) / n) if n else 0.0

    mention_rate = frac("mentioned")
    recommendation_rate = frac("recommended")
    citation_rate = frac("cited")
    score = (mention_rate + recommendation_rate + citation_rate) / 3.0
    return {
        "mention_rate": round(mention_rate, 4),
        "recommendation_rate": round(recommendation_rate, 4),
        "citation_rate": round(citation_rate, 4),
        "robustness": round(score, 4),
        "n": n,
    }


def cmd_mutate(args) -> int:
    competitors = list(getattr(args, "competitor", None) or [])
    variants = mutate(args.prompt, competitors=competitors)
    if getattr(args, "json", False):
        print(json.dumps(variants, indent=2, ensure_ascii=False))
        return 0
    for i, v in enumerate(variants, 1):
        print(f"{i}. {v}")
    return 0


def _config_path() -> Path:
    return Path(os.environ.get("BUTTER_CONFIG", "butter.json"))


def _db_path() -> Path:
    return Path(os.environ.get("BUTTER_DB", "butter.db"))


def _latest_batch_results(project) -> list[dict]:
    """Per-answer {variant, mentioned, recommended, cited} from the latest batch.

    ``recommended`` is approximated by a positive-sentiment brand mention (the
    answers table has no explicit recommendation flag); ``cited`` is a brand
    citation. Both are labelled approximations, not ground truth.
    """
    with Store(_db_path()) as store:
        batch = store.latest_batch(project.id)
        if not batch:
            return []
        bid = batch["id"]
        mrows = store.query(
            "SELECT a.id AS answer_id, a.prompt_text, m.is_brand, m.sentiment "
            "FROM answers a LEFT JOIN mentions m ON m.answer_id = a.id "
            "WHERE a.batch_id = ? AND a.error IS NULL", (bid,))
        crows = store.query(
            "SELECT a.id AS answer_id FROM answers a "
            "JOIN citations c ON c.answer_id = a.id "
            "WHERE a.batch_id = ? AND a.error IS NULL AND c.is_brand = 1", (bid,))
    by_answer: dict[int, dict] = {}
    for r in mrows:
        rec = by_answer.setdefault(r["answer_id"], {
            "variant": r["prompt_text"], "mentioned": False,
            "recommended": False, "cited": False,
        })
        if r["is_brand"]:
            rec["mentioned"] = True
            if (r["sentiment"] or "") == "positive":
                rec["recommended"] = True
    for r in crows:
        rec = by_answer.setdefault(r["answer_id"], {
            "variant": "", "mentioned": False, "recommended": False, "cited": False,
        })
        rec["cited"] = True
    return list(by_answer.values())


def cmd_robustness(args) -> int:
    try:
        project = load_project(_config_path())
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    results = _latest_batch_results(project)
    r = robustness(results)
    if getattr(args, "json", False):
        print(json.dumps({"results": results, **r}, indent=2, ensure_ascii=False))
        return 0
    print(f"robustness — {r['n']} answer(s)")
    print(f"  mention rate:        {r['mention_rate'] * 100:.1f}%")
    print(f"  recommendation rate: {r['recommendation_rate'] * 100:.1f}%")
    print(f"  citation rate:       {r['citation_rate'] * 100:.1f}%")
    print(f"  robustness:          {r['robustness']:.3f}")
    return 0


def register(sub) -> None:
    m = sub.add_parser("mutate", help="generate semantic variants of a prompt")
    m.add_argument("prompt", help="the prompt text to mutate")
    m.add_argument("--competitor", action="append", default=[],
                   help="competitor for the 'vs' variant (repeatable)")
    m.add_argument("--json", action="store_true", help="emit JSON")
    m.set_defaults(func=cmd_mutate)

    r = sub.add_parser("robustness", help="brand robustness across the latest batch")
    r.add_argument("--json", action="store_true", help="emit JSON")
    r.set_defaults(func=cmd_robustness)
