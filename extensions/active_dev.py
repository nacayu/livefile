"""Thin livefile adapter for active-dev requirement review."""
from __future__ import annotations

import hmac
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from flask import abort, has_request_context, jsonify, request

_CORE_ENV = os.environ.get("ACTIVE_DEV_CORE_PATH", "").strip()
CORE_PATH = Path(_CORE_ENV).expanduser() if _CORE_ENV else None
if CORE_PATH is not None and CORE_PATH.is_dir() and str(CORE_PATH) not in sys.path:
    sys.path.insert(0, str(CORE_PATH))

try:
    import active_dev_core
except ImportError:  # extension is optional
    active_dev_core = None

SCHEMA = "active-dev/requirements/v1"
ACTIONS_HTML = (
    '<button id="active-dev-review-open" type="button" aria-haspopup="dialog" '
    'title="通过、退回或查看评审记录">需求评审</button>'
)


@dataclass
class ExtensionContext:
    actions_html: str
    body_html: str
    css: list[str]
    js: list[str]


def _document_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _prefixed(path: str) -> str:
    """Prefix a root-absolute asset URL with the mount prefix of the current request."""
    if not path.startswith("/") or not has_request_context():
        return path
    return (request.script_root or "") + path


def context_for(path: str) -> ExtensionContext | None:
    if active_dev_core is None:
        return None
    text = _document_text(path)
    if not text.startswith("---"):
        return None
    head = text.split("---", 2)
    if len(head) < 3 or "schema: active-dev/requirements/v1" not in head[1]:
        return None
    return ExtensionContext(
        actions_html=ACTIONS_HTML,
        body_html="",
        css=[_prefixed("/static/active-dev-review.css")],
        js=[_prefixed("/static/active-dev-review.js")],
    )


def _same_origin() -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return False
    parsed = urlsplit(origin)
    return parsed.scheme in ("http", "https") and parsed.netloc.lower() == request.host.lower()


def _document_path(db_path: str, document_id: str) -> str | None:
    try:
        with sqlite3.connect(str(db_path)) as db:
            row = db.execute("SELECT path, doc_type FROM documents WHERE id=?", (document_id,)).fetchone()
    except sqlite3.Error:
        return None
    if not row or row[1] != "issue":
        return None
    path = str(row[0])
    parts = Path(path).parts
    if not any(parts[index] == ".agents" and parts[index + 1] == "requirements"
               for index in range(len(parts) - 1)):
        return None
    return path


def _token_ok() -> bool:
    expected = os.environ.get("ACTIVE_DEV_REVIEW_TOKEN", "").strip()
    if not expected:
        return True
    provided = request.headers.get("X-Active-Dev-Token", "")
    return hmac.compare_digest(provided, expected)


def register(app, db_path: str) -> None:
    if active_dev_core is None:
        return

    @app.post("/api/active-dev/review/<document_id>")
    def active_dev_review(document_id):
        if not _same_origin() or not _token_ok():
            abort(403)
        path = _document_path(db_path, document_id)
        if not path:
            abort(404)
        payload = request.get_json(silent=True) or {}
        item_id = str(payload.get("item_id") or "").strip()
        action = str(payload.get("action") or "").strip().lower()
        reviewer = str(payload.get("reviewer") or "").strip()
        comment = str(payload.get("comment") or "").strip()
        proof = str(payload.get("proof") or "").strip()
        attachments = payload.get("attachments") or []
        if action not in ("approve", "reject", "discuss"):
            abort(400)
        if not item_id or not reviewer:
            abort(400)
        if not isinstance(attachments, list) or any(not isinstance(value, str) for value in attachments):
            abort(400)
        try:
            result = active_dev_core.append_review_event(
                path,
                item_id=item_id,
                action=action,
                actor=reviewer,
                comment=comment,
                proof=proof,
                attachments=attachments,
                ac_results=payload.get("ac_results") or [],
                lock_path=str(Path(db_path).expanduser().parent / "locks" / (document_id + ".lock")),
            )
        except active_dev_core.RequirementFileError as exc:
            abort(404, str(exc))
        except active_dev_core.ReviewError as exc:
            abort(409, str(exc))
        return jsonify(result)


def register_routes(app, db_path: str) -> None:
    register(app, db_path)
