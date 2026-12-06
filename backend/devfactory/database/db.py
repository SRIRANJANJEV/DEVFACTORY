"""SQLite persistence. Large artefacts stay on disk; rows hold summaries and paths.

Schema is created idempotently by ``init_db`` (versioned with ``PRAGMA user_version``).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from devfactory.models.contracts import utcnow

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL,
    current_stage TEXT,
    repo_url TEXT NOT NULL,
    base_commit TEXT,
    config_json TEXT NOT NULL,
    summary_json TEXT,
    error_json TEXT
);
CREATE TABLE IF NOT EXISTS stages (
    run_id TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    inputs_json TEXT,
    outputs_json TEXT,
    error_json TEXT,
    PRIMARY KEY (run_id, name)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    stage TEXT,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    data_json TEXT
);
CREATE INDEX IF NOT EXISTS events_run ON events(run_id, id);
CREATE TABLE IF NOT EXISTS repositories (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    release_tag TEXT,
    base_commit TEXT,
    license TEXT,
    language TEXT,
    snapshot_path TEXT,
    intel_path TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidates (
    run_id TEXT NOT NULL,
    id TEXT NOT NULL,
    round INTEGER NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    rejection_reason TEXT,
    failure_class TEXT,
    repairs INTEGER NOT NULL DEFAULT 0,
    data_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (run_id, id)
);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    candidate_id TEXT,
    title TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    task_dir TEXT,
    certificate_path TEXT,
    mutation_score REAL,
    origin TEXT NOT NULL DEFAULT 'pipeline',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS harbor_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    run_id TEXT,
    agent TEXT NOT NULL,
    executor TEXT NOT NULL,
    reward REAL,
    expected REAL NOT NULL,
    passed INTEGER NOT NULL,
    failure_class TEXT,
    data_json TEXT NOT NULL,
    ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    actor TEXT NOT NULL,
    subject TEXT,
    data_json TEXT
);
CREATE TABLE IF NOT EXISTS cassettes (
    key TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    path TEXT NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS compliance (
    run_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    status TEXT NOT NULL,
    data_json TEXT NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY (run_id, rule_id)
);
"""


class Database:
    """Thread-safe small wrapper. One connection per call keeps SQLite happy across threads."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            c = sqlite3.connect(self.path, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA foreign_keys=ON")
            try:
                yield c
                c.commit()
            finally:
                c.close()

    def init_db(self) -> None:
        with self.conn() as c:
            c.executescript(SCHEMA)
            c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    # ------------------------------------------------------------ generic helpers
    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.conn() as c:
            return [dict(r) for r in c.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self.conn() as c:
            cur = c.execute(sql, params)
            return cur.lastrowid or 0

    # ------------------------------------------------------------ runs
    def create_run(self, run_id: str, repo_url: str, config: dict) -> None:
        now = utcnow()
        self.execute(
            "INSERT INTO runs(id, created_at, updated_at, status, repo_url, config_json)"
            " VALUES (?,?,?,?,?,?)",
            (run_id, now, now, "pending", repo_url, json.dumps(config)),
        )

    def update_run(self, run_id: str, **fields) -> None:
        if not fields:
            return
        fields["updated_at"] = utcnow()
        cols = []
        vals = []
        for k, v in fields.items():
            if k.endswith("_json") and not isinstance(v, str) and v is not None:
                v = json.dumps(v, default=str)
            cols.append(f"{k}=?")
            vals.append(v)
        vals.append(run_id)
        self.execute(f"UPDATE runs SET {', '.join(cols)} WHERE id=?", tuple(vals))

    def get_run(self, run_id: str) -> dict | None:
        return self.one("SELECT * FROM runs WHERE id=?", (run_id,))

    # ------------------------------------------------------------ stages
    def upsert_stage(self, run_id: str, name: str, **fields) -> None:
        existing = self.one("SELECT * FROM stages WHERE run_id=? AND name=?", (run_id, name))
        for k in list(fields):
            if k.endswith("_json") and fields[k] is not None and not isinstance(fields[k], str):
                fields[k] = json.dumps(fields[k], default=str)
        if existing is None:
            fields.setdefault("status", "pending")
            cols = ["run_id", "name", *fields.keys()]
            self.execute(
                f"INSERT INTO stages({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                (run_id, name, *fields.values()),
            )
        elif fields:
            sets = ", ".join(f"{k}=?" for k in fields)
            self.execute(
                f"UPDATE stages SET {sets} WHERE run_id=? AND name=?",
                (*fields.values(), run_id, name),
            )

    def stages(self, run_id: str) -> list[dict]:
        return self.query("SELECT * FROM stages WHERE run_id=? ORDER BY rowid", (run_id,))

    # ------------------------------------------------------------ events
    def add_event(self, run_id: str, level: str, kind: str, message: str, stage=None, data=None):
        return self.execute(
            "INSERT INTO events(run_id, ts, level, stage, kind, message, data_json)"
            " VALUES (?,?,?,?,?,?,?)",
            (run_id, utcnow(), level, stage, kind, message, json.dumps(data, default=str) if data else None),
        )

    def events(self, run_id: str, after_id: int = 0, limit: int = 500) -> list[dict]:
        return self.query(
            "SELECT * FROM events WHERE run_id=? AND id>? ORDER BY id LIMIT ?",
            (run_id, after_id, limit),
        )

    # ------------------------------------------------------------ ledger
    def ledger(self, run_id: str | None, kind: str, actor: str, subject: str | None, data=None):
        return self.execute(
            "INSERT INTO ledger(run_id, ts, kind, actor, subject, data_json) VALUES (?,?,?,?,?,?)",
            (run_id, utcnow(), kind, actor, subject, json.dumps(data, default=str) if data else None),
        )

    # ------------------------------------------------------------ candidates / tasks
    def upsert_candidate(self, run_id: str, cand: dict, **extra) -> None:
        now = utcnow()
        self.execute(
            "INSERT INTO candidates(run_id, id, round, kind, title, status, rejection_reason,"
            " failure_class, repairs, data_json, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(run_id, id) DO UPDATE SET status=excluded.status,"
            " rejection_reason=excluded.rejection_reason, failure_class=excluded.failure_class,"
            " repairs=excluded.repairs, data_json=excluded.data_json, updated_at=excluded.updated_at",
            (
                run_id,
                cand["id"],
                cand.get("round", 1),
                cand["kind"],
                cand["title"],
                cand.get("status", "proposed"),
                cand.get("rejection_reason"),
                extra.get("failure_class"),
                extra.get("repairs", 0),
                json.dumps(cand, default=str),
                now,
            ),
        )

    def upsert_task(self, task: dict) -> None:
        task = {**task, "updated_at": utcnow()}
        cols = list(task)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "id")
        self.execute(
            f"INSERT INTO tasks({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
            f" ON CONFLICT(id) DO UPDATE SET {updates}",
            tuple(task.values()),
        )

    def add_harbor_result(self, run_id: str | None, result: dict) -> None:
        self.execute(
            "INSERT INTO harbor_results(task_id, run_id, agent, executor, reward, expected, passed,"
            " failure_class, data_json, ts) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                result["task_id"],
                run_id,
                result["agent"],
                result.get("executor", "harbor"),
                result.get("reward"),
                result["expected"],
                1 if result["passed"] else 0,
                result.get("failure_class"),
                json.dumps(result, default=str),
                result.get("timestamp") or utcnow(),
            ),
        )
