# 两周发布计划

阅读器改版示例 · 2027 年 1 月 · 排期与试用数据均为虚构

**1 月 15 日评审，建议扩大试点。** 最后一轮试用中，100 次点击有 96 次到达正确章节，复查的 30 条批注全部保留。

## 哪项任务会推迟发布

目录搜索和选区批注同时开工。**批注开发多用一天，评审就会推迟到 1 月 16 日。** 搜索有一天余量，因为联调必须等两项开发都完成。

```mermaid
---
config:
  gantt:
    fontSize: 16
    sectionFontSize: 16
    barHeight: 32
    barGap: 9
    topPadding: 62
    leftPadding: 72
    rightPadding: 50
    gridLineStartPadding: 36
    topAxis: true
  themeCSS: |
    text,.sectionTitle,.taskText,.milestoneText{fill:var(--lf-text,#253852)}
    .section{fill:none}
    .grid .tick text{font-size:15px;fill:var(--lf-text,#394961)}
    .grid .tick text[dy="0em"]{transform:translateY(-8px)}
    .grid .tick line{stroke:var(--lf-border,#dce3ea)}
    .task{fill:var(--lf-accent-soft,#e0edff);stroke:var(--lf-accent,#7dabe4);stroke-width:1px}
    .task[class*=crit]{fill:var(--lf-warning-soft,#ffe1b9);stroke:var(--lf-warning,#db893a);stroke-width:2px}
    .task.milestone{fill:var(--lf-success,#118667);stroke:none}
    .sectionTitle{font-weight:600}
---
gantt
    accTitle: 两周试点排期与发布评审
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    tickInterval 1day
    todayMarker off
    section 准备
    定稿       :scope, 2027-01-04, 1d
    section 开发
    目录搜索   :search, after scope, 2d
    选区批注   :crit, notes, after scope, 3d
    section 验证
    自动联调   :integration, after search notes, 3d
    分组试用   :trial, after integration, 3d
    回归       :retest, after trial, 1d
    section 决策
    发布评审   :milestone, decision, after retest, 0d
```

图 1　按自然日排期，周末继续自动联调。菱形标出评审日期。手机上可以左右滑动图表，或点图放大。

??? note "怎样用一行改动模拟延期？"
    下载原文件，把 `notes, after scope, 3d` 里的 `3d` 改为 `4d`。联调依赖搜索和批注，后续试用、回归和评审也会跟着后移。正文中的日期是手写的，改排期后还要同步更新。

## 三轮试用有何变化

每天对同一组 100 个章节链接做一次检查。首轮有 22 次跳错位置，第三轮只剩 4 次。**第三轮首次达到 95 次成功的试点标准。**

```mermaid
---
config:
  xyChart:
    width: 780
    height: 369
    showDataLabel: true
    xAxis: {"labelFontSize": 23}
    yAxis: {"labelFontSize": 22}
  themeCSS: |
    .bar-plot-0 rect{fill:var(--lf-accent-soft,#cadff9);stroke:var(--lf-accent,#3869ca);stroke-width:1.5px;rx:6px}
    .bar-plot-0 rect:last-of-type{fill:var(--lf-success-soft,#d2f0e2);stroke:var(--lf-success,#008253)}
    .bar-plot-0 text{font-size:28px;font-weight:600}
    .label text,.bar-plot-0 text{fill:var(--lf-text,#273959)}
    .ticks path,.axis-line path,.axisl-line path{stroke:var(--lf-text-muted,#57708f)}
---
xychart-beta
    accTitle: 三轮试用的正确定位次数
    x-axis ["1 月 11 日", "1 月 12 日", "1 月 13 日"]
    y-axis 0 --> 100
    bar [78, 90, 96]
```

图 2　每 100 次点击中正确定位的次数。第三轮比首轮多成功 18 次。

??? note "展开核对试用记录"
    | 日期 | 正确定位 | 跳错位置 | 保留批注 |
    | --- | ---: | ---: | ---: |
    | 1 月 11 日 | 78 | 22 | 29 / 30 |
    | 1 月 12 日 | 90 | 10 | 30 / 30 |
    | 1 月 13 日 | 96 | 4 | 30 / 30 |

    点击检查和批注复查是两项独立测试。重复检查同一批链接可以比较改动效果，无法推断所有文档的成功率。

## 什么情况下暂停发布

先检查 30 条历史批注。只要丢失一条就暂停发布。全部保留后，再看 100 次点击中是否至少有 95 次到达正确章节。

```mermaid
flowchart LR
    accTitle: 试点范围的决策顺序
    A[回归结果] --> B{有批注丢失?}
    B -->|是| C[暂停发布]
    B -->|否| D{定位达标?}
    D -->|是| E[扩大试点]
    D -->|否| F[维持试点]
    classDef pass stroke:#239471,stroke-width:2px
    classDef stop stroke:#c95556,stroke-width:2px
    class E pass
    class C stop
```

图 3　按这套规则，前三轮的决定依次是暂停发布、维持试点、扩大试点。

> [!IMPORTANT]
> 扩大试点只增加下一组试用者。还要复现剩余 4 次跳转错误，再讨论是否向全员开放。

## 评审时可以试什么

- 在目录搜索「任务」，按 Enter 回到甘特图。
- 展开试用记录，对照柱状图检查数值。
- 选中「95 次」添加评论，讨论是否需要提高试点标准。
