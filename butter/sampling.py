"""Adaptive sampling. Owner: agent A.
Allocate draws intelligently: stable query -> fewer, uncertain -> more, high-value ->
more, cheap provider -> exploratory, expensive -> targeted. Reuse measure.noise_floor.
CLI: butter sample plan [--json].
"""
from __future__ import annotations
import json
import os
from pathlib import Path

from .config import load_project
from .db import Store
from .measure import noise_floor

MIN_DRAWS = 1
MAX_DRAWS = 10
BASE_DRAWS = 2


def _as_float_list(values, prompts: list[str], default: float) -> list[float]:
    n = len(prompts)
    if values is None:
        return [default] * n
    if isinstance(values, dict):
        out = []
        for i, p in enumerate(prompts):
            v = values.get(p, values.get(i, values.get(str(i), default)))
            out.append(float(v))
        return out
    vals = [float(v) for v in list(values)]
    if len(vals) < n:
        vals = vals + [default] * (n - len(vals))
    return vals[:n]


def _normalize_providers(providers) -> list[dict]:
    out = []
    for p in providers or []:
        if isinstance(p, str):
            out.append({"name": p, "cost": 0.5})
        else:
            out.append({
                "name": p.get("name") or p.get("provider") or f"provider-{len(out)}",
                "cost": float(p.get("cost", 0.5)),
            })
    return out


def _provider_roles(provs: list[dict]) -> dict[str, str]:
    return {p["name"]: ("exploratory" if p["cost"] < 0.5 else "targeted")
            for p in provs}


def _provider_plan(provs: list[dict], value: float) -> dict[str, dict]:
    plan = {}
    for p in provs:
        if p["cost"] < 0.5:
            plan[p["name"]] = {"draws": 1, "role": "exploratory"}
        else:
            plan[p["name"]] = {"draws": 1 if value >= 0.5 else 0, "role": "targeted"}
    return plan


def adaptive_plan(prompts, providers, value_scores=None, stability=None) -> dict:
    """Per-prompt draw allocation.

    More draws for uncertain (high stability sd) and high-value prompts, fewer
    for stable ones. Cheap providers explore (a draw on every prompt); expensive
    providers target (draws only on high-value prompts).
    """
    prompts = list(prompts)
    provs = _normalize_providers(providers)
    n = len(prompts)
    if n == 0:
        return {"allocations": [], "total_draws": 0,
                "provider_roles": _provider_roles(provs)}

    vals = _as_float_list(value_scores, prompts, 0.5)
    sds = _as_float_list(stability, prompts, 0.0)

    max_sd = max(sds) if sds else 0.0
    allocations = []
    for i, p in enumerate(prompts):
        v = min(1.0, max(0.0, vals[i]))
        sd = max(0.0, sds[i])
        u = (sd / max_sd) if max_sd > 0 else 0.0
        draws = BASE_DRAWS + round(u * 4.0) + round(v * 2.0)
        draws = max(MIN_DRAWS, min(MAX_DRAWS, draws))
        allocations.append({
            "index": i,
            "prompt": p,
            "value": round(v, 3),
            "uncertainty": round(sd, 3),
            "draws": draws,
            "providers": _provider_plan(provs, v),
        })

    return {
        "allocations": allocations,
        "total_draws": sum(a["draws"] for a in allocations),
        "provider_roles": _provider_roles(provs),
    }


def stability_scores(noise_values) -> list[float]:
    """Convert per-prompt repeated measurements into stability (noise sd).

    ``noise_values`` is a list of lists (each inner list is one prompt's repeated
    measurement values). Reuses :func:`butter.measure.noise_floor`.
    """
    return [noise_floor(list(vals))["sd"] for vals in noise_values]


def _config_path() -> Path:
    return Path(os.environ.get("BUTTER_CONFIG", "butter.json"))


def _db_path() -> Path:
    return Path(os.environ.get("BUTTER_DB", "butter.db"))


def _cost_of(name: str, cfg) -> float:
    if isinstance(cfg, dict) and cfg.get("type") == "mock":
        return 0.0
    return 0.5


def _stability(project) -> list[float]:
    sds = [0.0] * len(project.prompts)
    with Store(_db_path()) as store:
        for i, p in enumerate(project.prompts):
            rows = store.query(
                "SELECT m.is_brand FROM mentions m "
                "JOIN answers a ON a.id = m.answer_id "
                "WHERE a.prompt_id = ? AND a.error IS NULL", (p.id,))
            flags = [1.0 if r["is_brand"] else 0.0 for r in rows]
            sds[i] = noise_floor(flags)["sd"]
    return sds


def cmd_plan(args) -> int:
    try:
        project = load_project(_config_path())
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    from .value import prompt_value
    prompts = [p.text for p in project.prompts]
    provs = [{"name": k, "cost": _cost_of(k, v)}
             for k, v in project.providers.items()]
    vals = [prompt_value(t, project) for t in prompts]
    sds = _stability(project)
    plan = adaptive_plan(prompts, provs, value_scores=vals, stability=sds)
    if getattr(args, "json", False):
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 0
    if not plan["allocations"]:
        print("no prompts — add one first: butter prompt add \"...\"")
        return 0
    print("adaptive draw plan")
    for a in plan["allocations"]:
        print(f"  {a['draws']}x  value={a['value']:.2f} sd={a['uncertainty']:.3f}  {a['prompt']}")
    print(f"total draws: {plan['total_draws']}")
    for name, role in plan["provider_roles"].items():
        print(f"  provider {name}: {role}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("sample", help="adaptive draw allocation")
    sp = p.add_subparsers(dest="sub", metavar="SUB")

    pl = sp.add_parser("plan", help="per-prompt draw allocation plan")
    pl.add_argument("--json", action="store_true", help="emit JSON")
    pl.set_defaults(func=cmd_plan)
