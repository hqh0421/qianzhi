#!/usr/bin/env python3
"""把北大法宝 MCP 的 9 个服务接入千智工作区。

用法（本地 Docker 栈运行中，使用 backend 虚拟环境）：
    cd backend
    export PKULAW_MCP_TOKEN="在 mcp.pkulaw.com 控制台获取"
    uv run python ../scripts/seed_pkulaw_mcp.py --email <你的登录邮箱>

安全约定：
- Token 只写入数据库 workspace_mcp_servers.headers（与页面配置同一条路径），绝不写入仓库文件。
- 脚本幂等：servers 按 (workspace_id, name) upsert，tools 按 (server_id, name) upsert，可重复执行。

端点与工具清单见 agent-scenarios/legal-research/README.md。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import uuid
from pathlib import Path

import asyncpg
import httpx

MCP_TIMEOUT = 30.0
GATEWAY = "https://apim-gateway.pkulaw.com"

# (server_id, 显示名, 描述, 网关路径)——server_id 决定动态工具名前缀 mcp-<id>-<tool>
SERVERS = [
    ("pkulaw-law-agg", "法宝·聚合网关", "一站式聚合端点：打包法宝几乎全部工具（18 个），只想接一个端点时选它", "mcp-law-agg/mcp"),
    ("pkulaw-account", "法宝·积分账户", "积分余额与临期查询（get_points_balance）、各服务开关与单价（list_entitlements）", "pkulaw-account/mcp"),
    ("pkulaw-statute-history", "法宝·法规沿革图谱", "修订史版本链、关联法规、条文历次快照与跨版本 diff（4 工具）", "pkulaw-statute-history/mcp"),
    ("pkulaw-enforcement-doc", "法宝·行政执法文书检索", "按标题/文号/案情检索行政执法库（search_enforcement）", "pkulaw-enforcement-doc/mcp"),
    ("pkulaw-procuratorate-doc", "法宝·检察文书检索", "按标题/案号/案情检索正式检察文书库（search_procuratorate）", "pkulaw-procuratorate-doc/mcp"),
    ("pkulaw-law-search", "法宝·法条语义检索", "法条语义检索与按条号取原文（search_article / get_article）", "mcp-law-search-service"),
    ("pkulaw-law-keyword", "法宝·法规关键词检索", "法规列表关键词检索，支持时效性与施行日期过滤（get_law_list）", "mcp-law"),
    ("pkulaw-case-search", "法宝·类案语义检索", "按争议焦点/关键事实检索类案，可筛案由、审级、法院、地域、日期（search_case）", "mcp-case-search-service"),
    ("pkulaw-case-keyword", "法宝·案例关键词检索", "案例列表关键词检索，可筛案由、审级、法院、全文（get_case_list）", "mcp-case"),
    ("pkulaw-fatiao", "法宝·法条直查", "按法规标题+条号精确取法条（get_law_item_content）", "mcp-fatiao"),
    ("pkulaw-law-recognition", "法宝·法条识别", "从文本中语义识别所涉法条（law_recognition）", "law_recognition"),
    ("pkulaw-case-number", "法宝·案号识别", "识别文本中的案号并对照案例库标准化（anhao_recognition）", "case_number_recognition"),
    ("pkulaw-citation-validator", "法宝·法条校验", "对拟引用法条做权威校验防幻觉（adjust_provisions）", "pku_citation_validator"),
    ("pkulaw-doc-link", "法宝·引用加链", "为文本智能添加法规/概念超链接（get_linked_content）", "add-doc-link"),
]


def _slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", value.strip()).strip("-").lower() or "tool"


def _default_dsn() -> str:
    env = os.environ.get("QIANZHI_DATABASE_URL")
    if env:
        return env.replace("postgresql+asyncpg://", "postgresql://")
    env_file = Path(__file__).resolve().parents[1] / "docker" / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("POSTGRES_PASSWORD="):
                pwd = line.split("=", 1)[1].strip()
                return f"postgresql://postgres:{pwd}@localhost:15432/qianzhi"
    raise SystemExit("未找到数据库连接：请设置 QIANZHI_DATABASE_URL 或确认 docker/.env 存在 POSTGRES_PASSWORD")


async def mcp_call(client: httpx.AsyncClient, endpoint: str, token: str, payload: dict) -> dict:
    response = await client.post(
        endpoint,
        json=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    response.raise_for_status()
    raw = response.text
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        for line in raw.splitlines():  # SSE 帧：取最后一条 data
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
        raise ValueError(f"{endpoint} 返回了无法解析的响应：{raw[:200]}")


async def main() -> int:
    parser = argparse.ArgumentParser(description="接入北大法宝 MCP 到千智工作区")
    parser.add_argument("--email", help="登录邮箱（按其所属工作区写入）")
    parser.add_argument("--workspace-id", help="直接指定工作区 id（优先于 email）")
    parser.add_argument("--dsn", default=None, help="数据库连接串，默认从 QIANZHI_DATABASE_URL 或 docker/.env 推导")
    args = parser.parse_args()

    token = os.environ.get("PKULAW_MCP_TOKEN", "").strip()
    if not token:
        raise SystemExit("缺少 PKULAW_MCP_TOKEN 环境变量（在 mcp.pkulaw.com 控制台获取；不要写进任何文件）")
    import re as _re
    token = _re.sub(r"^(bearer[\s]+)+", "", token, flags=_re.IGNORECASE)
    if not args.workspace_id and not args.email:
        raise SystemExit("请用 --workspace-id 或 --email 指定目标工作区")

    dsn = (args.dsn or _default_dsn()).replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        if args.workspace_id:
            row = await conn.fetchrow("select id, name from workspaces where id = $1", args.workspace_id)
        else:
            row = await conn.fetchrow(
                "select w.id, w.name from workspaces w "
                "join workspace_members m on m.workspace_id = w.id "
                "join users u on u.id = m.user_id where u.email = $1 limit 1",
                args.email,
            )
        if not row:
            raise SystemExit(f"未找到工作区（email={args.email} workspace_id={args.workspace_id}）")
        workspace_id, workspace_name = row["id"], row["name"]
        print(f"目标工作区：{workspace_name} ({workspace_id})")

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(timeout=MCP_TIMEOUT) as client:
            for server_id, name, description, path in SERVERS:
                endpoint = f"{GATEWAY}/{path}"
                try:
                    init = await mcp_call(client, endpoint, token, {
                        "jsonrpc": "2.0", "id": 1, "method": "initialize",
                        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                   "clientInfo": {"name": "qianzhi-seed", "version": "1.0"}},
                    })
                    server_info = (init.get("result", {}).get("serverInfo") or {})
                    listing = await mcp_call(client, endpoint, token, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
                    tools = (listing.get("result") or {}).get("tools") or []
                except Exception as exc:
                    print(f"  ✗ {server_id}: MCP 调用失败（{str(exc)[:120]}）——跳过")
                    continue

                await conn.execute(
                    """
                    insert into workspace_mcp_servers (id, workspace_id, name, description, endpoint, headers, enabled)
                    values ($1, $2, $3, $4, $5, $6::jsonb, true)
                    on conflict (workspace_id, name) do update
                      set endpoint = excluded.endpoint, headers = excluded.headers,
                          description = excluded.description, enabled = true
                    """,
                    server_id, workspace_id, name, description, endpoint, json.dumps(headers),
                )
                for tool in tools:
                    tool_name = str(tool.get("name") or "").strip()
                    if not tool_name:
                        continue
                    await conn.execute(
                        """
                        insert into workspace_mcp_tools
                            (id, server_id, workspace_id, name, title, description, tool_name,
                             input_schema, config, enabled, exposed)
                        values ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, '{}'::jsonb, true, true)
                        on conflict (server_id, name) do update
                          set title = excluded.title, description = excluded.description,
                              tool_name = excluded.tool_name, input_schema = excluded.input_schema
                        """,
                        uuid.uuid4().hex[:16], server_id, workspace_id, tool_name,
                        str(tool.get("title") or tool_name), str(tool.get("description") or ""),
                        tool_name, json.dumps(tool.get("inputSchema") or {"type": "object", "properties": {}}),
                    )
                names = ", ".join(f"mcp-{server_id}-{_slug(t['name'])}" for t in tools if t.get("name"))
                print(f"  ✓ {server_id}（{server_info.get('name','')} v{server_info.get('version','')}）"
                      f"{len(tools)} 工具：{names}")
        print("完成。动态工具已可被智能体/工作流引用。")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
