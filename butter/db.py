"""SQLite persistence. One file, stdlib only, fully auditable."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    data_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    note TEXT,
    providers TEXT,
    repeats INTEGER,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    prompt_id TEXT NOT NULL,
    prompt_text TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT,
    text TEXT,
    citations_json TEXT,
    raw_json TEXT,
    latency_ms INTEGER,
    error TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(id)
);

CREATE TABLE IF NOT EXISTS mentions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    answer_id INTEGER NOT NULL,
    entity TEXT NOT NULL,
    is_brand INTEGER NOT NULL,
    position INTEGER,
    count INTEGER,
    sentiment TEXT,
    snippet TEXT,
    FOREIGN KEY (answer_id) REFERENCES answers(id)
);

CREATE TABLE IF NOT EXISTS citations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    answer_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    domain TEXT NOT NULL,
    category TEXT,
    is_brand INTEGER,
    FOREIGN KEY (answer_id) REFERENCES answers(id)
);

CREATE INDEX IF NOT EXISTS idx_answers_batch ON answers(batch_id);
CREATE INDEX IF NOT EXISTS idx_mentions_answer ON mentions(answer_id);
CREATE INDEX IF NOT EXISTS idx_citations_answer ON citations(answer_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: str | Path = "butter.db"):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---- projects ----
    def upsert_project(self, project_id: str, name: str, data: dict) -> None:
        self.conn.execute(
            "INSERT INTO projects(id,name,data_json,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, data_json=excluded.data_json, "
            "updated_at=excluded.updated_at",
            (project_id, name, json.dumps(data), now_iso()),
        )
        self.conn.commit()

    def get_project(self, project_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT data_json FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        return json.loads(row["data_json"]) if row else None

    # ---- batches ----
    def create_batch(self, batch_id: str, project_id: str, providers: list[str],
                     repeats: int, note: str = "") -> None:
        self.conn.execute(
            "INSERT INTO batches(id,project_id,created_at,note,providers,repeats) "
            "VALUES(?,?,?,?,?,?)",
            (batch_id, project_id, now_iso(), note, json.dumps(providers), repeats),
        )
        self.conn.commit()

    def get_batch(self, batch_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM batches WHERE id=?", (batch_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["providers"] = json.loads(d.get("providers") or "[]")
        return d

    def latest_batch(self, project_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM batches WHERE project_id=? ORDER BY created_at DESC, id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["providers"] = json.loads(d.get("providers") or "[]")
        return d

    # ---- answers ----
    def add_answer(self, batch_id: str, prompt_id: str, prompt_text: str,
                   provider: str, model: str, text: str, citations: list[str],
                   raw: dict, latency_ms: int, error: str | None) -> int:
        cur = self.conn.execute(
            "INSERT INTO answers(batch_id,prompt_id,prompt_text,provider,model,text,"
            "citations_json,raw_json,latency_ms,error,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (batch_id, prompt_id, prompt_text, provider, model, text,
             json.dumps(citations), json.dumps(raw), latency_ms, error, now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def answers_for_batch(self, batch_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM answers WHERE batch_id=? ORDER BY id", (batch_id,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["citations"] = json.loads(d.get("citations_json") or "[]")
            out.append(d)
        return out

    def add_mentions(self, answer_id: int, mentions: list[dict]) -> None:
        self.conn.executemany(
            "INSERT INTO mentions(answer_id,entity,is_brand,position,count,sentiment,snippet) "
            "VALUES(?,?,?,?,?,?,?)",
            [
                (answer_id, m["entity"], int(m["is_brand"]), m.get("position"),
                 m.get("count", 1), m.get("sentiment"), (m.get("snippet") or "")[:280])
                for m in mentions
            ],
        )
        self.conn.commit()

    def add_citations(self, answer_id: int, citations: list[dict]) -> None:
        self.conn.executemany(
            "INSERT INTO citations(answer_id,url,domain,category,is_brand) VALUES(?,?,?,?,?)",
            [
                (answer_id, c["url"], c["domain"], c.get("category"),
                 int(c.get("is_brand", False)))
                for c in citations
            ],
        )
        self.conn.commit()
