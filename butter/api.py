"""Engine 08 — REST API (stdlib http.server). Owner: orchestrator.

A thin read-only JSON API over the live engine so another agent or service can
pull status and visibility without touching internal modules. Serve with
`butter api serve --port 8245`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import load_project
from .db import Store
from .engine import compute_metrics


def _paths():
    return Path(os.environ.get("BUTTER_CONFIG", "butter.json")), Path(os.environ.get("BUTTER_DB", "butter.db"))


def _snapshot() -> dict:
    cfg, db = _paths()
    try:
        project = load_project(cfg)
    except Exception as e:
        return {"health": {"ok": False, "error": f"config: {e}"}}
    with Store(db) as store:
        batch = store.latest_batch(project.id)
        metrics = compute_metrics(store, batch["id"]) if batch else None
    return {
        "health": {"ok": True},
        "brand": {"id": project.id, "name": project.name, "domain": project.website, "industry": project.industry},
        "visibility": metrics,
    }


def make_handler():
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, obj):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            ep = self.path.strip("/") or "health"
            data = _snapshot()
            if ep in data:
                self._send(200, data[ep])
            else:
                self._send(404, {"error": "not found", "paths": sorted(data.keys())})

        def log_message(self, *args):  # silence per-request logs
            pass

    return Handler


def cmd_api_serve(args) -> int:
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler())
    print(f"butter api listening on http://127.0.0.1:{args.port}")
    print("endpoints: /health /brand /visibility")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def register(sub) -> None:
    p = sub.add_parser("api", help="developer platform")
    sp = p.add_subparsers(dest="sub", metavar="SUB")
    s = sp.add_parser("serve", help="start the REST API")
    s.add_argument("--port", type=int, default=8245)
    s.set_defaults(func=cmd_api_serve)
