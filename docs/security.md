# 安全与限流

Livefile 是本地或私有网络文档阅读器，默认只在 `127.0.0.1:5191` 监听，可由 nginx
反向代理暴露域名。本文记录攻击面、已经落地的防护，以及部署时需要注意的部分。

## 结论

- 应用层已有 Host 白名单、同源写保护、路径包含检查、CSP sandbox、上传魔数校验、
  附件总量配额和数据库/附件权限控制。
- nginx 侧可启用限流、连接数限制、超时、请求体分级限制、安全响应头，以及可选
  的 Basic Auth。
- **访问控制由本地登录配置和公开别名共同决定**：`lf init` 生成
  `security.json`，保存管理员 PBKDF2 摘要、可信网段、会话有效期和公开别名列表。
  没有配置文件时默认拒绝访问，不存在内置账号或默认可信网段。
- `public_aliases` 中的别名在文档处于 `active` 时可匿名阅读；其余页面和接口需要
  登录。暂存或归档文档始终需要登录。
- 可信网段（`trusted_networks`）内的客户端完全跳过登录，用作本机或局域网快捷入口。
- TLS 是可选的：没有证书时使用 HTTP，登录口令和会话 Cookie 在链路上明文传输；
  需要传输保护时用 `lf tls import CERT KEY` 配置证书。
- 未登录打开非公开文档会跳 `/login`（HTML 请求）或返回 401（API/资源请求）。
  登录后可直接读取已登记文档。管理面只对管理员或可信网段开放。
- 登录失败防护：同一 IP 在 10 分钟内失败 5 次后返回 429。成功、失败和拦截都写
  journal（`journalctl --user -u livefile.service`）。
- `lf admin logout-all` 轮换 `session_secret`，立即作废全部已登录 Cookie。

## 访问模型

| 访问 | 结果 |
| --- | --- |
| 未登录打开非公开文档 | 跳转 `/login`，登录后回到原链接 |
| 未登录调用 API、上传或写接口 | 返回 401。阅读器保留当前页内未发出的评论，重新登录后手动重试 |
| 未登录打开 `public_aliases` 中的 active 文档 | 可读；可评论、回复和上传评论附件 |
| 未登录打开暂存/归档文档 | 需要登录 |
| 管理员或可信网段 | 文档中心、暂存箱、排序、丢失文件、上传、移动、需求评审、删除评论 |
| 非管理员打开管理面 | 返回登录页或 401，不暴露管理数据 |

`public_aliases` 由 `lf share` 维护：`lf share <alias>` 加入，`--remove` 移除，
`--list` 查看，`--all` 全部加入，`--prefix` 按前缀批量处理。别名匹配支持子树前缀
形式（例如 `team/` 覆盖 `team/...`）。公开别名只给读取权限；所有写接口仍要求
同源和限流。

## 攻击面与现状

| 项目 | 现状 | 处理 |
| --- | --- | --- |
| 未授权读取 | 非公开页面需要登录；公开别名只覆盖 active 文档 | 已由本地登录与公开别名列表拦截 |
| 未授权写入 | 公开别名读者可评论、回复、上传评论附件、提交需求；写接口要求同源与限流；移动、续期、设置倒计时等管理操作仅管理员 | 已加固 |
| Host 头攻击 | `allowed_hosts` 校验 Host；nginx 只接受配置域名 | 已防护 |
| CSRF | 多数写接口要求 Origin；卡片和暂存恢复也要求严格同源 | 已加固 |
| XSS | 应用页 CSP `script-src 'self'`；文档 render 使用 `sandbox`；评论用 `textContent` | 已防护 |
| 静态站点脚本 | `/sites` 禁用脚本和表单提交 | 只登记适合展示的目录 |
| 路径穿越 | 站点/目录文件 `realpath + commonpath`；文件读取 `O_NOFOLLOW` | 已防护 |
| SQL 注入 | 查询参数化；唯一的 f-string 是硬编码迁移列名 | 已防护 |
| 上传伪装 | 只接受 PNG/JPEG/WebP/GIF 魔数，扩展名由服务端决定 | 已防护 |
| 上传磁盘打满 | 单张 10MB、每条 5 张；加总量 2GB + 剩余空间 1GB 下限 | 已加固 |
| 重渲染 DoS | `render`/`archive`/`directory` 解析开销大；加 4 并发上限 | 已加固 |
| 请求体过大 | nginx 通用 2MB、评论附件 12MB，文件上传另计 | 已加固 |
| 暴力请求 | nginx 每 IP 限流 + 连接数限制 | 已加固 |
| 暴力猜密码 | 应用登录失败锁定；启用 Basic Auth 时限流同样生效 | 已加固 |
| 版本泄露 | `server_tokens off`，隐藏上游 `Server`/`X-Powered-By` | 已加固 |
| 明文传输 | 默认端口 80，无 TLS | 需要时配置证书 |
| 附件 `local_path` | 只对管理员返回服务端路径 | 普通读者用附件 URL |
| 多 IP 分布式攻击 | 限流按单 IP，无全局限流/WAF | 本地部署可接受；公网暴露需前置 WAF |

## nginx 限流参数

在 `deploy/lf` 的 `render_proxy_config` 中生成：

```text
general:  30 r/s, burst 100, per IP
write:     2 r/s, burst 10, per IP
render:    5 r/s, burst 10, per IP
conn:     30 concurrent, per IP
```

- `/api/comments/<id>/attachments` 单独放宽到 `12m` 请求体。
- 上传路由（`/catalog-upload`、`/directory-upload/*`、`/upload-session*`）单独放宽到
  `LIVEFILE_UPLOAD_LIMIT + 16m`（默认 272m），读/写超时 600s，允许 `PUT`
  （可续传分块的动词）。应用自己的单文件上限仍是 `LIVEFILE_UPLOAD_LIMIT`，
  超限时返回 JSON 错误而不是 nginx 的裸 413。
- 其他 `/api/` 为 `2m`，普通页面为 `2m`。
- `/livefile/` 前缀用普通 `location`（**不是** `^~`）：`^~` 会让 nginx 跳过全部正则
  location，上面两份放宽就失效，所有上传都会撞到 http 级的 `2m`。
- `client_body_timeout 15s`、`client_header_timeout 10s`、`send_timeout 30s`。
- 超出限流返回 `429`；连接数超限也返回 `429`。

修改后重新生成并重启代理：

```bash
lf proxy config          # 只生成并打印路径
lf proxy start           # 重建容器，应用新配置
```

## 访问密码（可选）

```bash
lf auth enable alice --random   # 生成随机密码并打印一次
lf auth add bob                 # 交互输入第二个用户的密码
lf auth status
lf auth disable
```

实现方式：

- `~/.config/livefile/proxy/htpasswd` 保存 APR1 hash，权限 `600`。
- `~/.config/livefile/proxy/auth.enabled` 作为开关。
- nginx 使用 `auth_basic` 保护整个站点。
- 密码不会写入仓库或 env 文件；`--random` 只在终端打印一次。

启用后：

```bash
curl -u alice:<password> http://LIVEFILE_HOST/
```

`lf previews rebuild` 直接访问 `127.0.0.1:5191`，不经过 nginx，因此不受
Basic Auth 影响。

## TLS

默认没有证书，`https://` 连接会被拒绝。拿到证书后：

```bash
lf tls import /path/to/tls.crt /path/to/tls.key
lf proxy start
```

有证书后 `lf` 会自动生成 443 server、80→443 跳转和 HSTS；`lf proxy start`
不会再打印“HTTP 明文”警告。不要把私钥提交到仓库或发到聊天。

## 应用层并发与配额

- `LIVEFILE_HEAVY_CONCURRENCY`：重渲染并发数，默认 `4`。
- `LIVEFILE_ATTACHMENT_TOTAL_LIMIT`：附件总量上限，默认 `2147483648`（2GB）。
- `LIVEFILE_ATTACHMENT_MIN_FREE`：磁盘剩余空间下限，默认 `1073741824`（1GB）。
- 未挂到评论上的孤儿附件超过 1 小时后，在配额不足时自动清理。
- `LIVEFILE_UPLOAD_LIMIT`：上传单文件上限，默认 256MB。
- `LIVEFILE_UPLOAD_DIR`：上传目录，默认 `~/livefile/uploads`。

这些值在服务进程启动时读取；修改后重启 `livefile.service`。

## 验证

```bash
# 限流：连续请求应出现 429
for i in $(seq 1 80); do
  curl -s -o /dev/null -w '%{http_code}\n' http://LIVEFILE_HOST/
done | sort | uniq -c

# 安全头
curl -sI http://LIVEFILE_HOST/ | grep -Ei \
  'content-security-policy|x-content-type|referrer-policy|x-frame|permissions-policy|cross-origin'

# Host 校验
curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: evil.example' http://127.0.0.1/

# 跨源写
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'Origin: http://evil.example' -H 'Content-Type: application/json' \
  -d '{}' http://LIVEFILE_HOST/api/cards/not-a-document/archive

# 认证（启用后）
curl -s -o /dev/null -w '%{http_code}\n' http://LIVEFILE_HOST/
curl -s -o /dev/null -w '%{http_code}\n' -u alice:<password> http://LIVEFILE_HOST/
```

预期：无限流时 200；突发超过 burst 后 429；伪造 Host 400/444；跨源写 403；
未认证 401；认证后 200。

## 仍需注意

- 私有网络不等于可信网络：同网段主机、被入侵的开发机都能发起上述请求。
- 认证只保护“谁能访问”，不保护传输内容；没有 TLS 时密码和文档都可被嗅探。
- 限流按 IP，攻击者换 IP 或使用代理池时可以绕过；公网暴露需要 WAF/网关限流。
- `/sites` 提供静态展示。JS 依赖的内容需要预渲染，不能依靠打开脚本权限来显示。
- 历史提交里如果出现过 token/key，合并代码不会清除历史，需要轮换凭据。

## 应用层本地登录

配置只有一个文件，由 `lf init` 生成：

```json
{
  "admin": {"user": "...", "salt": "...", "digest": "...", "rounds": 200000},
  "trusted_networks": ["127.0.0.1", "::1", "192.0.2.10"],
  "trust_proxy": true,
  "session_days": 30,
  "session_secret": "<随机>",
  "public_aliases": ["team/report.md"]
}
```

- `lf init`：交互式设置管理员用户名、密码、可信 IP/CIDR、登录有效期、是否在反向代理后。
- `lf share --list` / `lf share ALIAS` / `lf share --remove ALIAS` 维护可匿名阅读的别名。
- `lf share --prefix PROJECT` / `lf share --remove --prefix PROJECT`：按项目前缀批量
  放行或收紧，不用逐个写全名。
- `lf admin set-password`：轮换密码；`lf admin status` 查看当前配置（不打印密码）；
  `lf admin logout-all` 作废全部已登录会话。
- 登录失败锁定阈值可用 `LIVEFILE_LOGIN_MAX_FAILURES` / `LIVEFILE_LOGIN_WINDOW_SECONDS` 调整。
- 密码只保存 PBKDF2-SHA256 摘要（200k 轮 + 随机 salt），不落明文。
- 登录 Cookie 为 HttpOnly + SameSite=Lax；`session_days` 控制「记住我」时长。
- `security.json` 权限 0600；`session_secret` 变化会让所有已登录 Cookie 失效。
- 仍保留 HTTP Basic Auth 作为脚本入口：带上 `Authorization: Basic ...` 即可。
- nginx 的 `lf auth` 仍可用，但与应用登录叠加会要求输入两次密码；二选一即可。
- 公开别名只让 `active` 文档保持匿名可读；文档进入暂存或源文件失联后，读者会回到登录墙。
