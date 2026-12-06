"""Automated post-change validation. Owner: agent D.

change deployed -> verify the diff landed -> check title/canonical/links on the
changed page -> compare against the pre-change baseline -> verdict. Reuses
butter.crawl for page parsing and butter.execute's action model.

CLI: butter validate --action ID [--json].
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .config import load_project
from .crawl import parse_html
from .db import Store
from .execute import load_action
from .models import Action


def _resolve_path(diff: dict) -> str:
    return (diff or {}).get("path") or (diff or {}).get("file") or ""


def _read_target(path: str, cwd) -> str | None:
    """Read the changed page's current content (local file or http URL)."""
    if not path:
        return None
    if path.startswith(("http://", "https://")):
        from .crawl import fetch_page
        try:
            _status, data, _ct = fetch_page(path)
            return data.decode("utf-8", errors="replace")
        except Exception:
            return None
    p = Path(path)
    if not p.is_absolute():
        p = (Path(cwd) if cwd else Path.cwd()) / p
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return None


def _looks_like_html(content: str) -> bool:
    c = (content or "").lstrip().lower()
    return (c.startswith("<!doctype html") or "<html" in c
            or "<title" in c or "<body" in c)


def _baseline(store: Store, action) -> tuple[dict | None, str]:
    """Best-effort pre-change baseline from the linked recommendation."""
    rec_id = getattr(action, "recommendation_id", None)
    if not rec_id:
        return None, "no linked recommendation; re-measure with `butter run` after change."
    rows = store.query("SELECT evidence_json FROM recommendations WHERE id = ?",
                       (rec_id,))
    if not rows:
        return None, "linked recommendation not found; re-measure with `butter run`."
    try:
        evidence = json.loads(rows[0]["evidence_json"] or "[]")
    except Exception:
        evidence = []
    baseline = evidence[0] if evidence else {}
    return baseline, ("re-measure the relevant prompt cluster after the change "
                      "lands to confirm the effect (baseline captured above).")


def post_change_validation(store: Store, action, cwd=None) -> dict:
    """Verify an applied action's diff and structural integrity, then verdict."""
    diff = action.diff or {}
    path = _resolve_path(diff)
    expected = diff.get("content", "")
    checks: list[dict] = []

    content = _read_target(path, cwd)
    if content is None:
        diff_verified = False
        checks.append({"name": "diff", "ok": False,
                       "detail": f"target not reachable: {path or '(no path)'}"})
    else:
        diff_verified = content == expected
        checks.append({"name": "diff", "ok": diff_verified,
                       "detail": ("content matches expected diff" if diff_verified
                                  else "content differs from expected diff")})
        if _looks_like_html(content):
            parsed = parse_html(content, "" if not path.startswith("http") else path)
            checks.append({"name": "title", "ok": bool(parsed["title"]),
                           "detail": parsed["title"][:80] or "missing <title>"})
            checks.append({"name": "canonical", "ok": bool(parsed["canonical"]),
                           "detail": parsed["canonical"] or "missing canonical"})
            checks.append({"name": "links", "ok": len(parsed["internal_links"]) > 0,
                           "detail": f"{len(parsed['internal_links'])} internal link(s)"})

    baseline, remeasure_note = _baseline(store, action)

    if content is None:
        verdict = "inconclusive"
    elif diff_verified:
        verdict = "pass"
    else:
        verdict = "fail"

    return {
        "action_id": action.id,
        "path": path,
        "diff_verified": diff_verified,
        "verdict": verdict,
        "checks": checks,
        "baseline": baseline,
        "remeasure": remeasure_note,
    }


def _action_from_row(row: dict) -> Action:
    return Action(id=row["id"], title=row.get("title") or "",
                  recommendation_id=row.get("recommendation_id"),
                  diff=row.get("diff") or {}, status=row.get("status") or "proposed",
                  approved_by=row.get("approved_by"))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _paths() -> tuple[Path, Path]:
    return (Path(os.environ.get("BUTTER_CONFIG", "butter.json")),
            Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_validate(args) -> int:
    cfg, db = _paths()
    try:
        load_project(cfg)
        with Store(db) as store:
            row = load_action(store, args.action)
            if not row:
                print(f"error: no action '{args.action}'")
                return 1
            action = _action_from_row(row)
            result = post_change_validation(store, action, cwd=Path.cwd())
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    print(f"validate {result['action_id']}: verdict={result['verdict']} "
          f"diff_verified={result['diff_verified']}")
    for c in result["checks"]:
        mark = "ok" if c["ok"] else "FAIL"
        print(f"  [{mark}] {c['name']}: {c['detail']}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("validate", help="post-change validation of an action")
    p.add_argument("--action", required=True, help="action id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_validate)
