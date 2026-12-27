# 运维手册：发布、类型、迁移、门户与域名

主 `SKILL.md` 只保留核心约定和红线。本文件承接命令参数、类型系统、门户、域名/反代/证书与宿主入口等部署细节。下文用 `$REPO` 表示 Livefile 仓库检出的根目录。

## 1. 发布与更新（唯一正确方式）

| 做法 | 行为 | 用途 |
|---|---|---|
| `publish <file>` | 注册 `documents.path = 原文件绝对路径`，阅读器每次读源文件 | **唯一允许的发布方式** |
| `site <name> <root>` | 直接映射目录，`/sites/` 读源目录 | 展示用 HTML 站点、整棵文档树；**无评论层** |
| `--store` / 任何复制 | 复制文件到旧副本目录 | **禁止；CLI 会直接报错** |

- 更新到 livefile **只允许**不带 `--store` 的 `publish`。
- `publish` 不按格式分支：HTML、Markdown、PDF、图片、视频、ZIP、代码/文本、PPTX 都用同一命令注册源文件。
- 原文件更新后不要重新 publish；阅读器无缓存，重新加载即可看到新内容。
- `source_hash` 变化后旧评论会变 `stale`，这是正确行为；不要改数据库哈希来消除 stale。

## 2. 文档类型、生命周期与业务状态

- **type**：`requirement` / `document` / `file`，单值，由 `lf publish --type` 指定。
- **lifecycle_state**：`active` / `staged`，单值；暂存箱是状态视图，不是第四个 type。
- **status**：每个 type 自己的业务状态。需求读 `ad:item`，文档读可选 frontmatter，文件按生命周期计算；核心不硬编码 `if type == requirement`。

`doc_type=issue` 只是 requirement 的旧渲染提示，继续服务现有 issue 页面。类型注册表、迁移和状态 adapter 见 `docs/document-types.md`。

一级导航按 type 分：`/?type=requirement|document|file`；暂存箱是 `lifecycle_state=staged` 的视图，`/staging?type=...` 按原类型分组。类型页按标签分组，标签 catalog 存在 `type_tags`：

```bash
lf tags type-list --type requirement
lf tags type-add --type requirement --key review --label 审核
```

移动只改元数据，不搬文件；每次移动写 `document_events`：

```bash
lf move <document_id> --type document --tag demo --tag architecture --note 'reclassify'
```

`type=file` 的目录以 `view=directory` 显示只读文件树；单文件通过 `/directory-file/<document_id>/<relpath>` 读取，路径必须落在原目录内。

只读/写 API：

```http
GET  /api/types
GET  /api/documents/<document_id>/status
GET  /api/types/<type>/tags
POST /api/types/<type>/tags
POST /api/documents/<document_id>/move
GET  /directory/<document_id>/<name>
GET  /directory-file/<document_id>/<relpath>
```

`/api/types` 返回三个类型的标签、默认视图、状态值、过期天数、排序和 capabilities；`/api/documents/<id>/status` 返回 `type`、`lifecycle_state` 和该类型的 `status/status_label/status_order`。

## 3. 发布命令与参数

先确认文件和资源可读：

```bash
test -f /abs/path/to/file
```

Markdown 含 ` ```mermaid ` 时，发布前先过图检查（规则见主 `SKILL.md` 与 `mermaid.md`）：

```bash
lf mermaid-check /abs/path/to/file.md
```

注册源文件（不复制）：

```bash
lf publish /abs/path/to/file --type requirement|document|file \
  --alias <project>/<category>/<name>.html \
  --title '<标题>' --project '<项目>' --category '<分类>'
```

`--type` 是文档大类：`requirement`（需求）/ `document`（报告、方案、指南）/ `file`（图片、视频、tar/zip、文件夹内容、二进制）。不传时服务端按扩展名推断，`lf` 会打印 warning；agent 应显式传 `--type`。

`lf` 会从 `~/.config/livefile/env` 读取公开地址，并自动追加 `--public-url`；不要手写 `--host <ip> --port 5191`。同一命令适用于所有格式，只换源文件、类型和 alias：

```bash
lf publish /abs/path/notes/design.md --type document \
  --alias demo/notes/design.md --title '<标题>' --project 'Demo' --category 'Docs'

lf publish /abs/path/media/demo.mp4 --type file \
  --alias demo/media/demo.mp4 --title '<标题>' --project 'Demo' --category 'Media'

lf publish /abs/path/requirements/queue.md --type requirement \
  --alias demo/requirements/queue.md --title '<标题>' --project 'Demo' --category 'Requirements'
```

发布后取链接：

```bash
lf url demo/notes/design.md
```

默认只有管理员、可信网段或已登录用户能阅读。要让别人免登录打开，把别名加入公开别名列表（只对 `active` 文档生效）：

```bash
lf share demo/notes/design.md
lf share --list
lf share --remove demo/notes/design.md
lf share --prefix demo/notes/
```

公开别名只给读取，不改变写接口的登录与同源要求。

## 4. 嵌套子文档（`--nested-root`）

主文档里的相对链接可以按需在线打开为**未登记的嵌套子文档**，不进入目录、搜索或 `type_counts`：

```bash
lf publish /abs/path/docs/specs/main.md --type document \
  --alias demo/specs/main.md --title '<标题>' --project 'Demo' --category 'Docs' \
  --nested-root /abs/path
```

- 不传 `--nested-root` 时，主文档所在目录（含子目录）永远是默认放行根；`--nested-root` 可重复，用于放行上层目录树。
- 只放行放行根内、可读的普通 HTML/Markdown/文本/图片/PDF 文件；目录链接若含 `README.md` 会自动打开该 README，`#fragment` 会保留。
- 点击后进入 `/subview/<document_id>/<token>/<name>` 阅读外壳，顶部「← 返回主文档」回到主文档；子文档里的链接继续按同样规则递归跳转，浏览器 Back 保留主文档滚动位置。
- 子文档不写入 `documents` / `aliases`，因此 `/`、`/staging`、搜索和 type_counts 完全不受影响；访问权限继承主文档（主文档在公开别名中则匿名可读，否则需要登录），且不显示评论/移动入口。
- 读取时重新校验路径：文件被移动、替换为符号链接或跳出放行根后一律 404。

站点映射（展示用，无评论）：

```bash
lf site <name> /abs/path/to/site-root --title '<站点标题>'
```

发布要点：

- `publish` 不带 `--store`；确认 `documents.path` 是原文件，而不是历史副本。
- HTML 的图片/CSS 必须在源文件目录内；否则用 `/sites/` 注册整棵目录，或把资源放到同目录。
- 外部链接写完整 `http(s)` 地址；相对文档链接默认只放行主文档同目录及子目录，跨目录树时用 `--nested-root`。
- 发布后打开 `/view/<alias>`，确认 iframe 的 `/render` 能读到源文件。
- PPTX/PPT 要预览时，同目录放好同名 PDF；不要为预览新建转码副本。
- 视频、ZIP 和大文本不预载、不复制；服务按 Range 或文本上限按需读取。

## 5. 修改流向与内容更新

Livefile 没有"从阅读器回填源文件"的动作。修改只允许发生在 `source_path` 指向的原始文件：

1. 内容修复直接改源文件。阅读器下一次读取的就是同一份文件，不需要 backfill。
2. 历史副本目录里的旧文件不是 source。不要在副本上编辑；发现改动落在副本上时停止、回滚，再把改动重新应用到源文件。
3. 评论只存在 `comments` 表，属于叠层，不是正文。评论里的修复请求必须落到源文件。
4. 生成物按生成链修改：
   - HTML 报告：改 `pages/` 和构建脚本，再生成 `index.html`；不要只改 `index.html`。
   - PPT：改 `.pptx`，再导出 PDF；不要只改 PDF 或截图。
   - ZIP：在源目录更新文件后重新打包，覆盖原 `.zip`；Livefile 只读中央目录，不解压、不写回包内。
   - 视频/图片：替换源文件；不要用转码、抽帧或缩放副本冒充 source。
   - 外部源（例如在线文档或协同编辑服务）：源在外部，本地提取的 Markdown 只作证据，不冒充 source。
5. 如果 `documents.path` 指向历史副本，先迁移到源文件再编辑。

内容更新后：

1. 直接改源文件；不要改副本，也不要把副本反写回源。
2. 阅读器刷新；确认页面显示新内容，`source_hash` 变化。
3. 评论若变 `stale`，逐条核对 `anchor.exact`：仍存在就回复"锚点仍有效，修改在 X"；已删除/重写就回复新位置。
4. 只有路径、别名、标题或格式改变时才重新注册；内容更新不需要 publish。
5. 用户要求修改 Livefile 正文后，在核对锚点、写入源文件并验证渲染之后，默认触发一次 Reflection（见 `rendering-and-reflection.md`）：记录观察到的问题、证据、修复和验证。此步骤已获用户授权，不需每次重复询问。
6. 源文件失联（路径不存在、变成符号链接、realpath 变了、不是普通文件/目录、无读权限）持续满 24 小时，会被 `lf lifecycle sweep-missing`（可由 `deploy/sweep-missing.sh` 定时）自动移入暂存箱，`archive_reason='source-missing'`；评论、别名、标签保留，指向它的公开别名会被摘掉。源文件恢复后**不会**自动回到文档中心，需要 `lf lifecycle restore <document_id>`。文档"莫名消失"时先看暂存箱；判定规则与 `sweep-missing` 用法见 `docs/lifecycle.md` 第 3a 节。

## 6. 历史副本迁移

如果数据库里仍有指向历史副本的 `documents.path`：

1. 备份 DB（这是数据库备份，不是文档副本）：`cp hub.sqlite3 hub.sqlite3.bak-$(date +%Y%m%d)`。
2. 列出 `documents.path` 在副本目录下的记录，逐条找到源文件；映射不确定时不要猜，先记录待确认。
3. 若源文件已存在同路径 document，合并 alias 和 comments 到该 document；保留原 document ID 以保住评论。
4. 更新 `documents.path` 到源文件；确认源文件可读、资源可解析后，删除对应旧副本。不要移动到 `.archive/` 继续留副本。
5. 评论 `source_hash` 按源文件重算；旧评论保留并显示 stale。
6. 验证 `/view/<alias>` 200、评论数不变、图片 200、源文件改动后页面立即变化。

## 7. 门户与站点映射

- `/` 是文档中心：按 `project → category` 展示 active 文档、缩略图、标签、倒计时和上传入口；`/?type=` 进入类型页。
- `/sites/<name>/` 由 `lf site <name> <root> --title '<标题>'` 注册，直接读源目录，只做展示，没有评论层。
- `/lost` 列出源文件失联文档；`lf lost`、`/api/lost` 提供同一份 inventory。详见 `docs/lifecycle.md` 第 3b 节。
- 需要对外交付 ZIP/PDF 快照时，另行生成并明确标注“快照”；它不是任何文档的 source，也不参与阅读器映射。

## 8. 域名、HTTPS 与分享地址

分享地址永远由 `lf` 计算，不在脚本、文档或聊天里硬编码 IP 和端口：

- `lf url` 输出公开基地址；`lf url <alias>` 输出 `.../view/<alias>`。
- `lf publish ...` 自动追加 `--public-url`；不要手写 `--host <ip> --port 5191`。
- `lf config` 显示生效配置。唯一配置入口：`~/.config/livefile/env`（模板：`deploy/lf.env.example`）。
- `lf start` / `lf stop` / `lf status` 管理应用进程；应用只绑定 `LIVEFILE_LOCAL_BIND`。
- 首次使用：`ln -sfn $REPO/deploy/lf ~/.local/bin/lf`，再按模板建 `~/.config/livefile/env`。

两种形态，同一套 `lf`：

1. **有域名（推荐）**：`LIVEFILE_PUBLIC_HOST=<host>`，反向代理监听 80/443。
   - 有证书：`https://<host>/view/<alias>`
   - 无证书：`http://<host>/view/<alias>`（仍然没有端口）
2. **没域名**：`LIVEFILE_PUBLIC_HOST=` 留空，`LIVEFILE_LOCAL_BIND=<LAN IP>`。
   - `lf` 回退为 `http://<lan-ip>:5191/view/<alias>`；不需要反向代理。

反向代理与 TLS：

- 反代镜像：`lf proxy build`（从 apt 的 nginx 包构建，约 10 MB）；`lf proxy start|stop|status|logs|config|check-config`。
- 默认 HTTP；需要 HTTPS 时 `lf tls import <crt> <key>` 后 `lf proxy start` 会切到 443，并把 80 跳转到 443。`lf tls status` 查看当前证书。
- 不要把私钥提交到仓库、贴进聊天或放进公开目录；不要用自签证书冒充正式 HTTPS。
- 验证：`lf status`，以及 `curl -s -o /dev/null -w '%{http_code}\n' "$(lf url)"`。
- 可选的全站口令保护：`lf auth enable <user> --random`、`lf auth add <user>`、`lf auth status`、`lf auth disable`；它走 nginx `auth_basic`，与应用层 `lf init`/`lf share` 的登录和公开别名是两层独立机制。叠加会要求输入两次密码，二选一即可。

### 8.1 路径前缀

同一个域名下托管多个服务时，可以用 `LIVEFILE_BASE_PATH` 把 Livefile 挂在前缀（例如 `/livefile`）：

- `~/.config/livefile/env` 里的 `LIVEFILE_BASE_PATH=/livefile` → `lf` 用它生成 nginx（剥前缀 + 旧根路径 301）和公开 URL。
- **systemd 单元里的 `Environment=LIVEFILE_BASE_PATH=/livefile`** → 应用进程靠它设 `SCRIPT_NAME` 生成带前缀的链接。单元不读 `~/.config/livefile/env`，只改 env 文件应用不会生效（表现：nginx 路由对，但页面里的链接和登录表单 action 没有前缀）。

livefile 的反代配置由 `render_proxy_config()` 在每次 `lf proxy start` 时重新生成，**手改 `nginx.conf` 会被冲掉**。给其他服务加规则要放进 include 目录：

- `~/.config/livefile/proxy/conf.d/http/*.conf` → http 级（`map` 等）
- `~/.config/livefile/proxy/conf.d/server/*.conf` → server 级（`location`）
- `*.inc` 不会被 server 级 glob 拾取，可用作 location 内的公共片段

改完执行 `lf proxy start`（会重建容器，短暂中断访问）。校验配置：

```bash
docker run --rm -v ~/.config/livefile/proxy/nginx.conf:/etc/nginx/nginx.conf:ro \
  -v ~/.config/livefile/proxy/conf.d:/etc/livefile/conf.d:ro livefile-proxy:local nginx -t
```

验证某个路径是否通（livefile 只接受自己的 Host，其他 Host 返回 444）：

```bash
H="Host: $(grep -oP '(?<=^LIVEFILE_PUBLIC_HOST=).*' ~/.config/livefile/env)"
curl -s -o /dev/null -w '%{http_code}\n' -H "$H" -H 'Accept: text/html' http://127.0.0.1/livefile/
curl -s -o /dev/null -w '%{http_code}\n' -H "$H" http://127.0.0.1/livefile/api/types
```

### 8.2 域名与 DNS

有域名时在 DNS 里给 `<host>` 加一条 A 记录指向本机地址（TTL 60 即可），然后：

```bash
getent hosts <host>
```

验证解析后再执行 `lf proxy start`。域名和证书的准备方式因部署环境而异，不绑定具体服务商。

## 9. 宿主入口

真实 skill 源在 `$REPO/skills/livefile`，统一由 `~/.agents/skills/livefile` 软链过去；**`~/.agents/skills` 是唯一注册表**，各宿主只做 symlink（`install-skills.sh --all` 会处理）：

- OpenCode：`~/.config/opencode/skills/livefile`
- Claude：`~/.claude/skills/livefile`
- Copilot（VS Code + CLI）：直接扫描 `~/.agents/skills`；另有 `~/.copilot/skills/livefile`
- Cline：直接扫描 `~/.agents/skills`；`~/.cline/skills -> ~/.agents/skills`
- Agent：`~/.agent/skills/livefile`
- Qoder：`~/.qoder/skills/livefile`

跨宿主兼容要求：

- `SKILL.md` 的 `name` 必须与目录名完全一致（小写字母、数字、连字符），`description` 必填且 ≤1024 字符；否则 Copilot/Cline 会静默跳过。
- 不要在宿主目录维护第二份 `SKILL.md`，也不要复制 skill 正文到项目里。

验证：`copilot skill list`（会话内 `/skills`）、Cline 面板的 Skills 标签、`qodercli skills list`。

## 10. 未实现边界：不要写成已有能力

- 多租户身份、文档级权限和单文档令牌：**没有**。访问控制只有本地登录（`lf init`）、可信网段、公开别名和可选 nginx Basic Auth。
- `/file/**` 共享链接或公开下载入口：**没有**。不要生成、引用或承诺。
- PDF 选区评论：**没有** PDF 文本层和页面坐标，只有全文评论。
- 视频时间码锚点：**没有**，只有全文评论。
- ZIP 解压、包内文件在线预览、写回 ZIP：**没有**，只读中央目录清单。
- PPTX/PPT 自动转 HTML/PDF/图片：**没有**，只预览同目录同名 PDF 或下载原文件。
- HTML 脚本执行、交互式评审：**没有**，脚本被移除，只做静态评审。

## 11. 扩展验证命令

```bash
# 文档存在且指向源文件
sqlite3 ~/.local/state/lan-document-delivery/hub.sqlite3 \
  "select id,name,path from documents where name like '%关键词%';"

# HTTP 状态（地址由 lf 计算，不写死 IP/端口）
curl -s -o /dev/null -w '%{http_code}\n' "$(lf url <alias>)"

# 含 Mermaid 的 Markdown：每张图渲染通过且在尺寸预算内；flowchart 还须横向且在列行预算内（退出码 0 才算过）
lf mermaid-check /abs/path/to/file.md
```

页面内验证：

- iframe 在 1144 宽度和窄屏 774 下都不出现横向裁切；桌面打开评论时正文缩窄但不重叠，窄屏评论区位于正文下方且不覆盖内容。
- 所有列/图在窄宽度下改为纵向堆叠，不隐藏内容；标题可以隐藏，正文不能丢。
- 图片 200，控制台无 404。
- 修改源文件后刷新，内容立即更新；`GET /api/comments` 的 `source_hash` 变化。
- 不把历史副本当作源文件。
- `/sites/<name>/` 可展示，且没有评论按钮/面板。

当前范围的行为基准：

- 评论层：所有 `/view` 文档默认收起；桌面打开后显示为右侧布局列，窄屏显示在正文下方；根评论只显示选区缩略（≤80 字 / 2 行）；评论正文和回复点击展开；根评论按 `anchor` 解析位置排序，回复跟随根评论。
- 视频：`BASE=$(lf url); curl -sI -H 'Range: bytes=0-1023' "$BASE/media/<document_id>/<name>"` 返回 `206` 和 `Content-Range`；浏览器可拖动进度；评论为全文。
- ZIP：页面只出现中央目录字段，没有解压请求；下载仍是原 ZIP；评论为全文。
- 代码/文本：行号代码视图；超过 2 MB 降级下载，不截断显示，降级后按全文评论。
- PPTX：同目录同名 PDF sidecar 预览；无 PDF 时下载原文件；评论为全文。
- `/sites` 无评论层。

未覆盖或仍未实现：

- HTML / Markdown / PDF / 图片预览沿用既有行为；PDF 选区评论未实现，只支持全文。
- ZIP 解压、`/file/**` 共享未实现，见第 10 节。
