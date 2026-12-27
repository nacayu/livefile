"""active-dev review extension: button, token gate, append-only rounds."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from active_dev_core import append_review_event  # noqa: E402
except ImportError:  # optional external plugin
    pytest.skip("active_dev_core is not installed", allow_module_level=True)

import server  # noqa: E402

ORIGIN = {"Origin": "http://localhost", "Host": "localhost"}
ITEM = """---
schema: active-dev/requirements/v1
platform: demo
owner: tester
category: Demo
review_policy: user_approval
updated_at: 2026-11-10T00:00:00+08:00
---

# Demo

## DEMO-001 评审测试
<!-- ad:item {"id":"DEMO-001","status":"in_progress","priority":"P2"} -->
- 类型：修复
- 范围：审核界面
- 背景：测试。
- 目标：测试。
- 需求：
  - 测试。
- 开发内容：测试。
- 验收：
  - [x] AC1
- 注意：无。

**开发记录**
- 测试。

**测试结果**
- core 单测。

**审核**
- 未审核。
<!-- /ad:item -->
"""


def make_client(tmp_path):
    root = tmp_path / "work" / ".agents" / "requirements"
    root.mkdir(parents=True)
    source = root / "demo.md"
    source.write_text(ITEM, encoding="utf-8")
    db = tmp_path / "state" / "db.sqlite3"
    item = server.register(db, source, type_key="requirement")
    client = server.create_app(db, {"localhost"}).test_client()
    return client, source, item["id"]


def test_extension_button_rendered(tmp_path):
    client, _source, doc_id = make_client(tmp_path)
    html = client.get(f"/view/{doc_id}/demo.md", headers={"Host": "localhost"}).data.decode()
    assert "active-dev-review-open" in html
    assert "需求评审" in html


def test_review_reject_then_approve_appends_rounds(tmp_path, monkeypatch):
    monkeypatch.delenv("ACTIVE_DEV_REVIEW_TOKEN", raising=False)
    client, source, doc_id = make_client(tmp_path)
    append_review_event(source, item_id="DEMO-001", action="submit", actor="agent", proof="tests")

    rejected = client.post(
        f"/api/active-dev/review/{doc_id}",
        json={"item_id": "DEMO-001", "action": "reject", "reviewer": "u", "comment": "再改"},
        headers=ORIGIN,
    )
    assert rejected.status_code == 200, rejected.data
    assert rejected.json["status"] == "changes_requested"

    append_review_event(source, item_id="DEMO-001", action="submit", actor="agent", proof="tests2")
    approved = client.post(
        f"/api/active-dev/review/{doc_id}",
        json={"item_id": "DEMO-001", "action": "approve", "reviewer": "u", "proof": "截图 ok"},
        headers=ORIGIN,
    )
    assert approved.status_code == 200, approved.data
    assert approved.json["status"] == "done"
    text = source.read_text(encoding="utf-8")
    assert "### R1 用户退回" in text
    assert "### R2 用户通过" in text
    assert "最终证明：截图 ok" in text


def test_review_can_reopen_done_item(tmp_path, monkeypatch):
    monkeypatch.delenv("ACTIVE_DEV_REVIEW_TOKEN", raising=False)
    client, source, doc_id = make_client(tmp_path)
    append_review_event(source, item_id="DEMO-001", action="submit", actor="agent", proof="tests")
    approved = client.post(
        f"/api/active-dev/review/{doc_id}",
        json={"item_id": "DEMO-001", "action": "approve", "reviewer": "u", "proof": "ok"},
        headers=ORIGIN,
    )
    assert approved.status_code == 200, approved.data
    assert approved.json["status"] == "done"
    reopened = client.post(
        f"/api/active-dev/review/{doc_id}",
        json={"item_id": "DEMO-001", "action": "reject", "reviewer": "u", "comment": "上线后回归"},
        headers=ORIGIN,
    )
    assert reopened.status_code == 200, reopened.data
    assert reopened.json["status"] == "changes_requested"
    text = source.read_text(encoding="utf-8")
    assert "### R1 用户通过" in text
    assert "### R1 用户退回" in text


def test_review_token_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("ACTIVE_DEV_REVIEW_TOKEN", "secret")
    client, source, doc_id = make_client(tmp_path)
    append_review_event(source, item_id="DEMO-001", action="submit", actor="agent", proof="tests")
    body = {"item_id": "DEMO-001", "action": "approve", "reviewer": "u", "proof": "ok"}
    assert client.post(f"/api/active-dev/review/{doc_id}", json=body, headers=ORIGIN).status_code == 403
    headers = {**ORIGIN, "X-Active-Dev-Token": "secret"}
    assert client.post(f"/api/active-dev/review/{doc_id}", json=body, headers=headers).status_code == 200
