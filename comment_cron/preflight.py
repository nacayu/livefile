"""Cheap preflight checks before a comment cron run."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .db import LivefileDB

REQUIRED_COLUMNS = {
    "documents": {"id", "path", "name", "doc_type", "type", "lifecycle_state"},
    "comments": {"id", "document_id", "parent_id", "author", "text", "anchor",
                 "source_hash", "created_at", "deleted_at", "kind", "status"},
    "aliases": {"alias", "document_id", "title", "project", "category"},
}


@dataclass
class PreflightResult:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    public_base: str = ""


def _mem_available_gb() -> float | None:
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / 1024 / 1024
    except OSError:
        return None
    return None


def check_resources(config, *, load1: float | None = None,
                    mem_gb: float | None = None, disk_gb: float | None = None) -> list[str]:
    reasons: list[str] = []
    load1 = os.getloadavg()[0] if load1 is None else load1
    mem_gb = _mem_available_gb() if mem_gb is None else mem_gb
    if disk_gb is None:
        state_dir = Path(config.state_dir)
        state_dir.mkdir(parents=True, exist_ok=True)
        disk_gb = shutil.disk_usage(state_dir).free / 1024 ** 3
    if load1 > float(config.max_load1):
        reasons.append(f"load1 {load1:.1f} > {config.max_load1}")
    if mem_gb is not None and mem_gb < float(config.min_available_mem_gb):
        reasons.append(f"MemAvailable {mem_gb:.1f}GB < {config.min_available_mem_gb}GB")
    if disk_gb < float(config.min_disk_gb):
        reasons.append(f"disk {disk_gb:.1f}GB < {config.min_disk_gb}GB")
    return reasons


def check_schema(db_path: str | Path) -> list[str]:
    reasons: list[str] = []
    try:
        db = LivefileDB(db_path)
    except Exception as exc:
        return [f"cannot open livefile DB: {exc}"]
    try:
        for table, required in REQUIRED_COLUMNS.items():
            columns = db.columns(table)
            if not columns:
                reasons.append(f"missing table: {table}")
                continue
            missing = required - columns
            if missing:
                reasons.append(f"{table} missing columns: {', '.join(sorted(missing))}")
    finally:
        db.close()
    return reasons


def audit_import(venv_python: str | Path, repo_root: str | Path) -> list[str]:
    python = Path(venv_python).expanduser()
    if not python.exists():
        return [f"livefile venv python not found: {python}"]
    script = r'''
import hashlib, json, os, sys, tempfile
opened = []
def hook(event, args):
    if event in ("open", "sqlite3.connect"):
        opened.append([event, str(args[0])[:300] if args else "", str(args[1])[:20] if len(args) > 1 else ""])
sys.addaudithook(hook)
repo = sys.argv[1]
sys.path.insert(0, repo)
import server, issue
fd, path = tempfile.mkstemp(suffix=".md")
os.write(fd, b"hello")
os.close(fd)
sha = server.source_hash(path)
doc_hash = server.document_hash({"path": path, "doc_type": "document"})
issue_hash = issue.definition_hash(path)
os.unlink(path)
print(json.dumps({"sha": sha, "doc": doc_hash, "issue": issue_hash,
                  "expected": hashlib.sha256(b"hello").hexdigest(),
                  "opened": opened[:2000]}))
'''
    try:
        result = subprocess.run([str(python), "-c", script, str(Path(repo_root).resolve())],
                                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"import audit failed: {exc}"]
    if result.returncode != 0:
        return [f"import audit failed: {(result.stderr or result.stdout)[:300]}"]
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return ["import audit returned invalid JSON"]
    reasons: list[str] = []
    if data.get("sha") != data.get("expected") or data.get("doc") != data.get("expected") \
            or data.get("issue") != data.get("expected"):
        reasons.append("hash test vectors do not match")
    hub_opened = any("hub.sqlite3" in entry[1] for entry in data.get("opened", []))
    if hub_opened:
        reasons.append("import opened hub.sqlite3")
    sqlite_writes = [entry for entry in data.get("opened", [])
                     if entry[0] == "sqlite3.connect" or
                     ("sqlite" in entry[1] and any(flag in entry[2] for flag in ("w", "a", "+")))]
    if sqlite_writes:
        reasons.append("import performed a SQLite write/open")
    return reasons


def resolve_public_base(config) -> str:
    if config.get("public_base"):
        return str(config.public_base).rstrip("/")
    try:
        result = subprocess.run([str(Path(config.lf_bin).expanduser()), "url"],
                                capture_output=True, text=True, timeout=10)
        value = (result.stdout or "").strip().splitlines()[-1]
        return value.rstrip("/") if value.startswith("http") else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def preflight(config, *, peer_client=None, check_import: bool = True) -> PreflightResult:
    reasons = check_resources(config)
    reasons += check_schema(config.livefile_db)
    if check_import:
        reasons += audit_import(config.livefile_venv, Path(__file__).resolve().parent.parent)
    details: dict[str, Any] = {}
    if peer_client is not None:
        ack_error = config.privacy_ack_error()
        if ack_error:
            reasons.append(ack_error)
        else:
            details["peer_ping"] = peer_client.ping()
            if not details["peer_ping"]:
                reasons.append("peer ping failed")
            else:
                running = peer_client.inbox_running()
                details["peer_running"] = running
                if running and config.get("peer_busy_policy") == "defer":
                    reasons.append(f"peer busy ({running} running tasks)")
    return PreflightResult(ok=not reasons, reasons=reasons, details=details,
                           public_base=resolve_public_base(config))
