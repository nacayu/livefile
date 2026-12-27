# 在 Livefile 里写数据图

读者想看趋势，选 `line-band.json`。比较同单位的几组数，选 `bar-errors.csv`。两者都能从 CSV 或 JSON 生成。排期和任务依赖用 Mermaid 的 `gantt-dependencies.mmd`。仓库里的 [取餐提醒试点](../../../examples/chart-workshop.md) 把三张图放在同一篇评审稿里，数据均为虚构。

## 从模板生成 Markdown

在 Livefile 仓库根目录运行下面的命令。前两条分别输出一个完整的 `lf-chart` 围栏。

```bash
$REPO/.venv/bin/python skills/livefile/scripts/chart.py render skills/livefile/assets/diagrams/charts/line-band.json
$REPO/.venv/bin/python skills/livefile/scripts/chart.py render skills/livefile/assets/diagrams/charts/bar-errors.csv \
  --type bar --title '第六周各店迟取率' --unit '%' --link review
$REPO/.venv/bin/python skills/livefile/scripts/chart.py check examples/chart-workshop.md
lf mermaid-check examples/chart-workshop.md
```

1. 复制模板，换成读者能核对的数据。说明来源、单位、分母和区间的含义。缺少区间就删去上下界。
2. 把输出放在结论附近。要跳到正文，在同一篇 Markdown 里写一次 `<h2 id="review">什么时候可以推广？</h2>`。没有目标时去掉 `link`。
3. 用 `check` 检查候选稿里的所有数据图。至少一张且结构均有效时退出 0，无图或校验失败时退出 2。单独核对链接和数据。含 Mermaid 的稿件还要跑 `lf mermaid-check`。

要把围栏写入新文件，可加 `--output figure.md`。脚本只接受 `.md`，拒绝覆盖已有文件。阅读器只读正文内的 JSON，**不跟踪外部 CSV 或 JSON**。数据更新后重新生成并替换相应围栏，复核正文数字。写回已登记的原稿前按 `SKILL.md` 第 2.1 节检查评论锚点。生成命令不会发布文档。

## 怎样填数据

- **CSV** 用 UTF-8 长表，表头为 `label,series,value,low,high` 或 `label,series,value`。每个标签与系列的组合恰好一行，标签和系列按首次出现排序。提供 `--type line` 或 `--type bar` 及 `--title`。可加 `--unit`、`--baseline` 和 `--link`。
- **JSON** 直接写完整规格。命令行不接受覆盖字段的选项。也可把规格直接写进 Markdown。

````markdown
```lf-chart
{"type":"line","title":"按时取餐率","unit":"%","baseline":90,
 "labels":["第5周","第6周"],
 "series":[{"name":"两次提醒","values":[91,92],"low":[89.1,90.2],"high":[92.6,93.5]}]}
```
````

| 字段 | 规则 |
|---|---|
| `type`、`title` | `line` 或 `bar`，标题最多 120 字符 |
| `labels`、`series` | 1 至 100 个标签，1 至 4 个系列。标签与系列 `name` 各限 40 字符 |
| 每个系列的 `values` | 必填。与标签按位置一一对应，用有限数字，绝对值不超过 1e12 |
| 可选 `low`、`high` | 同时提供与 `values` 等长的数组。每项满足 `low ≤ value ≤ high`。折线显示区间带，柱图显示误差棒 |
| 可选 `unit`、`baseline` | 单位最多 12 字符。基线画一条同单位参考线。表示 90% 时用数值 `90` 和单位 `%` |
| 可选 `link` | 同文档唯一的 HTML id，匹配 `[A-Za-z][A-Za-z0-9_-]{0,63}`，省略 `#` |

每图最多 64 KiB UTF-8 JSON。文本字段用非空单行。上例中 91% 的上下界为 89.1% 和 92.6%。填入区间端点，不能填误差幅度。阅读器不计算区间，也不推断置信水平。

## 在阅读器里验收

- 图没出现时，核对围栏语言和 `check` 报错的字段。数字不要带引号或单位。直接打开 CSV 或 JSON 只显示原始文本。
- 在 `/view` 中点击图例隐藏和恢复一个系列，确认另一张图不受影响。悬停、点按或用 Tab 聚焦读数，按 Esc 收起。放大图表后点「复原」。展开「查看数据表」核对上下界。点击「查看详情」检查固定标题。单独的 `/render` 用来检查静态图和表格。
- 甘特图用 `after` 表达依赖，用 `milestone` 标出评审日。时间轴至少要有 3 个可识别的刻度才会显示范围控件。放大后用「上一段」「下一段」切换时段，点「全程」恢复。在临时副本里改变一项关键任务的时长，检查里程碑随之移动。正文日期需要手动更新。

## 开发新图型

1. 在 `tests/test_data_charts.py` 先写有效和无效输入用例。在 `data_charts.py` 扩展 `parse` 与 `render`，同步 `skills/livefile/scripts/chart.py` 和 `assets/diagrams/catalog.yml`。沿用 `rich_markdown.py` 的 `lf-chart` 注册。即使禁用脚本，SVG 和数据表也要能读。
2. 文本和属性都转义。只允许已声明的字段和本页锚点。交互由阅读器外壳 `static/chart-ui.js` 提供，样式见 `static/reader.css` 与 `static/chart-ui.css`。正文里不加脚本。防止重复挂载，不改变 `body.textContent`，避免移动批注位置。
3. 用仓库环境运行下列测试。Node 找不到 `jsdom` 时，用 `JSDOM_MODULE` 指向已安装的模块。再用实际阅读器检查桌面和 390 px 窄屏、深色主题、键盘操作与评论定位。

```bash
$REPO/.venv/bin/python -m pytest tests/test_data_charts.py tests/test_chart_fences.py tests/test_diagram_templates.py
node --test tests/test_chart_ui.js
```
