"""Provider reliability & data quality. Owner: agent B.
Track per provider/model: success rate, timeout rate, latency, cost, citation
completeness, answer consistency, error rate; flag degraded providers ('confidence
reduced: 17% of draws failed'). Reuse runs/observations tables. CLI: butter reliability [--json].
"""
from __future__ import annotations

import json
import os
import re
import statistics
from pathlib import Path

ERROR_RATE_FLAG = 0.1


def _has_citation(citations_json: str, answer_id: int, cited_ids: set) -> bool:
    if answer_id in cited_ids:
        return True
    try:
        return bool(json.loads(citations_json)) if citations_json else False
    except Exception:
        return False


def _consistency(texts_by_prompt: dict) -> float | None:
    groups = [v for v in texts_by_prompt.values() if len(v) >= 2]
    if not groups:
        return None
    consistent = sum(1 for v in groups if len(set(v)) == 1)
    return round(consistent / len(groups), 4)


def provider_reliability(store) -> dict:
    """Per provider/model: success/timeout/error rate, latency, cost, citations,
    consistency. Flags providers whose error_rate exceeds ``ERROR_RATE_FLAG``."""
    rows = store.query(
        "SELECT id, prompt_id, provider, model, text, latency_ms, error, citations_json "
        "FROM answers"
    )
    cit_rows = store.query("SELECT answer_id, COUNT(*) AS n FROM citations GROUP BY answer_id")
    cited_ids = {r["answer_id"] for r in cit_rows if (r["n"] or 0) > 0}

    groups: dict = {}
    for r in rows:
        key = (r["provider"] or "", r["model"] or "")
        g = groups.setdefault(key, {
            "provider": r["provider"] or "", "model": r["model"] or "",
            "total": 0, "errors": 0, "timeouts": 0,
            "latencies": [], "cited": 0, "texts_by_prompt": {},
        })
        g["total"] += 1
        if r["latency_ms"] is not None:
            g["latencies"].append(r["latency_ms"])
        err = (r["error"] or "").strip()
        if err:
            g["errors"] += 1
            if re.search(r"timeout|timed\s*out", err, re.IGNORECASE):
                g["timeouts"] += 1
        if _has_citation(r["citations_json"], r["id"], cited_ids):
            g["cited"] += 1
        if not err and r["text"]:
            g["texts_by_prompt"].setdefault(r["prompt_id"], []).append(r["text"])

    # Cost aggregates live on runs (joined through targets), not answers.
    cost_by_key: dict = {}
    for r in store.query(
            "SELECT r.cost_micros, t.provider, t.model "
            "FROM runs r LEFT JOIN targets t ON t.id = r.target_id"):
        if r["cost_micros"] is None:
            continue
        key = (r["provider"] or "", r["model"] or "")
        cost_by_key[key] = cost_by_key.get(key, 0) + int(r["cost_micros"])
    for key in cost_by_key:
        if key not in groups:
            groups[key] = {"provider": key[0], "model": key[1], "total": 0,
                           "errors": 0, "timeouts": 0, "latencies": [],
                           "cited": 0, "texts_by_prompt": {}}

    providers = []
    for key in sorted(groups):
        g = groups[key]
        total = g["total"]
        error_rate = (g["errors"] / total) if total else 0.0
        success_rate = (1.0 - error_rate) if total else None
        timeout_rate = (g["timeouts"] / total) if total else 0.0
        latency_ms = round(statistics.mean(g["latencies"]), 1) if g["latencies"] else None
        citation_completeness = (g["cited"] / total) if total else 0.0
        providers.append({
            "provider": g["provider"], "model": g["model"], "draws": total,
            "success_rate": round(success_rate, 4) if success_rate is not None else None,
            "timeout_rate": round(timeout_rate, 4),
            "error_rate": round(error_rate, 4),
            "latency_ms": latency_ms,
            "cost_micros": cost_by_key.get(key),
            "citation_completeness": round(citation_completeness, 4),
            "consistency": _consistency(g["texts_by_prompt"]),
        })

    flagged = [
        {"provider": p["provider"], "model": p["model"], "error_rate": p["error_rate"],
         "reason": f"error rate {p['error_rate']:.1%} exceeds {ERROR_RATE_FLAG:.0%} threshold"}
        for p in providers
        if p["error_rate"] is not None and p["error_rate"] > ERROR_RATE_FLAG
    ]
    return {"providers": providers, "flagged": flagged}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _db_path() -> Path:
    return Path(os.environ.get("BUTTER_DB", "butter.db"))


def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps({k: v for k, v in payload.items() if k != "_lines"}, indent=2))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_reliability(args) -> int:
    try:
        from .db import Store
        with Store(_db_path()) as store:
            report = provider_reliability(store)
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    lines = ["PROVIDER RELIABILITY", "=" * 40]
    for p in report["providers"]:
        name = f"{p['provider']}:{p['model']}".rstrip(":")
        lines.append(f"{name:<24} draws={p['draws']:<4} err={p['error_rate']:.0%} "
                     f"lat={p['latency_ms']}ms")
    if report["flagged"]:
        lines.append("flagged (error rate > 10%):")
        for f in report["flagged"]:
            lines.append(f"  {f['provider']}:{f['model']}  {f['reason']}")
    else:
        lines.append("no providers flagged.")
    _emit({"providers": report["providers"], "flagged": report["flagged"],
           "_lines": lines}, args)
    return 0


def register(sub) -> None:
    p = sub.add_parser("reliability", help="per-provider reliability & data quality")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_reliability)
