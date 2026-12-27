"""Parse and verify external review output. Peer output is untrusted advice."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ALLOWED_CATEGORIES = {"reply", "dev", "doc_update", "dangerous"}
COMPLETION_RE = re.compile(r"(已完成|已修改|已发布|已修复|已经改好|\bdone\b|\bfixed\b)", re.I)
HTML_RE = re.compile(r"<[^>]+>")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
URL_RE = re.compile(r"https?://\S+")


def sanitize_text(text: Any, *, max_chars: int | None = None) -> str:
    value = str(text or "")
    value = IMAGE_RE.sub("", value)
    value = LINK_RE.sub(r"\1", value)
    value = URL_RE.sub("[URL]", value)
    value = HTML_RE.sub("", value)
    if max_chars is not None:
        value = value[:max_chars]
    return value.strip()


def extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    if start < 0:
        raise ValueError("no JSON object found")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(raw)):
        char = raw[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(raw[start:index + 1])
    raise ValueError("unbalanced JSON object")


def verify_item(packet: dict[str, Any], review: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    item_id = str(review.get("item_id") or "")
    expected_id = str(packet.get("item_id") or "")
    if item_id != expected_id:
        errors.append(f"item_id mismatch: {item_id} != {expected_id}")

    category = str(review.get("category") or "")
    if category not in ALLOWED_CATEGORIES:
        errors.append(f"invalid category: {category}")
    local_hint = packet.get("local_hint") or {}
    if local_hint.get("category") == "dangerous" and category != "dangerous":
        errors.append("local dangerous cannot be downgraded")
        category = "dangerous"

    doc_action = review.get("doc_action") or {}
    if isinstance(doc_action, dict) and doc_action.get("path"):
        if str(doc_action["path"]) != str((packet.get("document") or {}).get("path")):
            errors.append("doc_action.path must equal the source document path")
            doc_action = {}
    if not isinstance(doc_action, dict):
        doc_action = {}

    dev_action = review.get("dev_action") or {}
    if not isinstance(dev_action, dict):
        dev_action = {}
    doc_path = Path(str((packet.get("document") or {}).get("path") or ""))
    for file_value in dev_action.get("files") or []:
        candidate = Path(str(file_value))
        if not candidate.is_absolute():
            candidate = doc_path.parent / candidate
        if not candidate.exists():
            errors.append(f"unverified file: {file_value}")

    reply = sanitize_text(review.get("reply_draft"), max_chars=10000)
    if COMPLETION_RE.search(reply):
        errors.append("reply_draft contains a completion claim")

    result = {
        "item_id": expected_id,
        "category": category,
        "confidence": max(0.0, min(1.0, float(review.get("confidence") or 0.0))),
        "one_line": sanitize_text(review.get("one_line"), max_chars=500),
        "reasoning": sanitize_text(review.get("reasoning"), max_chars=4000),
        "reply_draft": reply,
        "doc_action": {
            "path": sanitize_text(doc_action.get("path"), max_chars=1000),
            "section": sanitize_text(doc_action.get("section"), max_chars=500),
            "change_summary": sanitize_text(doc_action.get("change_summary"), max_chars=4000),
        } if doc_action else {},
        "dev_action": {
            "area": sanitize_text(dev_action.get("area"), max_chars=1000),
            "files": [sanitize_text(value, max_chars=1000) for value in (dev_action.get("files") or [])],
            "change_summary": sanitize_text(dev_action.get("change_summary"), max_chars=4000),
            "verification": sanitize_text(dev_action.get("verification"), max_chars=4000),
        } if dev_action else {},
        "risk_flags": [sanitize_text(value, max_chars=500) for value in (review.get("risk_flags") or [])],
        "open_questions": [sanitize_text(value, max_chars=500) for value in (review.get("open_questions") or [])],
        "verified": not errors,
        "verify_errors": errors,
    }
    return result, errors
