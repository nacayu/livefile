"""Thread model and fingerprints. Pure functions, no I/O."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass
class Thread:
    root_id: int
    document_id: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    message_set_hash: str = ""

    @property
    def root(self) -> dict[str, Any]:
        return self.messages[0]

    @property
    def last(self) -> dict[str, Any]:
        return self.messages[-1]

    @property
    def last_message_id(self) -> int:
        return int(self.last["id"])

    @property
    def last_message_at(self) -> str:
        return self.last.get("created_at") or ""

    @property
    def root_created_at(self) -> str:
        return self.root.get("created_at") or ""


def _sha(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_threads(comments: Iterable[dict[str, Any]]) -> dict[int, Thread]:
    items = list(comments)
    roots = {int(c["id"]): c for c in items if c.get("parent_id") is None}
    replies: dict[int, list[dict[str, Any]]] = {}
    for comment in items:
        parent = comment.get("parent_id")
        if parent is None:
            continue
        parent_id = int(parent)
        if parent_id in roots:
            replies.setdefault(parent_id, []).append(comment)
    threads: dict[int, Thread] = {}
    for root_id, root in roots.items():
        messages = [root, *replies.get(root_id, [])]
        messages.sort(key=lambda item: int(item["id"]))
        message_hash = _sha(sorted(int(item["id"]) for item in messages))
        threads[root_id] = Thread(root_id=root_id, document_id=str(root["document_id"]),
                                  messages=messages, message_set_hash=message_hash)
    return threads


def classify_state(thread: Thread, ai_authors: set[str], noise_pattern: str) -> str:
    authors = [m.get("author", "") for m in thread.messages]
    if all(author in ai_authors for author in authors):
        return "closed"
    if thread.last.get("author") in ai_authors:
        return "closed"
    if re.match(noise_pattern, (thread.last.get("text") or "").strip()):
        return "noise"
    return "open"


def fingerprint(thread: Thread, *, doc_hash: str, doc_hash_mode: str,
                prompt_version: str, model: str, ai_authors: Iterable[str]) -> str:
    return _sha({
        "root_id": thread.root_id,
        "last_message_id": thread.last_message_id,
        "last_message_at": thread.last_message_at,
        "message_set_hash": thread.message_set_hash,
        "doc_hash": doc_hash,
        "doc_hash_mode": doc_hash_mode,
        "prompt_version": prompt_version,
        "model": model,
        "ai_authors": sorted(ai_authors),
    })


def mute_fingerprint(thread: Thread, doc_hash: str) -> str:
    return _sha({
        "root_id": thread.root_id,
        "message_set_hash": thread.message_set_hash,
        "doc_hash": doc_hash,
    })


def _match_any(value: str, patterns: Iterable[str]) -> bool:
    return any(fnmatch.fnmatch(value, pattern) for pattern in patterns)


def path_is_excluded(path: str, globs: Iterable[str]) -> bool:
    if not path:
        return False
    patterns = [str(Path(pattern).expanduser()) for pattern in globs]
    if not patterns:
        return False
    candidate = Path(path).expanduser()
    names = {candidate.name, str(candidate), str(candidate.resolve())}
    return any(_match_any(name, patterns) for name in names)


def load_muted(path: str | Path) -> tuple[list[dict[str, Any]], str | None]:
    import json

    file = Path(path).expanduser()
    if not file.exists():
        return [], None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        threads = data.get("threads") if isinstance(data, dict) else None
        if not isinstance(threads, list):
            return [], "muted.json: threads must be a list"
        return [item for item in threads if isinstance(item, dict)], None
    except (OSError, ValueError) as exc:
        return [], f"muted.json: {exc}"


def muted_entry_for(entries: list[dict[str, Any]], thread: Thread, doc_hash: str,
                    now: datetime | None = None) -> dict[str, Any] | None:
    expected = mute_fingerprint(thread, doc_hash)
    now = now or datetime.now(timezone.utc)
    for entry in entries:
        try:
            if int(entry.get("root_id")) != thread.root_id:
                continue
        except (TypeError, ValueError):
            continue
        if entry.get("mute_fp") != expected:
            continue
        until = entry.get("until")
        if until:
            try:
                parsed = datetime.fromisoformat(str(until).replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                if parsed < now:
                    continue
            except ValueError:
                return None
        return entry
    return None


def group_comments_by_document(comments: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for comment in comments:
        grouped.setdefault(str(comment["document_id"]), []).append(comment)
    return grouped
