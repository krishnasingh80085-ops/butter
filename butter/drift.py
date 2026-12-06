"""Model/provider drift detection. Owner: agent B.
Separate 'visibility changed' from 'the model changed'. Track provider/model/version/
sampling/system-prompt/timestamp per run; flag regime changes. CLI: butter drift [--json].
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _safe_json(raw: str) -> dict:
    try:
        return json.loads(raw) if raw else {}
    except Exception:
        return {}


def detect_drift(store) -> dict:
    """Compare provider/model/model_version across batches; flag regime changes.

    A regime change is a provider set, model set, or (per provider+model) version
    change between consecutive batches, ordered by created_at then id.
    """
    batches = store.query("SELECT id, created_at FROM batches ORDER BY created_at ASC, id ASC")
    sigs = []
    for b in batches:
        rows = store.query(
            "SELECT DISTINCT provider, model, raw_json FROM answers WHERE batch_id=?",
            (b["id"],))
        signature = []
        for r in rows:
            raw = _safe_json(r["raw_json"])
            version = raw.get("model_version") or raw.get("version")
            signature.append({"provider": r["provider"], "model": r["model"],
                              "model_version": version})
        signature.sort(key=lambda s: (s["provider"] or "", s["model"] or ""))
        sigs.append({
            "batch_id": b["id"], "created_at": b["created_at"], "signature": signature,
            "providers": sorted({s["provider"] for s in signature}),
            "models": sorted({s["model"] for s in signature if s["model"]}),
        })

    regime_changes = []
    for i in range(1, len(sigs)):
        prev, cur = sigs[i - 1], sigs[i]
        changed = []
        if {s["provider"] for s in prev["signature"]} != {s["provider"] for s in cur["signature"]}:
            changed.append("provider")
        if {s["model"] for s in prev["signature"]} != {s["model"] for s in cur["signature"]}:
            changed.append("model")
        prev_ver = {(s["provider"], s["model"]): s["model_version"] for s in prev["signature"]}
        cur_ver = {(s["provider"], s["model"]): s["model_version"] for s in cur["signature"]}
        if any(prev_ver[k] != cur_ver[k] for k in set(prev_ver) & set(cur_ver)):
            changed.append("model_version")
        if changed:
            regime_changes.append({
                "from_batch": prev["batch_id"], "to_batch": cur["batch_id"],
                "changed": changed,
                "before": prev["signature"], "after": cur["signature"],
            })

    return {"batches": sigs, "regime_changes": regime_changes}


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


def cmd_drift(args) -> int:
    try:
        from .db import Store
        with Store(_db_path()) as store:
            result = detect_drift(store)
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    lines = ["DRIFT", "=" * 40]
    for b in result["batches"]:
        sig = ", ".join(f"{s['provider']}:{s['model'] or '-'}" for s in b["signature"]) or "(empty)"
        lines.append(f"batch {b['batch_id']}: {sig}")
    if result["regime_changes"]:
        lines.append("regime changes:")
        for c in result["regime_changes"]:
            lines.append(f"  {c['from_batch']} -> {c['to_batch']}: {', '.join(c['changed'])}")
    else:
        lines.append("no regime changes detected.")
    _emit({**result, "_lines": lines}, args)
    return 0


def register(sub) -> None:
    p = sub.add_parser("drift", help="model/provider drift detection")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_drift)
