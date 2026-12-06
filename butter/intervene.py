"""Intervention experiment planner. Owner: agent D.

problem -> candidate interventions ranked by evidence/effort/reversibility/
testability -> pre-register an experiment (butter.experiments) -> execute ->
remeasure.

CLI: butter intervene plan [--json].
"""
from __future__ import annotations

import argparse
import json
import os
import uuid
from pathlib import Path

from .config import load_project
from .db import Store, now_iso
from .experiments import create_experiment
from .models import Experiment

_EFFORT_WEIGHT = {"low": 1.0, "medium": 2.0, "high": 3.0}


def _norm(v, default: float) -> float:
    return float(default) if v is None else float(v)


def _clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def _score(evidence: float, effort: str, reversibility: float, testability: float) -> float:
    return (evidence * reversibility * testability) / _EFFORT_WEIGHT.get(effort, 2.0)


def intervention_plan(problem: str, candidates) -> list[dict]:
    """Rank candidate interventions by evidence * reversibility * testability /
    effort. Accepts dicts (title/evidence/effort/reversibility/testability) or
    plain strings."""
    ranked: list[dict] = []
    for i, c in enumerate(candidates):
        if isinstance(c, str):
            src = {"title": c, "evidence": 0.5, "effort": "medium",
                   "reversibility": 1.0, "testability": 0.5}
        else:
            src = dict(c)
        title = src.get("title") or src.get("id") or f"intervention {i}"
        effort = src.get("effort") if src.get("effort") in _EFFORT_WEIGHT else "medium"
        item = {
            "title": title,
            "evidence": _clamp(_norm(src.get("evidence"), 0.5)),
            "effort": effort,
            "reversibility": _clamp(_norm(src.get("reversibility", src.get("reversible")), 1.0)),
            "testability": _clamp(_norm(src.get("testability"), 0.5)),
        }
        item["hypothesis"] = (src.get("hypothesis") or
                              f"{title} improves the outcome for '{problem}'")
        item["score"] = round(_score(item["evidence"], item["effort"],
                                     item["reversibility"], item["testability"]), 4)
        ranked.append(item)
    ranked.sort(key=lambda x: -x["score"])
    for i, item in enumerate(ranked, start=1):
        item["rank"] = i
    return ranked


def preregister_interventions(store: Store, project, problem: str, candidates,
                              top: int = 3) -> dict:
    """Rank candidates and pre-register the top ``top`` as experiments."""
    plan = intervention_plan(problem, candidates)
    created: list[str] = []
    for item in plan[:top]:
        exp = Experiment(
            id="exp_int_" + uuid.uuid4().hex[:8],
            title=item["title"],
            hypothesis=item["hypothesis"],
            metric="visibility",
            control={"project_id": project.id, "problem": problem,
                     "intervention": item["title"],
                     "treat_queries": [], "ctrl_queries": []},
            status="preregistered", preregistered_at=now_iso(),
        )
        create_experiment(store, exp)
        created.append(exp.id)
    return {"problem": problem, "plan": plan, "preregistered": created}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

_DEFAULT_CANDIDATES = [
    {"title": "publish citable evidence page", "evidence": 0.8, "effort": "low",
     "reversibility": 1.0, "testability": 0.9},
    {"title": "add Organization + Product JSON-LD", "evidence": 0.7, "effort": "low",
     "reversibility": 1.0, "testability": 0.8},
    {"title": "rewrite pricing page for AI answers", "evidence": 0.6, "effort": "medium",
     "reversibility": 0.9, "testability": 0.7},
    {"title": "migrate site platform", "evidence": 0.3, "effort": "high",
     "reversibility": 0.3, "testability": 0.4},
]


def _paths() -> tuple[Path, Path]:
    return (Path(os.environ.get("BUTTER_CONFIG", "butter.json")),
            Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_plan(args) -> int:
    cfg, db = _paths()
    try:
        project = load_project(cfg)
        problem = args.problem or f"low AI visibility for {project.name}"
        candidates = list(_DEFAULT_CANDIDATES)
        if getattr(args, "intervention", None):
            candidates += [{"title": t, "evidence": 0.6, "effort": "medium",
                            "reversibility": 1.0, "testability": 0.7}
                           for t in args.intervention]
        with Store(db) as store:
            result = preregister_interventions(store, project, problem, candidates,
                                               top=args.top)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    print(f"intervention plan for: {problem}")
    for item in result["plan"]:
        print(f"  {item['rank']}. {item['title']}  score={item['score']} "
              f"effort={item['effort']}")
    print(f"pre-registered {len(result['preregistered'])} experiment(s)")
    return 0


def register(sub) -> None:
    p = sub.add_parser("intervene", help="intervention experiment planning")
    sp = p.add_subparsers(dest="sub", metavar="SUB")
    pl = sp.add_parser("plan", help="rank interventions and pre-register experiments")
    pl.add_argument("--problem", default="", help="problem statement")
    pl.add_argument("--intervention", action="append", default=[],
                    help="candidate intervention (repeatable)")
    pl.add_argument("--top", type=int, default=3)
    pl.add_argument("--json", action="store_true")
    pl.set_defaults(func=cmd_plan)
