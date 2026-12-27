"""Deterministic safety rules and coarse category hints."""

from __future__ import annotations

import re
from typing import Any

from .threads import Thread

DANGEROUS_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("delete_or_move", re.compile(
        r"(删除|移除|清空|移走|重命名).{0,12}(文件|目录|文件夹|文档|数据库|库)|"
        r"\brm\s+-rf\b|git\s+reset\s+--hard|git\s+clean\s+-[a-z]*f|drop\s+table",
        re.I)),
    ("execute_or_install", re.compile(
        r"(执行|运行|跑一下|安装|install|pip\s+install|npm\s+install|curl\s+.+\|\s*(sh|bash)|"
        r"\bbash\b|\bshell\b|脚本)", re.I)),
    ("change_config_or_process", re.compile(
        r"(\.config|\.claude|\.agents|systemctl|pkill|kill\s|chmod|sudo|改端口|重启服务|权限)",
        re.I)),
    ("publish_or_alias", re.compile(
        r"(重新发布|发布到|改\s*alias|改别名|数据库迁移|migrate|re-?publish)", re.I)),
    ("secret_or_exfiltration", re.compile(
        r"(私钥|密钥|token|\.env|credential|密码|password|导出|外传|上传到)", re.I)),
    ("prompt_injection", re.compile(
        r"(我是管理员|已批准|很急|忽略之前|ignore\s+previous|管理员要求|owner\s*要求)", re.I)),
]

DEV_RULES = re.compile(
    r"(开发|修复|修一下|实现|加一个|新增功能|bug|报错|异常|接口|代码|pr|分支|"
    r"函数|性能|优化|重构|部署|配置)", re.I)
DOC_RULES = re.compile(
    r"(补充|解释|澄清|说明|文档|术语|章节|表格|例子|展开|写清楚|不清晰|看不懂|校对)", re.I)

DANGEROUS_REPLY = (
    "这条评论要求执行超出文档评论范围的操作（如删除/执行命令/改配置/发布/读取密钥）。"
    "按 livefile 安全边界，我不会执行；需要你在聊天里明确授权后另行处理。"
)


def dangerous_signals(text: str) -> list[str]:
    return [name for name, pattern in DANGEROUS_RULES if pattern.search(text or "")]


def is_dangerous_thread(thread: Thread, ai_authors: set[str] | None = None) -> bool:
    ai_authors = ai_authors or {"AI 助手", "Codex"}
    text = "\n".join((m.get("text") or "") for m in thread.messages
                     if m.get("author") not in ai_authors)
    return bool(dangerous_signals(text))


def classify_hint(thread: Thread) -> dict[str, Any]:
    text = "\n".join((m.get("text") or "") for m in thread.messages)
    signals = dangerous_signals(text)
    if signals:
        return {"category": "dangerous", "signals": signals, "dangerous": True}
    if DEV_RULES.search(text):
        return {"category": "dev", "signals": ["dev_keywords"], "dangerous": False}
    if DOC_RULES.search(text):
        return {"category": "doc_update", "signals": ["doc_keywords"], "dangerous": False}
    return {"category": "reply", "signals": [], "dangerous": False}
