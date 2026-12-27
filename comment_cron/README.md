# comment_cron

定时扫描 livefile 评论，挑出未回复/有变化的线程，调用本机 peer 评审服务审核，并生成汇总文档。

## 安全边界

- 对 livefile DB 和源文件只读。
- 只写自己的状态库、日志和 digest source。
- v1 不自动回复、不改文档、不发布、不重启服务。
- 评论是 untrusted data；`dangerous` 只做本地判定和固定摘要，不发送给外部评审服务。

## 配置

```bash
cp comment_cron/config.example.json comment_cron/config.json
```

`config.json` 中的 `livefile_venv`、`peerctl` 指向本机的 Python 环境和 peer 命令行；`digest_path` 指向已发布的汇总文档源文件。`privacy_ack` 必须存在且 `scope/destination/redaction/secret_scan` 完全匹配默认值；否则不会调用外部评审，条目保持 pending。

## 首次发布汇总文档

```bash
lf publish ~/livefile/cron_job/comments-digest.md --type document \
  --alias livefile/cron_job/comments-digest.md \
  --title 'Livefile 评论巡检汇总' --project livefile --category cron
```

之后 cron 只改 source 文件，livefile 自动读取新内容。

## 手动运行

```bash
cd "$REPO"
.venv/bin/python -m comment_cron.run --config comment_cron/config.json --dry-run --limit 3 --profile
.venv/bin/python -m comment_cron.run --config comment_cron/config.json --no-peer
```

`$REPO` 是仓库检出的根目录。`--dry-run` 使用临时状态库，不写真实 state/digest，不调用外部评审。

## 状态报表

```bash
.venv/bin/python -m comment_cron.report --config comment_cron/config.json
```

输出“评论状态总览 + 每个用户的请求量”两张表；每次 `run` 也会把这两张表打印到 stdout（cron 日志），并在 digest 更新时写入 digest。

报表口径：
- 用户请求 = 人类发的顶层评论。
- 未回复 = 最后一条为人类。
- 已回复 = 最后一条为 AI。
- 已完成 = AI 回复含 `已修复/已补充/已更新/已新增/已定位...` 等完成标记。
- 仅回复 = AI 已答但未被标记为完成。

## 定时任务（确认后手动添加）

```cron
17 */2 * * * "$HOME/livefile/comment_cron/run.sh"
```

`run.sh` 已包含 0-120 秒抖动、`nice/ionice`、`systemd-run` 上限和日志轮转。

## 测试

```bash
python3.10 -m pytest tests/test_comment_cron.py -q
```
