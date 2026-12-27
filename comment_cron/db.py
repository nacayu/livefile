"""Read-only access to the livefile hub database."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote


class LivefileDB:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        uri = f"file:{quote(str(self.path.resolve()))}?mode=ro"
        self.connection = sqlite3.connect(uri, uri=True, timeout=10)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA query_only=ON")
        self.connection.execute("PRAGMA busy_timeout=10000")
        self.connection.execute("BEGIN")

    def close(self) -> None:
        self.connection.close()

    def columns(self, table: str) -> set[str]:
        rows = self.connection.execute(f"PRAGMA table_info({table})").fetchall()
        return {str(row["name"]) for row in rows}

    def documents(self, active_only: bool = True) -> dict[str, dict[str, Any]]:
        query = "SELECT * FROM documents"
        if active_only:
            query += " WHERE lifecycle_state='active'"
        return {str(row["id"]): dict(row) for row in self.connection.execute(query)}

    def aliases(self) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for row in self.connection.execute("SELECT * FROM aliases ORDER BY alias"):
            result.setdefault(str(row["document_id"]), dict(row))
        return result

    def comments(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT id, document_id, parent_id, author, text, anchor, source_hash, "
            "created_at, deleted_at, kind FROM comments "
            "WHERE deleted_at IS NULL AND (kind IS NULL OR kind='comment') ORDER BY id"
        )
        return [dict(row) for row in rows]

    def attachments(self) -> dict[str, list[dict[str, Any]]]:
        try:
            rows = self.connection.execute(
                "SELECT document_id, filename, mime, size FROM comment_attachments "
                "WHERE deleted_at IS NULL ORDER BY created_at, id"
            ).fetchall()
        except sqlite3.OperationalError:
            return {}
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(str(row["document_id"]), []).append(dict(row))
        return grouped

    def requirement_pending(self) -> dict[str, int]:
        rows = self.connection.execute(
            "SELECT document_id, COUNT(*) AS count FROM comments "
            "WHERE deleted_at IS NULL AND kind='requirement_edit' AND status='pending' "
            "GROUP BY document_id"
        ).fetchall()
        return {str(row["document_id"]): int(row["count"]) for row in rows}

    def comment_status_anomalies(self) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) AS count FROM comments "
            "WHERE deleted_at IS NULL AND (kind IS NULL OR kind='comment') AND status IS NOT NULL"
        ).fetchone()
        return int(row["count"] if row else 0)
