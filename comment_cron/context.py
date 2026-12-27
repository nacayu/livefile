"""Build bounded context packets for one comment thread."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .safety import classify_hint

TEXT_EXT = {".md", ".markdown", ".html", ".htm", ".txt", ".log", ".json", ".jsonl",
            ".csv", ".tsv", ".py", ".yaml", ".yml", ".toml", ".ini", ".xml", ".sh"}
FULL_READ_LIMIT = 2 * 1024 * 1024
HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.M)


class ContextBuilder:
    def __init__(self, config, attachments: dict[str, list[dict[str, Any]]] | None = None,
                 public_base: str = ""):
        self.config = config
        self.attachments = attachments or {}
        self.public_base = public_base.rstrip("/")
        self._text_cache: dict[str, str] = {}

    def read_text(self, path: str) -> str:
        if path in self._text_cache:
            return self._text_cache[path]
        text = ""
        try:
            source = Path(path)
            if source.suffix.lower() in TEXT_EXT and source.stat().st_size <= FULL_READ_LIMIT:
                text = source.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        self._text_cache[path] = text
        return text

    def _view_url(self, document: dict[str, Any], alias: dict[str, Any] | None) -> str:
        if alias and alias.get("alias"):
            suffix = f"/view/{quote(str(alias['alias']))}"
        else:
            suffix = f"/view/{quote(str(document['id']))}/{quote(str(document.get('name') or ''))}"
        return f"{self.public_base}{suffix}" if self.public_base else suffix

    def _find_anchor(self, text: str, anchor: Any) -> dict[str, Any]:
        if not isinstance(anchor, dict) or not (anchor.get("exact") or "").strip():
            return {"exact": "", "prefix": "", "suffix": "", "status": "page_level",
                    "window_before": "", "window_after": ""}
        exact = str(anchor.get("exact"))
        prefix = str(anchor.get("prefix") or "")
        suffix = str(anchor.get("suffix") or "")
        window = int(self.config.excerpt_window_chars)
        pos = text.find(exact)
        if pos < 0:
            combined = prefix + exact + suffix
            pos = text.find(combined)
        if pos < 0:
            return {"exact": exact, "prefix": prefix, "suffix": suffix,
                    "status": "stale_missing", "window_before": "", "window_after": ""}
        return {
            "exact": exact, "prefix": prefix, "suffix": suffix, "status": "found",
            "window_before": text[max(0, pos - window):pos],
            "window_after": text[pos + len(exact):pos + len(exact) + window],
        }

    def _thread_payload(self, thread) -> list[dict[str, Any]]:
        payload: list[dict[str, Any]] = []
        remaining = int(self.config.max_thread_chars)
        for message in thread.messages:
            text = str(message.get("text") or "")
            if remaining <= 0:
                break
            if len(text) > remaining:
                text = text[:remaining] + "…"
            remaining -= len(text)
            payload.append({
                "id": message.get("id"),
                "author": message.get("author"),
                "created_at": message.get("created_at"),
                "text": text,
            })
        return payload

    def _fit(self, packet: dict[str, Any]) -> dict[str, Any]:
        limit = int(self.config.max_item_chars)
        if len(json.dumps(packet, ensure_ascii=False)) <= limit:
            return packet
        excerpt = packet["doc_context"].get("excerpt", "")
        while excerpt and len(json.dumps(packet, ensure_ascii=False)) > limit:
            excerpt = excerpt[:max(0, len(excerpt) // 2)]
            packet["doc_context"]["excerpt"] = excerpt
        for message in reversed(packet["thread"]):
            if len(json.dumps(packet, ensure_ascii=False)) <= limit:
                break
            text = message.get("text", "")
            message["text"] = text[:max(0, len(text) // 2)]
        return packet

    def build(self, item, local_hint: dict[str, Any] | None = None) -> dict[str, Any]:
        document = item.document
        alias = item.alias
        text = self.read_text(document.get("path", ""))
        root = item.thread.root
        try:
            anchor_payload = json.loads(root["anchor"]) if root.get("anchor") else None
        except (TypeError, ValueError):
            anchor_payload = None
        anchor = self._find_anchor(text, anchor_payload)
        if anchor["status"] == "found":
            pos = text.find(anchor["exact"])
            excerpt = text[max(0, pos - int(self.config.excerpt_window_chars)):
                           pos + len(anchor["exact"]) + int(self.config.excerpt_window_chars)]
        elif anchor["status"] == "stale_missing":
            excerpt = text[:int(self.config.max_excerpt_chars)]
        else:
            excerpt = text[:int(self.config.max_excerpt_chars)]
        headings = [h.strip() for h in HEADING_RE.findall(text)][:40]
        headings_text = "\n".join(headings)[:int(self.config.max_heading_chars)]
        stale = (root.get("source_hash") not in (None, item.doc_hash)
                 and item.doc_hash not in ("unhashed", "skipped", "missing"))
        attachments = [
            {"filename": att.get("filename"), "mime": att.get("mime"), "size": att.get("size")}
            for att in self.attachments.get(item.document_id, [])[:int(self.config.max_attachment_count)]
        ]
        packet = {
            "item_id": f"C{item.root_id}",
            "document": {
                "id": item.document_id,
                "title": (alias or {}).get("title") or document.get("name") or "",
                "alias": (alias or {}).get("alias") or "",
                "view_url": self._view_url(document, alias),
                "path": document.get("path") or "",
                "doc_type": document.get("doc_type") or document.get("type") or "document",
                "extension": Path(document.get("path") or "").suffix.lower(),
            },
            "thread": self._thread_payload(item.thread),
            "anchor": anchor,
            "doc_context": {
                "headings": headings_text,
                "excerpt": excerpt[:int(self.config.max_excerpt_chars)],
                "doc_hash": item.doc_hash,
                "hash_mode": item.doc_hash_mode,
                "stale": stale,
            },
            "attachments": attachments,
            "local_hint": local_hint or classify_hint(item.thread),
        }
        return self._fit(packet)
