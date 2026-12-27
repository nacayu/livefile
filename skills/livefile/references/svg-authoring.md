# SVG authoring and HTML review contract

## Choose the right level of abstraction

- For `architecture`, `learning-loop`, and `tensor-lineage`, write a YAML
  description and use `scripts/diagram_templates.py`. Do not hand-edit its
  generated coordinates.
- For the other catalog templates, copy the original SVG from
  `assets/diagrams/svg/` into the authorized source document. Preserve the
  shared styles and replace content deliberately.
- Do not use the live gallery HTML as a database or generated asset. It is a
  visual reference and a published source document.

## Input contracts

### architecture

```yaml
template: architecture
title: 文档生成与交付
description: 一句话说明系统关系。
caption: 怎样读这张图。
limitation: 这张图不能证明什么。
evidence: design  # design | measured | illustrative
planes:
  - name: 内容层
    nodes:
      - id: intent
        label: 读者目标
        detail: 可选的短副标题
        kind: input  # normal | input | gate | success | warning | store
  - name: 交付层
    nodes:
      - id: publish
        label: 发布
        kind: success
edges:
  - from: intent
    to: publish
    style: dashed  # solid | dashed | dotted
    label: 可选短标签
```

Two to four planes, one to four nodes per plane, at most twelve total nodes.
Node IDs are unique across all planes. An edge must reference declared nodes.

### learning-loop

```yaml
template: learning-loop
title: 从反馈到文档修订
stages:
  - {id: draft, label: 起草文档, kind: input}
  - {id: render, label: 生成预览}
  - {id: review, label: 圈选与评审, kind: gate}
  - {id: revise, label: 修改与复验, kind: success}
feedback:
  from: revise
  to: draft
  label: 锚点通过后保留评论进入下一轮
```

Four or five stages and one feedback edge. `description`, `caption`,
`limitation`, and `evidence` follow the common fields above.

### tensor-lineage

```yaml
template: tensor-lineage
title: 节点采样中的形状谱系
description: 形状、mask 与标签必须同步变化。
evidence: illustrative
dimensions: [样本轴, 掩码, 标签]
stages:
  - id: input
    label: 节点选择
    operation: 读取一条记录
    dimensions[0]: B
    dimensions[1]: 有效节点
    dimensions[2]: 当前节点答案
  - id: rollout
    label: 多次生成
    operation: 同节点展开
    dimensions[0]: B × G
    dimensions[1]: 决策 token
    dimensions[2]: 逐条预测
  - id: update
    label: 策略更新
    operation: 合并批次
    dimensions[0]: 批次求和
    dimensions[1]: 全局分母
    dimensions[2]: 不进入参数形状
```

Three to five stages and two to four named dimensions. Every stage supplies
`dimensions[0]` through the corresponding last key. The labels are semantic
names, not fabricated measured dimensions.

## Geometry and style contract

Generated figures use a 1200-unit viewBox. Height is content-specific and never
clipped. Text uses SVG `text`/`tspan`; long labels fail validation instead of
being silently truncated. Nodes, edges, titles, descriptions and IDs are escaped
and validated before output.

The figure carries a local horizontal-scroll region with `role="region"`,
`tabindex="0"` and an accessible label. The default 1200px intrinsic width keeps
SVG labels legible in the ordinary article column. It does not widen the page.
Do not add `max-height`, `overflow:hidden`, or an outer fixed-height crop.

Generated styles use reader `--lf-*` tokens with light fallbacks. Keep the
figure's styles when composing a one-off document. When combining several
generated figures, put the shared style block in the document once and retain
each figure's own semantics and IDs.

The renderer intentionally has only three fixed generators. It is not a general
layout engine. A new topology belongs in a separately reviewed template, not in
an ever-growing chain of special cases.

## HTML selection comments and edits

HTML documents support the same selection-comment entry as Markdown. A reader
can select ordinary HTML text or SVG `text`/`tspan` content. Livefile stores a
version-2 anchor with `exact` and its surrounding text. SVG highlights are
painted with SVG `tspan`, not an HTML `mark` that would be invisible in SVG.

Comments are a review layer, not a direct file editor. An authorized agent
updates the original `documents.path` HTML source. It never rewrites a cached
SVG or a stored copy to simulate a source edit.

Before every source rewrite:

```bash
$REPO/.venv/bin/python $REPO/scripts/anchor_guard.py \
  /absolute/candidate.html --doc <document_id>
```

The guard detects HTML by its actual suffix and uses the reader's rendered body
text, including SVG text. An unchanged comment target must still resolve. A
changed target fails closed until the owner chooses a semantically equivalent
re-anchor or an explicit waiver. Never change `source_hash` to hide the edit.

After editing, refresh the real `/view`, verify the comment is still painted,
and inspect the figure at desktop and mobile widths. Replies to comments must
state the actual source change and any remaining unverified behavior.
