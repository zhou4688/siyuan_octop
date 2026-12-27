# 思源笔记 For Octop —— 思源笔记检索与读写技能

这是一个面向 AI Agent / 命令行使用的**思源笔记（SiYuan）操作技能**。通过思源内核的 HTTP API，可以列出笔记本、按标题或全文搜索文档、导出 Markdown、读取块、查询数据库，以及从 Markdown 新建文档。

本技能适合接入到支持 Skill 机制的 Agent 环境（如 Octop / Claude / Cursor 等），也可以直接在终端作为命令行工具使用。

---

## 功能特性

- 📚 **笔记本管理**：列出全部笔记本、浏览目录树与子文档。
- 🔍 **搜索**：按文档标题搜索（`search_docs`）、按正文关键词全文检索（`search_fulltext`）。
- 📄 **读取**：导出整篇文档为 Markdown、取文档原始 HTML/IR、取单个块 Kramdown、取子块、反查块所属笔记本与路径。
- ✍️ **写入**：从 Markdown 新建文档（默认关闭，需显式开启）。
- 🛡️ **只读 SQL 查询**：通过思源 `/api/query/sql` 执行只读查询（仅放行 `SELECT` / `WITH` / `EXPLAIN` / `PRAGMA`）。
- 🔌 **双执行路径**：优先使用 Octop 连接器（MCP）的 `siyuan_*` 工具；不可用时自动回退到自带脚本直连内核。

---

## 文件结构

```
siyuan_octop/
├── SKILL.md          # 技能说明（Agent 读取的主文档）
├── README.md         # 本说明文档
├── config.json       # 连接配置（Token 由你自行填写，勿提交真实值）
└── scripts/
    └── siyuan.py     # 命令行脚本：直连思源内核 API
```

> **⚠️ 安全提示**：仓库内的 `config.json` 已把 `api_token` 置空，请**不要**把你的真实 Token 提交到公开仓库。正确做法见下文「连接配置」。

---

## 环境要求

- Python 3.9+（仅用标准库，无第三方依赖）
- 可访问的思源笔记实例（本地 `http://127.0.0.1:6806` 或远程地址）

---

## 安装与使用

### 作为命令行工具

```bash
# 进入仓库根目录
cd siyuan_octop

# 检查内核连通与版本
python3 scripts/siyuan.py health

# 列出全部笔记本
python3 scripts/siyuan.py list_notebooks

# 按标题搜索文档
python3 scripts/siyuan.py search_docs "经验"

# 全文检索正文关键词
python3 scripts/siyuan.py search_fulltext "最新公告" 20

# 导出整篇文档为 Markdown
python3 scripts/siyuan.py get_doc_markdown <doc_id>

# 只读 SQL 查询
python3 scripts/siyuan.py query_sql "SELECT id, content FROM blocks WHERE type='d' LIMIT 5"

# 从 Markdown 新建文档（写入需开启权限）
python3 scripts/siyuan.py create_doc_from_markdown <notebook_id> "/文档标题" /path/to/content.md
```

所有命令输出统一 JSON 结构：

```json
{ "ok": true, "data": ... }
```

失败时：

```json
{ "ok": false, "error": "..." }
```

`ok` 为 `false` 时，`error` 字段可直接展示给用户，无需自行猜测。

### 作为 Agent 技能

将本目录作为技能安装到 Agent 的 Skill 目录即可。Agent 会话里可用（MCP 连接器开启时）：

- `siyuan_siyuan_health`
- `siyuan_list_notebooks`
- `siyuan_list_docs`
- `siyuan_search_docs`
- `siyuan_get_doc_markdown`
- `siyuan_get_doc_html`
- `siyuan_get_block_kramdown`
- `siyuan_get_child_blocks`
- `siyuan_get_block_info`
- `siyuan_create_doc_from_markdown`（需 `SIYUAN_ENABLE_WRITE=1`）

---

## 连接配置

配置文件 `config.json`（与本技能同目录）：

```json
{
  "base_url": "http://127.0.0.1:6806",
  "api_token": "",
  "auth_scheme": "Token",
  "timeout": 20
}
```

字段说明：

| 字段 | 说明 |
| --- | --- |
| `base_url` | 思源内核 API 地址，如 `http://127.0.0.1:6806` |
| `api_token` | 访问令牌（**勿提交真实值**，用环境变量注入） |
| `auth_scheme` | 鉴权方案，思源默认 `Token` |
| `timeout` | 请求超时（秒） |

所有字段都可用环境变量覆盖，**推荐用环境变量注入 Token，避免落盘**：

| 环境变量 | 覆盖字段 |
| --- | --- |
| `SIYUAN_BASE_URL` | `base_url` |
| `SIYUAN_TOKEN` | `api_token` |
| `SIYUAN_TIMEOUT` | `timeout` |

鉴权头为 `Authorization: Token <token>`，全部接口为 `POST` + JSON body，响应 `{"code":0,"msg":"","data":...}`（`code != 0` 即失败）。

> **Token 安全**：Token 只应保存在 `config.json`（权限设为 `600`）或环境变量中，任何情况下都不要在回复、文档正文或日志中回显。

---

## 命令速查

| 用途 | 命令 | 说明 |
| --- | --- | --- |
| 检查连通与版本 | `health` | 调 `/api/system/version` |
| 列出全部笔记本 | `list_notebooks` | 调 `/api/notebook/lsNotebooks` |
| 列出目录/子文档 | `list_docs <notebook_id> [path]` | 调 `/api/filetree/listDocsByPath`，`path` 留空则列根目录 |
| 按 doc_id 列子文档 | `list_docs <notebook_id> <doc_id> --doc` | 先用 `getBlockInfo` 解析该文档的真实路径，再列子文档（对子文件夹里的文档同样有效） |
| 按标题搜索 | `search_docs <keyword>` | 调 `/api/filetree/searchDocs`，参数 `k`，匹配标题 |
| 全文检索 | `search_fulltext <keyword> [limit] [notebook_id]` | 走 `/api/query/sql` 的 `content LIKE`，命中正文，摘要截断 500 字 |
| 只读 SQL | `query_sql "<stmt>"` | 仅放行 `SELECT/WITH/EXPLAIN/PRAGMA` |
| 导出 Markdown | `get_doc_markdown <doc_id>` | 调 `/api/export/exportMdContent` |
| 取文档 HTML/IR | `get_doc_html <doc_id> [mode=2]` | 调 `/api/filetree/getDoc` |
| 取块 Kramdown | `get_block_kramdown <block_id>` | 调 `/api/block/getBlockKramdown` |
| 取直接子块 | `get_child_blocks <block_id>` | 调 `/api/block/getChildBlocks` |
| 查块归属 | `get_block_info <block_id>` | 调 `/api/block/getBlockInfo` |
| 新建文档 | `create_doc_from_markdown <notebook_id> <path> <md_file\|->` | `-` 表示从 stdin 读；需写入权限 |

---

## 已知限制

- `search_docs` 按**文档标题**匹配，不是全文检索；全文检索请用 `search_fulltext`。
- 部分思源实例 `/api/search/search` 返回 404（内核未暴露搜索 API），此时全文检索统一走 `search_fulltext` / `query_sql`。
- `query_sql` **只接受只读 SQL**（前缀 `SELECT` / `WITH` / `EXPLAIN` / `PRAGMA`），其余一律拒绝，防止经查询接口误改或注入；**不要用它执行任何写语句**。
- 思源 ID 形如 `20261013092821-orwnns8`（14 位时间戳 + 7 位字母数字）；`doc_id` 与 `block_id` 可能相同（文档本身也是一个块）。
- 默认端口 6806 为 HTTP 明文，跨公网长期使用建议加 HTTPS 反代或部署到同机/内网。

---

## 安全须知

- **写入类操作会真实修改知识库**；默认只做只读检索与阅读，写入需显式开启权限。
- 连接失败时先跑 `health` 判断内核是否可达，再排查 MCP 服务或网络。
- **不要把真实 Token 提交到本仓库**；用环境变量注入，或本地 `config.json` + 权限 `600`。

---

## License

本仓库内容按 MIT License 发布（详见 `LICENSE` 文件，如未附带则默认 MIT）。
