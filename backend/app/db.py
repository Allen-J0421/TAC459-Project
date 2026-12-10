"""SQLite storage (one file; a Railway volume in production).

JSON columns hold Pydantic dumps. One short-lived connection per call keeps it safe to use from
FastAPI's threadpool and background tasks.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import settings
from .passwords import hash_password, verify_password

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL,                 -- 'review' | 'training'
    source TEXT NOT NULL DEFAULT 'upload',  -- 'upload' | 'mvfoul'
    status TEXT NOT NULL,               -- 'queued' | 'running' | 'done' | 'error'
    stage TEXT NOT NULL,                -- 'queued' | 'perception' | 'rules' | 'reasoning' | 'graph' | 'done'
    description TEXT NOT NULL DEFAULT '',
    video_paths TEXT NOT NULL,          -- JSON list of file paths (one per camera view)
    profile_id TEXT,
    expert_label TEXT,                  -- JSON {severity, action_type} (MV-Foul, later)
    perception TEXT,                    -- JSON PerceptionOut
    decision TEXT,                      -- JSON Decision
    graph TEXT,                         -- JSON validated graph
    rules_grounded INTEGER NOT NULL DEFAULT 0,
    referee_action TEXT,
    usage TEXT,                         -- JSON list of token-usage records
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(id),
    profile_id TEXT NOT NULL REFERENCES profiles(id),
    answer TEXT NOT NULL,               -- JSON {severity, action_type, restart}
    rationale TEXT NOT NULL,
    verdict TEXT NOT NULL,              -- JSON deterministic comparison
    feedback TEXT NOT NULL,             -- JSON FeedbackOut
    created_at TEXT NOT NULL,
    UNIQUE (case_id, profile_id)
);
"""

JSON_COLUMNS = {"video_paths", "expert_label", "perception", "decision", "graph", "usage", "answer", "verdict", "feedback"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        # Add account details to existing prototype databases without losing profiles or cases.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(profiles)")}
        for name in ("email", "soccer_level", "use_case", "role", "team", "bio", "password_hash"):
            if name not in columns:
                conn.execute(f"ALTER TABLE profiles ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
        if "is_guest" not in columns:
            conn.execute("ALTER TABLE profiles ADD COLUMN is_guest INTEGER NOT NULL DEFAULT 0")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS profiles_email ON profiles(email) WHERE email != ''")
        case_columns = {row["name"] for row in conn.execute("PRAGMA table_info(cases)")}
        for name in ("sample_id", "request_key"):
            if name not in case_columns:
                conn.execute(f"ALTER TABLE cases ADD COLUMN {name} TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS cases_request_key ON cases(request_key) WHERE request_key IS NOT NULL")


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    if "is_guest" in out:
        out["is_guest"] = bool(out["is_guest"])
    if "password_hash" in out:
        out["has_password"] = bool(out.pop("password_hash"))
    for key in JSON_COLUMNS & out.keys():
        if out[key] is not None:
            out[key] = json.loads(out[key])
    return out


def _dump(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return value


# ---------- profiles ----------

def create_profile(name: str, email: str = "", soccer_level: str = "", use_case: str = "",
                   role: str = "", team: str = "", bio: str = "", password: str = "", *, is_guest: bool = False) -> dict:
    pid = new_id()
    with connect() as conn:
        conn.execute(
            """INSERT INTO profiles (id, name, created_at, email, soccer_level, use_case, role, team, bio, is_guest, password_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (pid, name, now(), email, soccer_level, use_case, role, team, bio, is_guest,
             hash_password(password) if password else ""),
        )
    return get_profile(pid)  # type: ignore[return-value]


def get_profile(pid: str) -> dict | None:
    with connect() as conn:
        return _row(conn.execute("SELECT * FROM profiles WHERE id = ?", (pid,)).fetchone())


def get_profile_by_email(email: str) -> dict | None:
    with connect() as conn:
        return _row(conn.execute("SELECT * FROM profiles WHERE email = ? AND is_guest = 0", (email,)).fetchone())


def check_profile_password(pid: str, password: str) -> bool:
    with connect() as conn:
        row = conn.execute("SELECT password_hash FROM profiles WHERE id = ?", (pid,)).fetchone()
    return row is not None and verify_password(password, row["password_hash"])


def update_profile(pid: str, name: str, email: str = "", soccer_level: str = "", use_case: str = "",
                   role: str = "", team: str = "", bio: str = "", password: str = "") -> dict:
    with connect() as conn:
        conn.execute(
            "UPDATE profiles SET name=?, email=?, soccer_level=?, use_case=?, role=?, team=?, bio=? WHERE id=?",
            (name, email, soccer_level, use_case, role, team, bio, pid),
        )
        if password:
            conn.execute("UPDATE profiles SET password_hash = ? WHERE id = ?", (hash_password(password), pid))
    return get_profile(pid)  # type: ignore[return-value]


# ---------- cases ----------

def create_case(*, case_id: str, mode: str, description: str, video_paths: list[str],
                profile_id: str | None, source: str = "upload", expert_label: dict | None = None) -> dict:
    ts = now()
    with connect() as conn:
        conn.execute(
            """INSERT INTO cases (id, mode, source, status, stage, description, video_paths, profile_id,
                                  expert_label, created_at, updated_at)
               VALUES (?, ?, ?, 'queued', 'queued', ?, ?, ?, ?, ?, ?)""",
            (case_id, mode, source, description, json.dumps(video_paths), profile_id,
             _dump(expert_label), ts, ts),
        )
    return get_case(case_id)  # type: ignore[return-value]


def update_case(case_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with connect() as conn:
        conn.execute(f"UPDATE cases SET {cols} WHERE id = ?", [_dump(v) for v in fields.values()] + [case_id])


def create_sample_case(*, sample_id: str, mode: str, profile_id: str, request_id: str,
                       description: str, video_paths: list[str]) -> tuple[dict, bool]:
    """One atomic insert per per-profile request key, even for concurrent retries."""
    key = f"{profile_id}:{request_id}"
    ts = now()
    with connect() as conn:
        cursor = conn.execute(
            """INSERT OR IGNORE INTO cases
               (id, mode, source, status, stage, description, video_paths, profile_id, sample_id,
                request_key, created_at, updated_at)
               VALUES (?, ?, 'mvfoul', 'queued', 'queued', ?, ?, ?, ?, ?, ?, ?)""",
            (new_id(), mode, description, json.dumps(video_paths), profile_id, sample_id, key, ts, ts),
        )
        case = _row(conn.execute("SELECT * FROM cases WHERE request_key = ?", (key,)).fetchone())
        return case, cursor.rowcount == 1


def queue_retry(case_id: str) -> bool:
    with connect() as conn:
        return conn.execute(
            "UPDATE cases SET status='queued', stage='queued', error=NULL, updated_at=? WHERE id=? AND status='error'",
            (now(), case_id),
        ).rowcount == 1


def get_case(case_id: str) -> dict | None:
    with connect() as conn:
        return _row(conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone())


def list_cases(mode: str | None = None, profile_id: str | None = None, limit: int = 50) -> list[dict]:
    sql, args = "SELECT * FROM cases WHERE 1=1", []
    if mode:
        sql += " AND mode = ?"
        args.append(mode)
    if profile_id:
        sql += " AND profile_id = ?"
        args.append(profile_id)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(limit)
    with connect() as conn:
        return [_row(r) for r in conn.execute(sql, args).fetchall()]  # type: ignore[misc]


# ---------- attempts ----------

def create_attempt(*, case_id: str, profile_id: str, answer: dict, rationale: str,
                   verdict: dict, feedback: dict) -> dict:
    aid = new_id()
    with connect() as conn:
        conn.execute(
            """INSERT INTO attempts (id, case_id, profile_id, answer, rationale, verdict, feedback, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (aid, case_id, profile_id, json.dumps(answer), rationale, json.dumps(verdict),
             json.dumps(feedback), now()),
        )
        return _row(conn.execute("SELECT * FROM attempts WHERE id = ?", (aid,)).fetchone())  # type: ignore[return-value]


def get_attempt(case_id: str, profile_id: str | None) -> dict | None:
    if not profile_id:
        return None
    with connect() as conn:
        return _row(conn.execute(
            "SELECT * FROM attempts WHERE case_id = ? AND profile_id = ?", (case_id, profile_id)
        ).fetchone())


def list_attempts(profile_id: str, limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT a.*, c.decision AS case_decision, c.expert_label AS case_expert_label
               FROM attempts a JOIN cases c ON c.id = a.case_id
               WHERE a.profile_id = ? ORDER BY a.created_at DESC LIMIT ?""",
            (profile_id, limit),
        ).fetchall()
    out = []
    for r in rows:
        d = _row(r)
        assert d is not None
        for k in ("case_decision", "case_expert_label"):
            if d.get(k):
                d[k] = json.loads(d[k])
        out.append(d)
    return out
