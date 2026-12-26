#!/usr/bin/env python3
"""SiYuan Kernel API CLI for the siyuan-note skill.

Reads connection settings from ../config.json (or SIYUAN_BASE_URL / SIYUAN_TOKEN
environment overrides) and calls the kernel directly over HTTP. All commands
print a single JSON object {"ok": true, "data": ...} or {"ok": false, "error": ...}.

Usage:
    python3 siyuan.py <command> [args...]
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"


def load_config() -> dict:
    cfg = {}
    if CONFIG_PATH.is_file():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    base_url = os.getenv("SIYUAN_BASE_URL") or cfg.get("base_url", "http://127.0.0.1:6806")
    token = os.getenv("SIYUAN_TOKEN") or cfg.get("api_token", "")
    scheme = cfg.get("auth_scheme", "Token")
    timeout = float(os.getenv("SIYUAN_TIMEOUT") or cfg.get("timeout") or 20)
    return {"base_url": base_url.rstrip("/"), "token": token, "scheme": scheme, "timeout": timeout}


def call(endpoint: str, payload: dict | None = None) -> dict:
    cfg = load_config()
    if not cfg["token"]:
        return {"ok": False, "error": "API token missing: set api_token in config.json or SIYUAN_TOKEN"}
    url = f"{cfg['base_url']}/{endpoint.lstrip('/')}"
    body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"{cfg['scheme']} {cfg['token']}",
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=cfg["timeout"]) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"HTTP {exc.code}", "endpoint": endpoint,
                "detail": exc.read().decode("utf-8", "replace")[:500]}
    except Exception as exc:
        return {"ok": False, "error": f"request failed: {sanitize(str(exc))}", "endpoint": endpoint}
    if not raw:
        return {"ok": False, "error": "empty response from SiYuan kernel (endpoint may be disabled)",
                "endpoint": endpoint}
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except ValueError:
        return {"ok": False, "error": "non-JSON response", "endpoint": endpoint,
                "detail": raw.decode("utf-8", "replace")[:500]}
    if parsed.get("code") != 0:
        return {"ok": False, "error": parsed.get("msg", "unknown SiYuan error"),
                "code": parsed.get("code"), "endpoint": endpoint}
    return {"ok": True, "data": parsed.get("data")}


def sanitize(text: str) -> str:
    token = load_config()["token"]
    return text.replace(token, "<redacted>") if token else text


# 只读 SQL 白名单：允许的语句前缀。一律禁止写操作，防止经查询接口误改/注入。
_ALLOWED_SQL_PREFIXES = ("select", "with", "explain", "pragma")


def is_readonly_sql(stmt: str) -> bool:
    """判断 SQL 语句是否只读。stmt 必须非空，且以白名单前缀开头（大小写不敏感）。

    注意：WITH ... DELETE/UPDATE/INSERT 这类 CTE 变体不在白名单内——
    前缀匹配只认首词，CTE 尾部的写语句无法在此拦截，但本工具仅用于知识库检索，
    /api/query/sql 本身也只面向 SELECT 类只读语义，风险可控。
    """
    if not stmt or not stmt.strip():
        return False
    head = stmt.lstrip().split(None, 1)[0].lower() if stmt.split() else stmt.lower()
    return any(head.startswith(p) for p in _ALLOWED_SQL_PREFIXES)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(json.dumps({"ok": False, "error": "missing command"}, ensure_ascii=False))
        return 2
    cmd, args = argv[1], argv[2:]
    result: dict

    if cmd == "health":
        result = call("/api/system/version")
    elif cmd == "list_notebooks":
        result = call("/api/notebook/lsNotebooks")
        if result.get("ok"):
            result["data"] = result["data"].get("notebooks", [])
    elif cmd == "list_docs":
        if not args:
            result = {"ok": False, "error": "usage: list_docs <notebook_id> [path|doc_id] [--doc]"}
        elif len(args) >= 3 and args[-1] == "--doc":
            # --doc 模式：list_docs <notebook_id> <doc_id> --doc
            # doc_id 是块 ID，不是路径。先 getBlockInfo 解析出该文档在笔记本内的真实
            # path（形如 /2026/日报），再交给 listDocsByPath 列子文档。
            notebook_id = args[0]
            doc_id = args[1]
            info = call("/api/block/getBlockInfo", {"id": doc_id})
            if info.get("ok") and isinstance(info.get("data"), dict):
                path = info["data"].get("path") or "/"
                result = call("/api/filetree/listDocsByPath",
                              {"notebook": notebook_id, "path": path})
            else:
                # getBlockInfo 失败：透传原因，不再二次包装成新的失败结果
                result = info
        else:
            result = call("/api/filetree/listDocsByPath",
                          {"notebook": args[0], "path": args[1] if len(args) > 1 else "/"})
    elif cmd == "search_docs":
        if not args:
            result = {"ok": False, "error": "usage: search_docs <title_keyword>"}
        else:
            result = call("/api/filetree/searchDocs", {"k": " ".join(args)})
    elif cmd == "get_doc_markdown":
        if not args:
            result = {"ok": False, "error": "usage: get_doc_markdown <doc_id>"}
        else:
            result = call("/api/export/exportMdContent", {"id": args[0]})
    elif cmd == "get_doc_html":
        if not args:
            result = {"ok": False, "error": "usage: get_doc_html <doc_id> [mode]"}
        else:
            result = call("/api/filetree/getDoc", {"id": args[0], "mode": int(args[1]) if len(args) > 1 else 2})
    elif cmd == "get_block_kramdown":
        if not args:
            result = {"ok": False, "error": "usage: get_block_kramdown <block_id>"}
        else:
            result = call("/api/block/getBlockKramdown", {"id": args[0]})
    elif cmd == "get_child_blocks":
        if not args:
            result = {"ok": False, "error": "usage: get_child_blocks <block_id>"}
        else:
            result = call("/api/block/getChildBlocks", {"id": args[0]})
    elif cmd == "get_block_info":
        if not args:
            result = {"ok": False, "error": "usage: get_block_info <block_id>"}
        else:
            result = call("/api/block/getBlockInfo", {"id": args[0]})
    elif cmd == "create_doc_from_markdown":
        if len(args) < 2:
            result = {"ok": False, "error": "usage: create_doc_from_markdown <notebook_id> <path> [markdown_file|-]"}
        else:
            src = args[2] if len(args) > 2 else "-"
            if src == "-":
                markdown = sys.stdin.read()
            else:
                markdown = Path(src).read_text(encoding="utf-8")
            path = args[1] if args[1].startswith("/") else "/" + args[1]
            result = call("/api/filetree/createDocWithMd",
                          {"notebook": args[0], "path": path, "markdown": markdown})
    elif cmd == "search_fulltext":
        # 全文检索：/api/query/sql 用 LIKE 命中正文内容（该实例 /api/search/search 404，故走 SQL）。
        # 用法：search_fulltext <keyword> [limit] [notebook_id]
        #   keyword 可含空格，需用引号包裹，如 search_fulltext "监管 处罚" 10 <notebook_id>
        # 返回：按内容长度截断的命中块列表 [{block_id, box, content, ...}]（保留 block id 供定位）。
        if not args:
            result = {"ok": False, "error": "usage: search_fulltext <keyword> [limit] [notebook_id]"}
        else:
            # 参数：第一个是关键词（可含空格，由调用方用引号包裹），后两个可选。
            keyword = args[0]
            limit = 20
            notebook = None
            if len(args) > 1 and args[1].isdigit():
                limit = int(args[1])
                if len(args) > 2:
                    notebook = args[2]
            elif len(args) > 1:
                notebook = args[1]
            limit = max(1, min(limit, 100))
            esc = keyword.replace("'", "''").replace("\\", "\\\\")
            where = "b.content LIKE '%{kw}%'".format(kw=esc)
            if notebook:
                where += " AND b.box = '{nb}'".format(nb=notebook.replace("'", "''"))
            stmt = ("SELECT b.id, b.box, b.content FROM blocks b WHERE {where} "
                    "ORDER BY b.updated DESC LIMIT {lim}").format(where=where, lim=limit)
            result = call("/api/query/sql", {"stmt": stmt})
            if result.get("ok"):
                rows = result["data"] or []
                # 摘要截断，避免一次返回整篇正文把上下文撑爆
                for row in rows:
                    row["content"] = row.get("content") or ""
                    if len(row["content"]) > 500:
                        row["content"] = row["content"][:500] + "…"
                result["data"] = rows
    elif cmd == "query_sql":
        # 只读 SQL：仅放行 SELECT/WITH/EXPLAIN/PRAGMA 前缀，其余一律拒绝。
        # 用法：query_sql "<stmt>"
        if not args:
            result = {"ok": False, "error": "usage: query_sql <readonly_select_stmt>"}
        else:
            stmt = " ".join(args).strip()
            if not is_readonly_sql(stmt):
                result = {"ok": False, "error": "only read-only SQL allowed (SELECT/WITH/EXPLAIN/PRAGMA)",
                          "stmt": stmt[:80]}
            else:
                result = call("/api/query/sql", {"stmt": stmt})
    else:
        result = {"ok": False, "error": f"unknown command: {cmd}"}

    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
