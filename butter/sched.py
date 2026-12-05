"""Engine 08 — automation scheduling. Owner: orchestrator.

Recurring measurement cadences stored in the `schedules` table. `schedule run`
executes every enabled schedule now (draws + providers from the project config),
so a cron/task-manager only has to call `butter schedule run`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import load_project, slugify
from .db import Store
from .engine import compute_metrics, run_batch
from .providers import build_providers


def _paths():
    return Path(os.environ.get("BUTTER_CONFIG", "butter.json")), Path(os.environ.get("BUTTER_DB", "butter.db"))


def cmd_schedule_list(_args) -> int:
    cfg, db = _paths()
    project = load_project(cfg)
    with Store(db) as store:
        rows = store.query("SELECT * FROM schedules WHERE project_id=?", (project.id,))
    if not rows:
        print("no schedules. add one: butter schedule add --cadence weekly --draws 2")
        return 0
    for r in rows:
        targets = json.loads(r["target_ids_json"] or "[]")
        state = "on" if r["enabled"] else "off"
        print(f"{r['id']}  cadence={r['cadence']}  draws={r['draws']}  targets={targets or 'all'}  [{state}]")
    return 0


def cmd_schedule_add(args) -> int:
    cfg, db = _paths()
    project = load_project(cfg)
    sid = f"sch_{slugify(args.id or project.id)}"
    with Store(db) as store:
        store.execute(
            "INSERT OR REPLACE INTO schedules(id,project_id,cadence,target_ids_json,draws,enabled) "
            "VALUES(?,?,?,?,?,1)",
            (sid, project.id, args.cadence, json.dumps(args.target or []), args.draws),
        )
    print(f"added schedule {sid} ({args.cadence}, {args.draws} draw(s))")
    return 0


def cmd_schedule_remove(args) -> int:
    cfg, db = _paths()
    project = load_project(cfg)
    with Store(db) as store:
        store.execute("DELETE FROM schedules WHERE project_id=? AND id=?", (project.id, args.id))
    print(f"removed schedule {args.id}")
    return 0


def cmd_schedule_run(_args) -> int:
    cfg, db = _paths()
    project = load_project(cfg)
    with Store(db) as store:
        rows = store.query("SELECT * FROM schedules WHERE project_id=? AND enabled=1", (project.id,))
    if not rows:
        print("no enabled schedules.")
        return 0
    providers = build_providers(project)
    ran = 0
    for r in rows:
        with Store(db) as store:
            batch_id = run_batch(store, project, providers, repeats=r["draws"], note=f"schedule:{r['id']}")
            metrics = compute_metrics(store, batch_id)
        print(f"schedule {r['id']}: batch {batch_id}  visibility={metrics['visibility']:.1%}  "
              f"n={metrics['totals']['answers_ok']}")
        ran += 1
    print(f"ran {ran} schedule(s)")
    return 0


def register(sub) -> None:
    p = sub.add_parser("schedule", help="recurring measurement schedules")
    sp = p.add_subparsers(dest="sub", metavar="SUB")
    sp.add_parser("list", help="list schedules").set_defaults(func=cmd_schedule_list)
    a = sp.add_parser("add", help="add a schedule")
    a.add_argument("--id", default="")
    a.add_argument("--cadence", default="weekly", choices=["hourly", "daily", "weekly"])
    a.add_argument("--draws", type=int, default=2)
    a.add_argument("--target", action="append", default=[])
    a.set_defaults(func=cmd_schedule_add)
    r = sp.add_parser("remove", help="remove a schedule"); r.add_argument("id"); r.set_defaults(func=cmd_schedule_remove)
    sp.add_parser("run", help="run enabled schedules now").set_defaults(func=cmd_schedule_run)
