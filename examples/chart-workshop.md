# 要不要给所有门店加一次取餐提醒？

**先在河畔店复测。** 第六周，两次提醒组有 92% 的订单按时取走。三家店里，河畔店仍有 18% 的订单迟取，超过了 10% 的上限。

> 本例用虚构的门店、订单和排期演示如何评审一次试点。

## 哪一周达到了 90% 的目标？

顾客在出餐时收到提醒。两次提醒组的顾客如果五分钟后还没取餐，会再收到一条消息。十分钟内取走算按时，每周每组抽查 1,000 单。

```lf-chart
{
  "type": "line",
  "title": "出餐后十分钟内的取餐率",
  "unit": "%",
  "baseline": 90,
  "link": "review",
  "labels": ["第1周", "第2周", "第3周", "第4周", "第5周", "第6周"],
  "series": [
    {
      "name": "两次提醒",
      "values": [82, 85, 88, 89, 91, 92],
      "low": [79.5, 82.7, 85.8, 86.9, 89.1, 90.2],
      "high": [84.3, 87.1, 89.9, 90.8, 92.6, 93.5]
    },
    {
      "name": "一次提醒",
      "values": [84, 83, 85, 84, 86, 88],
      "low": [81.6, 80.5, 82.7, 81.6, 83.7, 85.8],
      "high": [86.1, 85.2, 87.1, 86.1, 88, 89.9]
    }
  ]
}
```

第五周，两次提醒组的按时取餐率首次超过基线，达到 91%。第六周升至 92%，比一次提醒组高 4 个百分点。

点图例隐藏「一次提醒」，再点第五周的数据点。阴影带的下界是 89.1%，仍低于目标。评审按当周实际比例判断是否达标。点图下的「查看详情」可跳到推广条件。

## 哪家店的顾客最容易迟取？

把第六周的订单按门店拆开看。这张图只看迟取，**柱子越低越好**。东门店的两组相差 6 个百分点，河畔店只差 2 个百分点。

```lf-chart
{
  "type": "bar",
  "title": "第六周各店迟取率",
  "unit": "%",
  "link": "review",
  "labels": ["东门", "南街", "河畔"],
  "series": [
    {
      "name": "两次提醒",
      "values": [4, 8, 18],
      "low": [2.6, 5.4, 13.3],
      "high": [6.1, 11.6, 23.9]
    },
    {
      "name": "一次提醒",
      "values": [10, 10, 20],
      "low": [7.7, 7.1, 15],
      "high": [12.9, 13.9, 26.1]
    }
  ]
}
```

折线的阴影带和柱顶的误差棒都表示各组比例的 95% Wilson 置信区间。河畔店每组只抽查了 200 单，区间较宽。仅凭这两根柱子，无法判断差异是否由第二次提醒造成。

??? note "用迟取单数核对第六周的 92%"
    | 门店 | 每组抽查 | 两次提醒组迟取 | 一次提醒组迟取 |
    | --- | ---: | ---: | ---: |
    | 东门 | 500 | 20 | 50 |
    | 南街 | 300 | 24 | 30 |
    | 河畔 | 200 | 36 | 40 |
    | 合计 | 1,000 | 80 | 120 |

    两次提醒组有 1,000 单，其中 80 单迟取，按时取走的 920 单占 92%。三家店抽查的单数不同，不能直接平均三根柱子的高度。

<h2 id="review">什么时候可以推广？</h2>

两次提醒组要同时满足两项要求。全体门店的按时取餐率连续两周达到 90%，且最后一周每家店的迟取率都不超过 10%。目前只有河畔店没过第二项。

**核对出餐记录，同时到店观察顾客找餐架要多久。** 河畔店每 200 单最多允许 20 单迟取。第六周有 36 单，需要减少 16 单。

## 什么时候能拿到复测结果？

按自然日排期，周末照常营业。核对记录与现场走查同时开始，两项都完成后再调整指引。放大甘特图并切换到后一段，可以查看复测和评审日期。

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
    accTitle: 河畔店复测排期与推广评审
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    tickInterval 1day
    todayMarker off
    section 准备
    选取样本   :sample, 2027-02-15, 1d
    section 排查
    核对记录   :logs, after sample, 2d
    现场走查   :crit, walk, after sample, 3d
    section 复测
    调整指引   :signs, after logs walk, 1d
    分组复测   :trial, after signs, 7d
    section 决策
    推广评审   :milestone, decision, after trial, 0d
```

**2 月 27 日评审。** 现场走查比核对记录多用一天。如果走查再多用一天，评审就要推迟到 2 月 28 日。
