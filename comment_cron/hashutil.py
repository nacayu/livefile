"""Document hashes, reusing livefile's own implementations."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from typing import Any

FULL_HASH_LIMIT = 2 * 1024 * 1024


def stat_hash(path: str | Path) -> str:
    stat = os.stat(path)
    return hashlib.sha256(f"{stat.st_mtime_ns}:{stat.st_size}".encode("utf-8")).hexdigest()


class HashProvider:
    """Lazy import of livefile's hash functions.

    Importing server is safe (no app creation, no DB migration), but it is
    deferred so unit tests can inject a fake provider.
    """

    def __init__(self, repo_root: str | Path | None = None):
        self.repo_root = Path(repo_root or Path(__file__).resolve().parent.parent)
        self._server = None
        self._issue = None

    def _load(self):
        if self._server is None:
            root = str(self.repo_root)
            if root not in sys.path:
                sys.path.insert(0, root)
            import issue  # noqa: F401
            import server  # noqa: F401

            self._server, self._issue = server, issue
        return self._server, self._issue

    def document_hash(self, doc: dict[str, Any]) -> tuple[str, str]:
        path = Path(doc["path"])
        stat = path.stat()
        if stat.st_size > FULL_HASH_LIMIT:
            return stat_hash(path), "stat"
        server, _ = self._load()
        if doc.get("doc_type") == "issue" and path.suffix.lower() in (".md", ".markdown"):
            return server.document_hash(dict(doc)), "definition"
        return server.document_hash(dict(doc)), "sha256"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
