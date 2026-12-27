"""Human-readable comment status report."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Config
from .db import LivefileDB
from .threads import build_threads

COMPLETION_RE = re.compile(
    r"(已修复|已补充|已更新|已完成|已发布|已处理|已修改|已添加|已重排|已按|已把|"
    r"已为|已改|已整理|已扩充|已加入|已删除|已确认|已同步|已生成|已迁移|已合并|"
    r"已修正|已调整|已完善|已替换|已升级|已写入|已修订|已定位|已新增|已统一|已在|已补|补充第|补充说明)"
)


def _local_time(value: str | None) -> str:
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return str(value)[:16]


def _state_counts(state_path: str | Path | None) -> dict[str, int]:
    counts = {"muted": 0, "skipped": 0, "stalled": 0, "review_pending": 0, "review_failed": 0}
    if not state_path:
        return counts
    path = Path(state_path).expanduser()
    if not path.exists():
        return counts
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        for row in conn.execute("SELECT state, COUNT(*) AS n FROM threads GROUP BY state"):
            if row["state"] in counts:
                counts[row["state"]] = int(row["n"])
        counts["review_pending"] = int(conn.execute(
            "SELECT COUNT(*) AS n FROM threads WHERE review_state='pending' "
            "AND state IN ('open','backlog','stalled')").fetchone()["n"])
        counts["review_failed"] = int(conn.execute(
            "SELECT COUNT(*) AS n FROM threads WHERE review_state='failed'").fetchone()["n"])
        conn.close()
    except sqlite3.Error:
        return counts
    return counts


def collect_report(livefile_db: str | Path, ai_authors, noise_pattern: str,
                   state_path: str | Path | None = None) -> dict[str, Any]:
    ai = set(ai_authors)
    db = LivefileDB(livefile_db)
    try:
        comments = db.comments()
    finally:
        db.close()
    threads = build_threads(comments)
    totals = {
        "total": 0, "open": 0, "replied": 0, "completed": 0,
        "replied_unmarked": 0, "noise": 0, "ai_roots": 0,
        "comments_total": len(comments),
    }
    users: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "total": 0, "open": 0, "replied": 0, "completed": 0,
        "replied_unmarked": 0, "noise": 0, "last_request_at": "",
    })
    for thread in threads.values():
        root = thread.root
        author = str(root.get("author") or "")
        if author in ai:
            totals["ai_roots"] += 1
            continue
        totals["total"] += 1
        user = users[author]
        user["total"] += 1
        user["last_request_at"] = max(user["last_request_at"],
                                      str(root.get("created_at") or ""))
        last = thread.last
        if last.get("author") in ai:
            totals["replied"] += 1
            user["replied"] += 1
            if COMPLETION_RE.search(str(last.get("text") or "")):
                totals["completed"] += 1
                user["completed"] += 1
            else:
                totals["replied_unmarked"] += 1
                user["replied_unmarked"] += 1
        elif re.match(noise_pattern, str(last.get("text") or "").strip()):
            totals["noise"] += 1
            user["noise"] += 1
        else:
            totals["open"] += 1
            user["open"] += 1
    totals.update(_state_counts(state_path))
    per_user = sorted(users.items(),
                      key=lambda item: (-item[1]["total"], -item[1]["completed"], item[0]))
    return {"totals": totals,
            "users": [{"author": author, **values} for author, values in per_user]}


def _pct(value: int, total: int) -> str:
    return f"{value / total * 100:.1f}%" if total else "—"


def render_report_table(report: dict[str, Any]) -> str:
    totals = report.get("totals", {})
    total = int(totals.get("total") or 0)
    lines = [
        "## 评论状态总览",
        "",
        "| 状态 | 数量 | 占用户请求 |",
        "|:---|---:|---:|",
        f"| **用户请求总数** | **{total}** | **100.0%** |",
        f"| 未回复 | {totals.get('open', 0)} | {_pct(int(totals.get('open', 0)), total)} |",
        f"| 已回复（含已完成） | {totals.get('replied', 0)} | {_pct(int(totals.get('replied', 0)), total)} |",
        f"| 已完成 | {totals.get('completed', 0)} | {_pct(int(totals.get('completed', 0)), total)} |",
        f"| 仅回复未标记完成 | {totals.get('replied_unmarked', 0)} | "
        f"{_pct(int(totals.get('replied_unmarked', 0)), total)} |",
        f"| 噪声/忽略 | {totals.get('noise', 0)} | {_pct(int(totals.get('noise', 0)), total)} |",
        f"| AI 总结根评论（非用户请求） | {totals.get('ai_roots', 0)} | — |",
        f"| 评论总数（含回复） | {totals.get('comments_total', 0)} | — |",
        f"| 巡检待审 | {totals.get('review_pending', 0)} | — |",
        f"| 巡检失败 | {totals.get('review_failed', 0)} | — |",
        f"| 已屏蔽 / 已跳过 / 停滞 | {totals.get('muted', 0)} / "
        f"{totals.get('skipped', 0)} / {totals.get('stalled', 0)} | — |",
        "",
        "### 每个用户的请求量",
        "",
        "| 用户 | 总请求 | 未回复 | 已回复 | 已完成 | 仅回复 | 完成率 | 最近请求 |",
        "|:---|---:|---:|---:|---:|---:|---:|:---|",
    ]
    users = report.get("users") or []
    if not users:
        lines.append("| （无） | 0 | 0 | 0 | 0 | 0 | — | — |")
    for user in users:
        user_total = int(user.get("total") or 0)
        lines.append(
            f"| {user.get('author', '')} | {user_total} | {user.get('open', 0)} | "
            f"{user.get('replied', 0)} | {user.get('completed', 0)} | "
            f"{user.get('replied_unmarked', 0)} | "
            f"{_pct(int(user.get('completed', 0)), user_total)} | "
            f"{_local_time(user.get('last_request_at'))} |")
    lines += [
        "",
        "> 口径：用户请求 = 人类发的顶层评论；未回复 = 最后一条为人类；已回复 = 最后一条为 AI；"
        "已完成 = AI 回复含“已修复/已补充/已更新/已新增/已定位…”等完成标记；"
        "仅回复 = AI 已答但未被标记为完成（通常是纯问答或确认，不需要改文档）；"
        "噪声 = 收到/谢谢等。时间为本地时区。",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print livefile comment status report.")
    parser.add_argument("--config")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    config = Config.load(args.config)
    report = collect_report(config.livefile_db, config.ai_authors, config.noise_pattern,
                            config.path("state_dir") / "state.sqlite3")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_report_table(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
