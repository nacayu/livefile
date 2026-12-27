"""Configuration loading for comment_cron."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


DEFAULTS: dict[str, Any] = {
    "livefile_db": "~/.local/state/lan-document-delivery/hub.sqlite3",
    "state_dir": "~/.local/state/livefile-comment-cron",
    "digest_path": "~/livefile/cron_job/comments-digest.md",
    "digest_alias": "livefile/cron_job/comments-digest.md",
    "public_base": "",
    "livefile_venv": "~/livefile/.venv/bin/python",
    "peerctl": "~/peer/peerctl",
    "lf_bin": "~/.local/bin/lf",
    "ai_authors": ["AI 助手", "Codex"],
    "noise_pattern": r"^(收到|好的|好|谢谢|感谢|ok|OK|👍)[。.!！\s]*$",
    "bootstrap_days": 7,
    "max_items_per_run": 10,
    "initial_batch_size": 5,
    "max_peer_calls": 8,
    "max_peer_calls_per_day": 36,
    "per_call_timeout": 180,
    "run_budget_seconds": 1500,
    "lock_stale_seconds": 2100,
    "max_load1": 12.0,
    "min_available_mem_gb": 4.0,
    "min_disk_gb": 1.0,
    "max_consecutive_defers": 3,
    "stalled_after_hours": 24,
    "peer_rss_delta_limit_mb": 256,
    "rlimit_as_mb": 512,
    "peer_model": "review-model",
    "peer_busy_policy": "defer",
    "call_interval_seconds": 2,
    "max_item_chars": 12000,
    "max_prompt_chars": 400000,
    "max_thread_chars": 10000,
    "max_excerpt_chars": 2000,
    "excerpt_window_chars": 500,
    "max_heading_chars": 2000,
    "max_attachment_count": 10,
    "exclude_path_globs": [".env", "*secret*", "*credential*", "*token*"],
    "privacy_ack": None,
    "digest_raw_excerpt_ack": False,
    "digest_max_draft_chars": 2000,
    "retention_days": 90,
    "log_max_mb": 10,
    "log_backups": 5,
    "profile": False,
    "self_doc_globs": ["~/livefile/cron_job/*"],
    "prompt_version": "comment-cron-v1",
}

PATH_KEYS = ("livefile_db", "state_dir", "digest_path", "livefile_venv", "peerctl", "lf_bin")


class Config(dict):
    """Dict-like config with attribute access and path expansion."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def path(self, name: str) -> Path:
        return Path(self[name]).expanduser()

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        values = copy.deepcopy(DEFAULTS)
        if path:
            with open(Path(path).expanduser(), encoding="utf-8") as handle:
                extra = json.load(handle)
            if not isinstance(extra, dict):
                raise ValueError("config must be a JSON object")
            values.update(extra)
        for key in PATH_KEYS:
            values[key] = str(Path(values[key]).expanduser()) if values.get(key) else values[key]
        return cls(values)

    def validate(self) -> list[str]:
        errors: list[str] = []
        for key in ("max_items_per_run", "initial_batch_size", "max_peer_calls",
                    "max_peer_calls_per_day", "per_call_timeout", "run_budget_seconds",
                    "lock_stale_seconds", "max_item_chars", "max_prompt_chars"):
            if not isinstance(self.get(key), int) or self.get(key) <= 0:
                errors.append(f"{key} must be a positive integer")
        if not isinstance(self.get("ai_authors"), list) or not self.get("ai_authors"):
            errors.append("ai_authors must be a non-empty list")
        if not isinstance(self.get("exclude_path_globs"), list):
            errors.append("exclude_path_globs must be a list")
        return errors

    def privacy_ack_error(self) -> str | None:
        ack = self.get("privacy_ack")
        if not isinstance(ack, dict):
            return "privacy_ack is missing"
        expected = {
            "scope": "peer_upload",
            "destination": "external-review-service",
            "redaction": False,
            "secret_scan": False,
        }
        for key, value in expected.items():
            if ack.get(key) != value:
                return f"privacy_ack.{key} must be {value!r}"
        if not ack.get("decided_at"):
            return "privacy_ack.decided_at is missing"
        return None
