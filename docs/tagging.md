# Livefile 标签方案

> 状态：已实现（`tags.py` + 服务端集成）
> 目标：标签自动生成、自动匹配、可人工提示；不依赖模型调用，同样输入永远得到同样结果。

## 1. 三个维度

目录页仍按「项目 → 分类」展示，但底层标签分为三个维度：

| 维度 | 作用 | 示例 |
|---|---|---|
| `project` | 所属项目 / 空间 | `Demo`、`ProjectA`、`ProjectB`、`Docs` |
| `topic` | 子领域 / 主题 | `Architecture`、`Design Review`、`Migration`、`Testing`、`Guide` |
| `type` | 文档类型 | `架构与设计`、`设计评审`、`使用指南`、`配置与使用`、`分析`、`经验总结`、`研究综述` |

一个文档可以同时拥有多个维度的标签。目录页的「项目」取主 `project`，「分类」优先取结构化 `topic`（来自路径或人工提示），没有 topic 时取 `type`。标题里顺带提到的主题只作为卡片上的次要标签，不改变分组。

## 2. 规范化：先合并，再匹配

所有标签先转成稳定 key：

```text
NFKC → 去首尾空白 → casefold → & 转 and → 空白/下划线/斜杠/竖线转 -
→ 去掉除字母、数字、CJK、- 以外的字符 → 合并连续 - → 去首尾 -
```

因此这些写法自动合并：

```text
ProjectA / projecta / Project A     → projecta
Demo / demo                         → demo
Architecture Design / arch-design   → architecture-design
Research Notes / research-notes     → research-notes
```

组合标签用显式多映射：

```text
Design / ProjectA    → project ProjectA + topic Design
Research / Notes     → project Research + topic Notes
```

## 3. 自动生成：来源和优先级

| 来源 | 置信度 | 说明 |
|---|---:|---|
| 人工提示 `--project` / `--category` | 1.0 | 最高优先级；未知值会自动成为新标签 |
| 源文件路径的最后 5 段 | 0.9 | 例如 `.../project_a/design/...` → `ProjectA` + `架构与设计` |
| 标题 / `<title>` / Markdown H1 | 0.75 | 只扫描标题，不扫描正文，避免把文中提到的所有词都变成标签 |

不扫描正文是有意为之：正文里出现一次项目名不等于该文档属于该项目。需要补充时，用人工提示或后续在 `tags.py` 的 `VOCAB` 中加别名。

自动生成流程：

```text
读取源文件标题/前 32KB
  → 人工提示匹配
  → 路径段匹配
  → 标题匹配
  → 每个维度取最高置信度
  → 写入 document_tags，并回写 aliases.project / aliases.category
```

## 4. 自动匹配与自学习

- 内置词表在 `tags.py` 的 `VOCAB`，包含 key、显示名、维度和别名。
- 人工提示如果不在词表中，会：
  1. 用规范化 key 创建新标签；
  2. 写入 `tag_aliases` 表；
  3. 后续同样写法或大小写/分隔符变体自动匹配到同一标签。
- `tag_aliases` 是数据库里的增量词表，不需要改代码就能让新项目稳定下来。
- 词表冲突时，精确匹配优先；标题扫描只匹配长度 ≥3 的 CJK 别名和带词边界的 ASCII 别名，避免 `设计` 命中 `设计评审` 这类误报。

## 5. 发布行为

`--title` / `--project` / `--category` 现在都可以省略，服务端会推断：

```bash
# 全部自动推断
lf publish /abs/path/report.md --type document \
  --alias demo/architecture/report.md

# 只给项目提示，标题和分类自动
lf publish /abs/path/report.md --type document \
  --alias project-a/review/report.md --project projecta

# 全部显式（仍会规范化）
lf publish /abs/path/report.md --type document \
  --alias demo/design/report.md \
  --title 'Demo 架构说明' --project demo --category Design
```

发布时会自动：

- 规范化 `project` / `category`；
- 写入 `document_tags`；
- 在目录卡片上显示最多 4 个次要标签；
- 让搜索同时匹配标签名。

## 6. 维护命令

```bash
# 查看当前规范标签和文档数
lf tags list

# 预览所有别名的规范化结果（不写库）
lf tags reindex

# 应用规范化：回写 aliases.project/category，并重建 document_tags
lf tags reindex --apply
```

`reindex` 对同一个文档的多个别名取最短别名作为主别名，统一回写项目/分类，避免同一文档在不同别名下落到不同分组。

## 7. 规范化效果示例

多种写法合并为规范标签（以下数量为虚构示例）：

```text
Demo (7)         ← Demo + demo
ProjectA (22)    ← ProjectA + projecta + Project A
Architecture (5) ← architecture + arch-design
Design (9)       ← design + Design Review
```

目录分类也会从自由写法收敛为规范分组，例如：

```text
Demo     → Architecture / Design / Guide
ProjectA → Review / Testing / Migration
```

主题标签不再单独占用分类；它作为 topic 标签挂在文档上，目录仍按原分类聚合。

## 8. 扩展方式

新增项目或主题有两种方式：

1. **临时**：发布时写 `--project NewProject`，系统自动建标签并记住；后续变体自动匹配。
2. **正式**：在 `tags.py` 的 `VOCAB` 增加一行：

```python
("new-project", "New Project", PROJECT, ("new project", "new_project")),
```

然后跑 `lf tags reindex --apply`。显示名、维度和别名都由这一行决定。
