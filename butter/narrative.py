"""AI + competitive narrative monitor. Owner: agent D.

Track how models describe the brand over time as association share shifts
(e.g. 'affordable' 31% -> 17%), and a comparative narrative across the brand and
its competitors with a strategic note. Association extraction is deterministic
(descriptor lexicon); a judge/LLM pass can replace it behind the same interface.

CLI: butter narrative [--json].
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from .config import load_project, project_from_dict
from .db import Store

# fixed narrative association labels tracked over time
NARRATIVE_ASSOCIATIONS = ["affordable", "enterprise", "easy", "expensive"]

NARRATIVE_LEXICON: dict[str, list[str]] = {
    "affordable": ["affordable", "cheap", "budget", "low-cost", "cost-effective",
                   "free", "freemium", "value", "pricing"],
    "enterprise": ["enterprise", "enterprise-grade", "sso", "soc2", "compliance",
                   "secure", "security", "large teams", "scalable", "scale"],
    "easy": ["easy", "simple", "intuitive", "user-friendly", "quick setup",
             "onboarding"],
    "expensive": ["expensive", "costly", "overpriced", "premium", "pricey"],
}


def _narrative_associations(text: str) -> set[str]:
    lower = (text or "").lower()
    out: set[str] = set()
    for label, kws in NARRATIVE_LEXICON.items():
        if any(re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", lower)
               for k in kws):
            out.add(label)
    return out


def _brand_answers(store: Store, brand) -> list[dict]:
    rows = store.query(
        "SELECT a.text, a.prompt_text, a.created_at, MAX(a.id) AS id FROM answers a "
        "JOIN batches b ON b.id = a.batch_id "
        "JOIN mentions m ON m.answer_id = a.id AND m.is_brand = 1 "
        "WHERE b.project_id = ? GROUP BY a.id", (brand.id,))
    return [dict(r) for r in rows]


def _entity_answers(store: Store, project_id: str, name: str) -> list[dict]:
    rows = store.query(
        "SELECT a.text, a.prompt_text, a.created_at FROM answers a "
        "JOIN batches b ON b.id = a.batch_id "
        "WHERE b.project_id = ? ORDER BY a.created_at", (project_id,))
    n = (name or "").lower()
    return [dict(r) for r in rows if n and n in (r["text"] or "").lower()]


def _shares(answers_subset: list[dict]) -> dict[str, float]:
    n = len(answers_subset)
    shares: dict[str, float] = {}
    for label in NARRATIVE_ASSOCIATIONS:
        cnt = sum(1 for a in answers_subset
                  if label in _narrative_associations(a.get("text") or ""))
        shares[label] = round(cnt / n, 4) if n else 0.0
    return shares


def _normalize_window(window) -> list[tuple[str, str, str]]:
    if not window:
        return [("all", "", "")]
    out: list[tuple[str, str, str]] = []
    for w in window:
        if isinstance(w, dict):
            out.append((w.get("label", ""), w.get("start", ""), w.get("end", "")))
        else:
            label, start, end = (list(w) + ["", "", ""])[:3]
            out.append((label, start, end))
    return out


def _in_window(created_at: str, start: str, end: str) -> bool:
    if not start and not end:
        return True
    if start and created_at < start:
        return False
    if end and created_at > end:
        return False
    return True


def narrative(store: Store, brand, window=None) -> dict:
    """Association share over time.

    ``window`` is an optional list of (label, start_iso, end_iso) tuples (or
    dicts with those keys); None yields a single 'all' bucket.
    """
    answers = _brand_answers(store, brand)
    series: list[dict] = []
    for label, start, end in _normalize_window(window):
        subset = [a for a in answers
                  if _in_window(a.get("created_at") or "", start, end)]
        series.append({"label": label, "shares": _shares(subset), "n": len(subset)})
    return {"brand": brand.name, "associations": list(NARRATIVE_ASSOCIATIONS),
            "series": series, "provenance": "deterministic"}


def _strategic_note(name: str, is_brand: bool, early: dict, late: dict,
                    dominant: str) -> str:
    if not dominant:
        return f"{name}: no clear association yet."
    d_early, d_late = early.get(dominant, 0.0), late.get(dominant, 0.0)
    trend = "rising" if d_late > d_early else ("falling" if d_late < d_early else "steady")
    who = "You are" if is_brand else f"{name} is"
    return (f"{who} becoming 'best for {dominant}' "
            f"(share {d_early:.0%} -> {d_late:.0%}, {trend}).")


def competitive_narrative(store: Store) -> list[dict]:
    """Per-brand (brand + competitors) associations + shift + strategic note."""
    out: list[dict] = []
    for r in store.query("SELECT id FROM projects"):
        data = store.get_project(r["id"])
        if not data:
            continue
        project = project_from_dict(data)
        entities = [(project.name, True)] + [(c.name, False) for c in project.competitors]
        for name, is_brand in entities:
            answers = _entity_answers(store, project.id, name)
            if not answers:
                continue
            half = len(answers) // 2 or 1
            early = _shares(answers[:half])
            late = _shares(answers[half:])
            shift = {k: round(late[k] - early[k], 4) for k in NARRATIVE_ASSOCIATIONS}
            dominant = max(early, key=early.get) if early else ""
            out.append({
                "brand": name, "is_brand": is_brand,
                "associations": [k for k, v in late.items() if v > 0],
                "early": early, "late": late, "shift": shift,
                "note": _strategic_note(name, is_brand, early, late, dominant),
            })
    return out


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _paths() -> tuple[Path, Path]:
    return (Path(os.environ.get("BUTTER_CONFIG", "butter.json")),
            Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_narrative(args) -> int:
    cfg, db = _paths()
    try:
        project = load_project(cfg)
        with Store(db) as store:
            result = narrative(store, project)
            comp = competitive_narrative(store)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps({"narrative": result, "competitive": comp},
                         indent=2, ensure_ascii=False))
        return 0
    print(f"narrative for {result['brand']}:")
    for s in result["series"]:
        shares = ", ".join(f"{k}={v * 100:.0f}%" for k, v in s["shares"].items())
        print(f"  {s['label'] or 'all'}: {shares}  (n={s['n']})")
    for c in comp:
        print(f"  {c['brand']}: {c['note']}")
    return 0


def register(sub) -> None:
    n = sub.add_parser("narrative", help="association-share narrative over time")
    n.add_argument("--json", action="store_true")
    n.set_defaults(func=cmd_narrative)
