"""Scan livefile threads and update the durable state."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .db import LivefileDB
from .hashutil import HashProvider
from .state import StateStore, utcnow
from .threads import (Thread, build_threads, classify_state, fingerprint,
                      group_comments_by_document, load_muted, muted_entry_for,
                      path_is_excluded)


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


@dataclass
class ScanItem:
    root_id: int
    document_id: str
    thread: Thread
    document: dict[str, Any]
    alias: dict[str, Any] | None
    state: str
    review_state: str
    seen_fp: str
    reviewed_fp: str | None
    doc_hash: str
    doc_hash_mode: str
    first_seen_at: str
    last_reviewed_at: str | None
    attempts: int
    dangerous: bool = False
    changed: bool = False
    new: bool = False


@dataclass
class ScanResult:
    now: datetime
    documents: dict[str, dict[str, Any]]
    aliases: dict[str, dict[str, Any]]
    items: list[ScanItem]
    attachments: dict[str, list[dict[str, Any]]]
    pending_edits: dict[str, int]
    counts: dict[str, int] = field(default_factory=dict)
    muted_error: str | None = None
    status_anomalies: int = 0
    missing_docs: int = 0
    self_doc_unresolved: bool = False

    def queue(self, limit: int) -> list[ScanItem]:
        candidates = [item for item in self.items
                      if item.state in ("open", "backlog")
                      and item.review_state in ("pending", "unreviewed")
                      and item.seen_fp != item.reviewed_fp]
        candidates.sort(key=lambda item: (
            0 if item.dangerous else 1,
            0 if item.state == "open" else 1,
            -(item.thread.last_message_id if item.state == "open" else 0),
            item.first_seen_at,
        ))
        return candidates[:limit]


class Scanner:
    def __init__(self, config, store: StateStore, hash_provider: HashProvider | None = None,
                 dangerous_check: Callable[[Thread], bool] | None = None,
                 now: datetime | None = None):
        self.config = config
        self.store = store
        self.hash_provider = hash_provider or HashProvider()
        self.dangerous_check = dangerous_check or (lambda thread: False)
        self.now = now or datetime.now(timezone.utc)

    def _resolve_self_docs(self, documents, aliases) -> tuple[set[str], bool]:
        ids: set[str] = set()
        digest_path = self.config.path("digest_path")
        try:
            digest_real = digest_path.resolve()
        except OSError:
            digest_real = digest_path
        for document_id, alias in aliases.items():
            if alias.get("alias") == self.config.digest_alias:
                ids.add(document_id)
        for document_id, document in documents.items():
            try:
                if Path(document.get("path", "")).resolve() == digest_real:
                    ids.add(document_id)
            except OSError:
                continue
        return ids, not ids

    def scan(self) -> ScanResult:
        db = LivefileDB(self.config.livefile_db)
        try:
            documents = db.documents(active_only=True)
            aliases = db.aliases()
            comments = db.comments()
            attachments = db.attachments()
            pending_edits = db.requirement_pending()
            status_anomalies = db.comment_status_anomalies()
        finally:
            db.close()

        grouped = group_comments_by_document(comments)
        muted_entries, muted_error = load_muted(self.config.path("state_dir") / "muted.json")
        ai_authors = set(self.config.ai_authors)
        cutoff = self.now - timedelta(days=int(self.config.bootstrap_days))
        items: list[ScanItem] = []
        missing_doc_ids: set[str] = set()
        self_doc_ids, self_doc_unresolved = self._resolve_self_docs(documents, aliases)

        for document_id, document in documents.items():
            doc_comments = grouped.get(document_id, [])
            if not doc_comments:
                continue
            is_self = document_id in self_doc_ids
            self_glob_match = path_is_excluded(document.get("path", ""), self.config.self_doc_globs) \
                or "comments-digest" in str(document.get("name") or "")
            fail_closed_self = self_doc_unresolved and self_glob_match
            excluded = path_is_excluded(document.get("path", ""), self.config.exclude_path_globs) \
                or fail_closed_self
            alias = aliases.get(document_id)
            hash_cache: tuple[str, str] | None = None

            def doc_hash() -> tuple[str, str]:
                nonlocal hash_cache
                if hash_cache is None:
                    if fail_closed_self:
                        hash_cache = ("self", "self")
                    elif excluded:
                        hash_cache = ("skipped", "skipped")
                    else:
                        try:
                            hash_cache = self.hash_provider.document_hash(document)
                        except OSError:
                            hash_cache = ("missing", "missing")
                    if is_self:
                        hash_cache = ("self", "self")
                return hash_cache

            for thread in build_threads(doc_comments).values():
                existing = self.store.get_thread(thread.root_id)
                base = classify_state(thread, ai_authors, self.config.noise_pattern)
                dangerous = self.dangerous_check(thread)
                attempts = int((existing or {}).get("attempts") or 0)
                closed_reason = None

                if excluded:
                    state = "skipped"
                    review_state = "pending"
                    doc_value, mode = "skipped", "skipped"
                    fp = fingerprint(thread, doc_hash=doc_value, doc_hash_mode=mode,
                                     prompt_version=self.config.prompt_version,
                                     model=self.config.peer_model, ai_authors=ai_authors)
                    changed = existing is None or existing.get("seen_fp") != fp
                elif base in ("closed", "noise"):
                    state = base
                    review_state = "pending"
                    doc_value = (existing or {}).get("doc_hash") or "unhashed"
                    mode = (existing or {}).get("doc_hash_mode") or "unhashed"
                    fp = fingerprint(thread, doc_hash=doc_value, doc_hash_mode=mode,
                                     prompt_version=self.config.prompt_version,
                                     model=self.config.peer_model, ai_authors=ai_authors)
                    changed = existing is None or existing.get("seen_fp") != fp
                else:
                    doc_value, mode = doc_hash()
                    if mode == "missing":
                        missing_doc_ids.add(document_id)
                        state = "skipped"
                        review_state = "pending"
                        closed_reason = "missing source"
                        fp = fingerprint(thread, doc_hash=doc_value, doc_hash_mode=mode,
                                         prompt_version=self.config.prompt_version,
                                         model=self.config.peer_model, ai_authors=ai_authors)
                        changed = existing is None or existing.get("seen_fp") != fp
                    else:
                        muted = muted_entry_for(muted_entries, thread, doc_value, self.now)
                        if muted and not dangerous:
                            state = "muted"
                        elif existing and existing.get("state") == "stalled" \
                                and existing.get("last_message_id") == thread.last_message_id \
                                and not dangerous:
                            state = "stalled"
                        elif existing and existing.get("state") == "backlog" \
                                and existing.get("last_message_id") == thread.last_message_id:
                            state = "backlog"
                        elif existing is None and (parse_iso(thread.last_message_at) or self.now) < cutoff:
                            state = "backlog"
                        else:
                            state = "open"
                        fp = fingerprint(thread, doc_hash=doc_value, doc_hash_mode=mode,
                                         prompt_version=self.config.prompt_version,
                                         model=self.config.peer_model, ai_authors=ai_authors)
                        changed = existing is None or existing.get("seen_fp") != fp
                        if state in ("muted", "stalled"):
                            review_state = "pending"
                        elif existing and not changed:
                            review_state = existing.get("review_state", "pending")
                        else:
                            review_state = "pending"
                        if changed:
                            attempts = 0

                first_seen = (existing or {}).get("first_seen_at") or utcnow()
                reviewed_fp = (existing or {}).get("reviewed_fp")
                if changed:
                    reviewed_fp = None
                    attempts = 0
                row = self.store.upsert_thread(
                    thread.root_id, document_id=document_id, state=state,
                    review_state=review_state, last_message_id=thread.last_message_id,
                    last_message_at=thread.last_message_at,
                    message_set_hash=thread.message_set_hash, doc_hash=doc_value,
                    doc_hash_mode=mode, seen_fp=fp, reviewed_fp=reviewed_fp,
                    prompt_version=self.config.prompt_version, model=self.config.peer_model,
                    attempts=attempts,
                    next_retry_at=None if changed else (existing or {}).get("next_retry_at"),
                    last_error=None if changed else (existing or {}).get("last_error"),
                    suspect=int((existing or {}).get("suspect") or 0),
                    first_seen_at=first_seen,
                    last_reviewed_at=(existing or {}).get("last_reviewed_at"),
                    closed_reason=closed_reason,
                )
                items.append(ScanItem(
                    root_id=thread.root_id, document_id=document_id, thread=thread,
                    document=document, alias=alias, state=state,
                    review_state=row["review_state"], seen_fp=fp,
                    reviewed_fp=row.get("reviewed_fp"), doc_hash=doc_value,
                    doc_hash_mode=mode, first_seen_at=first_seen,
                    last_reviewed_at=row.get("last_reviewed_at"),
                    attempts=int(row.get("attempts") or 0), dangerous=dangerous,
                    changed=changed, new=existing is None,
                ))

        counts = {
            "open": sum(1 for i in items if i.state == "open"),
            "backlog": sum(1 for i in items if i.state == "backlog"),
            "muted": sum(1 for i in items if i.state == "muted"),
            "skipped": sum(1 for i in items if i.state == "skipped"),
            "closed": sum(1 for i in items if i.state == "closed"),
            "noise": sum(1 for i in items if i.state == "noise"),
            "stalled": sum(1 for i in items if i.state == "stalled"),
            "scanned_docs": len(documents),
            "comments": len(comments),
        }
        return ScanResult(now=self.now, documents=documents, aliases=aliases, items=items,
                          attachments=attachments, pending_edits=pending_edits,
                          counts=counts, muted_error=muted_error,
                          status_anomalies=status_anomalies,
                          missing_docs=len(missing_doc_ids),
                          self_doc_unresolved=self_doc_unresolved)
