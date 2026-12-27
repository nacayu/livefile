"""Durable state for comment_cron. Never stores comment bodies."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

THREAD_STATES = ("open", "closed", "noise", "backlog", "muted", "skipped", "stalled")
REVIEW_STATES = ("pending", "reviewed", "failed", "unreviewed")

SCHEMA = """
CREATE TABLE IF NOT EXISTS threads (
  root_id INTEGER PRIMARY KEY,
  document_id TEXT NOT NULL,
  state TEXT NOT NULL,
  review_state TEXT NOT NULL DEFAULT 'pending',
  last_message_id INTEGER,
  last_message_at TEXT,
  message_set_hash TEXT,
  doc_hash TEXT,
  doc_hash_mode TEXT,
  seen_fp TEXT NOT NULL,
  reviewed_fp TEXT,
  prompt_version TEXT,
  model TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_retry_at TEXT,
  last_error TEXT,
  suspect INTEGER NOT NULL DEFAULT 0,
  first_seen_at TEXT NOT NULL,
  last_reviewed_at TEXT,
  closed_reason TEXT,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL,
  root_id INTEGER NOT NULL,
  model TEXT,
  task_id TEXT,
  category TEXT,
  confidence REAL,
  result_json TEXT,
  verified INTEGER NOT NULL DEFAULT 0,
  verify_errors TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT,
  finished_at TEXT,
  scanned_docs INTEGER,
  open_threads INTEGER,
  new_items INTEGER,
  backlog_count INTEGER,
  peer_calls INTEGER,
  peer_status TEXT,
  digest_written INTEGER,
  digest_hash TEXT,
  error TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class StateStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection: sqlite3.Connection | None = None

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None:
            self._connection = sqlite3.connect(self.path, timeout=10)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA busy_timeout=10000")
            self._connection.executescript(SCHEMA)
        return self._connection

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def get_thread(self, root_id: int) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM threads WHERE root_id=?", (root_id,)).fetchone()
        return dict(row) if row else None

    def all_threads(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.connection.execute("SELECT * FROM threads")]

    def upsert_thread(self, root_id: int, **fields: Any) -> dict[str, Any]:
        existing = self.get_thread(root_id) or {}
        now = utcnow()
        row = {
            "root_id": root_id,
            "document_id": "",
            "state": "open",
            "review_state": "pending",
            "last_message_id": None,
            "last_message_at": None,
            "message_set_hash": None,
            "doc_hash": None,
            "doc_hash_mode": None,
            "seen_fp": "",
            "reviewed_fp": None,
            "prompt_version": None,
            "model": None,
            "attempts": 0,
            "next_retry_at": None,
            "last_error": None,
            "suspect": 0,
            "first_seen_at": now,
            "last_reviewed_at": None,
            "closed_reason": None,
            "updated_at": now,
        }
        row.update(existing)
        row.update(fields)
        row["root_id"] = root_id
        row["updated_at"] = now
        if row["state"] not in THREAD_STATES:
            raise ValueError(f"invalid thread state: {row['state']}")
        if row["review_state"] not in REVIEW_STATES:
            raise ValueError(f"invalid review state: {row['review_state']}")
        columns = list(row)
        placeholders = ",".join("?" for _ in columns)
        updates = ",".join(f"{name}=excluded.{name}" for name in columns if name not in ("root_id", "first_seen_at"))
        self.connection.execute(
            f"INSERT INTO threads ({','.join(columns)}) VALUES ({placeholders}) "
            f"ON CONFLICT(root_id) DO UPDATE SET {updates}",
            [row[name] for name in columns],
        )
        self.connection.commit()
        return self.get_thread(root_id) or row

    def set_reviewed(self, run_id: int, root_id: int, *, model: str, task_id: str | None,
                     category: str, confidence: float, result: dict[str, Any],
                     reviewed_fp: str, prompt_version: str, errors: list[str] | None = None) -> None:
        import json

        now = utcnow()
        with self.connection:
            self.connection.execute(
                "UPDATE threads SET review_state='reviewed', reviewed_fp=?, model=?, prompt_version=?, "
                "attempts=0, next_retry_at=NULL, last_error=NULL, suspect=0, "
                "last_reviewed_at=?, updated_at=? WHERE root_id=?",
                (reviewed_fp, model, prompt_version, now, now, root_id),
            )
            self.connection.execute(
                "INSERT INTO reviews (run_id, root_id, model, task_id, category, confidence, "
                "result_json, verified, verify_errors, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (run_id, root_id, model, task_id, category, confidence,
                 json.dumps(result, ensure_ascii=False), 0 if errors else 1,
                 "; ".join(errors or []) or None, now),
            )

    def set_review_failed(self, root_id: int, error: str, *, attempts_delta: int = 1,
                          next_retry_at: str | None = None, reviewed: bool = False) -> None:
        thread = self.get_thread(root_id) or {}
        attempts = int(thread.get("attempts") or 0) + attempts_delta
        state = "failed" if attempts >= 3 else "pending"
        with self.connection:
            self.connection.execute(
                "UPDATE threads SET review_state=?, attempts=?, next_retry_at=?, last_error=?, "
                "updated_at=? WHERE root_id=?",
                (state, attempts, next_retry_at, error, utcnow(), root_id),
            )

    def record_run(self, **fields: Any) -> int:
        fields.setdefault("started_at", utcnow())
        fields.setdefault("finished_at", None)
        columns = list(fields)
        cursor = self.connection.execute(
            f"INSERT INTO runs ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [fields[name] for name in columns],
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def finish_run(self, run_id: int, **fields: Any) -> None:
        fields["finished_at"] = fields.get("finished_at") or utcnow()
        assignments = ",".join(f"{name}=?" for name in fields)
        self.connection.execute(
            f"UPDATE runs SET {assignments} WHERE id=?",
            [*fields.values(), run_id],
        )
        self.connection.commit()

    def meta_get(self, key: str, default: str | None = None) -> str | None:
        row = self.connection.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def meta_set(self, key: str, value: str) -> None:
        self.connection.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.connection.commit()

    def meta_incr(self, key: str, amount: int = 1) -> int:
        value = int(self.meta_get(key, "0") or "0") + amount
        self.meta_set(key, str(value))
        return value

    def latest_reviews(self) -> dict[int, dict[str, Any]]:
        import json

        rows = self.connection.execute(
            "SELECT r.root_id, r.result_json FROM reviews r "
            "JOIN (SELECT root_id, MAX(id) AS id FROM reviews GROUP BY root_id) latest "
            "ON r.id=latest.id"
        ).fetchall()
        result: dict[int, dict[str, Any]] = {}
        for row in rows:
            try:
                result[int(row["root_id"])] = json.loads(row["result_json"] or "{}")
            except (TypeError, ValueError):
                continue
        return result

    def retry_failed(self) -> int:
        cursor = self.connection.execute(
            "UPDATE threads SET review_state='pending', attempts=0, last_error=NULL, "
            "next_retry_at=NULL, updated_at=? WHERE review_state='failed'",
            (utcnow(),),
        )
        self.connection.commit()
        return int(cursor.rowcount)

    def release_stalled(self) -> int:
        cursor = self.connection.execute(
            "UPDATE threads SET state='open', review_state='pending', updated_at=? "
            "WHERE state='stalled'",
            (utcnow(),),
        )
        self.connection.commit()
        return int(cursor.rowcount)

    def mark_stalled(self) -> int:
        cursor = self.connection.execute(
            "UPDATE threads SET state='stalled', updated_at=? "
            "WHERE state IN ('open','backlog')",
            (utcnow(),),
        )
        self.connection.commit()
        return int(cursor.rowcount)

    def prune(self, retention_days: int) -> None:
        cutoff = datetime.now(timezone.utc).timestamp() - retention_days * 86400
        cutoff_iso = datetime.fromtimestamp(cutoff, timezone.utc).isoformat(timespec="seconds")
        with self.connection:
            self.connection.execute("DELETE FROM reviews WHERE created_at < ?", (cutoff_iso,))
            self.connection.execute("DELETE FROM runs WHERE started_at < ?", (cutoff_iso,))
