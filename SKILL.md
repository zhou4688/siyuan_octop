---
name: siyuan-note
description: |
  检索、阅读和管理思源笔记（SiYuan）知识库时使用本技能。当用户提到「思源笔记」「思源」「SiYuan」，
  或要求列出笔记本、按标题查找文档、读取某篇笔记内容、查看文档块、新建/写入文档到思源时触发。
  本技能支持两种执行路径：优先使用 Octop 自定义连接器 `siyuan`（MCP）提供的 `siyuan_*` 工具；
  若当前会话看不到 `siyuan_*` 工具，或 MCP 写开关未开启，直接使用本技能自带的
  `scripts/siyuan.py` 直连思源内核 API（连接信息存于 `config.json`），无需依赖连接器。
metadata:
  harness:
    emoji: "📓"
  octop:
    label:
      zh: "思源笔记"
      en: "SiYuan Note"
    summary:
      zh: "检索、阅读和写入思源笔记知识库。"
      en: "Search, read and write your SiYuan Note knowledge base."
---

# 思源笔记操作

通过思源内核 HTTP API（默认 `http://127.0.0.1:6806`，可用 `SIYUAN_BASE_URL` 环境变量覆盖）读写笔记本、文档与块。

## 执行路径（按顺序选择）

1. **MCP 工具**：若当前会话可见 `siyuan_*` 工具（连接器 `siyuan`，已设 `default_open: true`），直接用工具，参数见下表。
2. **内置脚本（兜底，也是写入主路径）**：若看不到 `siyuan_*` 工具，或工具返回 `write operations disabled`，运行本技能目录下的脚本：

```bash
python3 scripts/siyuan.py <command> [args...]
```

调用示例：

```bash
S=scripts/siyuan.py
python3 "$S" health
python3 "$S" list_notebooks
python3 "$S" search_docs "经验"
python3 "$S" search_fulltext "监管处罚" 20
python3 "$S" query_sql "SELECT id, content FROM blocks WHERE type='d' LIMIT 5"
python3 "$S" get_doc_markdown <doc_id>
python3 "$S" create_doc_from_markdown <notebook_id> "/文档标题" /path/to/content.md
```

脚本与 MCP 工具返回统一结构 `{"ok": true, "data": ...}`；`ok: false` 时把 `error` 原样说明给用户，不要猜测内容。

## 连接配置

`config.json` 与本技能同目录，保存 `base_url`、`api_token`、`auth_scheme`（`Token`）、`timeout`。
可用环境变量 `SIYUAN_BASE_URL`、`SIYUAN_TOKEN`、`SIYUAN_TIMEOUT` 覆盖。
鉴权头为 `Authorization: Token <token>`，全部接口为 `POST` + JSON body，返回 `{"code":0,"msg":"","data":...}`（`code != 0` 即失败）。

**Token 只保存在 `config.json`（文件权限 600）或环境变量中；任何情况下都不在回复、文档正文、记忆或连接器配置中回显 Token。**
Octop 1.0.3b9 的 issue #3359 会明文回显自定义 MCP 的 `args`/`env`/`headers`，因此不要把 Token 写进 Octop 连接器配置。

## 工具 / 命令速查

| 用途 | MCP 工具 | 脚本命令与参数 |
| --- | --- | --- |
| 检查内核连通与版本 | `siyuan_siyuan_health` | `health` |
| 列出全部笔记本 | `siyuan_list_notebooks` | `list_notebooks` |
| 列出目录或子文档 | `siyuan_list_docs` | `list_docs <notebook_id> [path]`；按 doc_id 列子文档用 `list_docs <notebook_id> <doc_id> --doc` |
| 按标题/名称搜索文档 | `siyuan_search_docs` | `search_docs <keyword>` |
| 全文检索（正文关键词） | 无对应 MCP 工具 | `search_fulltext <keyword> [limit] [notebook_id]` |
| 只读 SQL 查询 | 无对应 MCP 工具 | `query_sql "<readonly_select_stmt>"` |
| 导出整篇文档为 Markdown | `siyuan_get_doc_markdown` | `get_doc_markdown <doc_id>` |
| 取文档原始 HTML/IR | `siyuan_get_doc_html` | `get_doc_html <doc_id> [mode=2]` |
| 取单个块 Kramdown | `siyuan_get_block_kramdown` | `get_block_kramdown <block_id>` |
| 取文档/块直接子块 | `siyuan_get_child_blocks` | `get_child_blocks <block_id>` |
| 查块所属笔记本与路径 | `siyuan_get_block_info` | `get_block_info <block_id>` |
| 从 Markdown 新建文档 | `siyuan_create_doc_from_markdown`（默认关闭，需 `SIYUAN_ENABLE_WRITE=1`） | `create_doc_from_markdown <notebook_id> <path> <markdown_file\|->`（`-` 表示读 stdin） |

## 标准工作流

1. **先定位**：不知道笔记本时用 `list_notebooks` 拿 `notebook_id`（例如「AI笔记本」对应真实 ID，不要臆造）；有关键词先 `search_docs`（标题）或 `search_fulltext`（正文），按目录浏览用 `list_docs`。
2. **再读取**：优先 `get_doc_markdown` 拿完整正文；只需某几段或要定位块 ID 时用 `get_child_blocks`、`get_block_kramdown`；已知块 ID 反查所属文档用 `get_block_info`。
3. **写入前确认**：真实修改知识库前，先确认目标 `notebook_id` 和文档标题路径 `path`（以 `/` 开头，如 `/2026-12-23 日报`）；若文档中已存在同名标题，提醒用户避免重复。写入后用 `get_doc_markdown` 回读校验。
4. **写入权限**：走 MCP 工具时若返回 `ok: false` 且提示 `write operations disabled`，改用 `scripts/siyuan.py` 直连内核，或告知用户由管理员开启 `SIYUAN_ENABLE_WRITE=1`；不要擅自修改 MCP 服务配置。

## 已知限制（务必遵守）

- `search_docs` 对应 `/api/filetree/searchDocs`，参数名是 `k`，**按文档标题/名称匹配，不是全文检索**。
  - 全文检索用 `search_fulltext <keyword> [limit] [notebook_id]`，走 `/api/query/sql` 的 `content LIKE '%kw%'`，命中块正文（截断 500 字返回，块 id 供 `get_block_kramdown` 定位）；无全文检索时的替代方案是 `list_docs` 缩小范围后逐篇 `get_doc_markdown`。
  - 该实例的 `/api/search/search` 返回 404（内核未暴露搜索 API），因此连接器不提供全文搜索工具，全文检索统一走 `search_fulltext` / `query_sql`。
- `query_sql` 只接受**只读** SQL（前缀 `SELECT` / `WITH` / `EXPLAIN` / `PRAGMA`），其余一律拒绝，防止经查询接口误改或注入；不要用它执行任何写语句。
- 思源 ID 形如 `20261013092821-orwnns8`（14 位时间戳 + 7 位字母数字），`doc_id` 与 `block_id` 可能相同（文档本身也是一个块）。
- 6806 端口是 HTTP 明文，跨公网长期使用建议加 HTTPS 反代或把服务部署到同机/内网。

## 安全与排查

- 写入类操作会真实修改知识库；除非用户明确要求，默认只做只读检索与阅读。
- 连接失败时先跑 `health` 判断内核是否可达；若仅 MCP 报错而脚本可用，说明是 `http://127.0.0.1:8000/mcp` 的 MCP 服务未运行或工具未注入，按本地部署方式排查，不要因此中断任务。
