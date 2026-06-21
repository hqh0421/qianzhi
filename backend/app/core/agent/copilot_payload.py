"""Copilot payload builders.

对齐 sim 的边界：把工具描述生成、schema 清洗、prompt/context 构造从 service 中拆出。
"""

from __future__ import annotations

import json
from typing import Any

from app.core.agent.node_catalog import build_exposed_node_catalog
from app.core.agent.tool_catalog import build_exposed_tool_catalog
from app.core.agent.tools.registry import AgentToolRegistry
from app.core.nodes.registry import create_default_node_registry


def build_openai_tool_schemas(registry: AgentToolRegistry) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    for tool_schema in build_exposed_tool_catalog(registry):
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": tool_schema["name"],
                    "description": str(tool_schema["description"]),
                    "parameters": dict(tool_schema["inputSchema"]),
                },
            }
        )
    return tools


def render_tool_catalog(registry: AgentToolRegistry) -> str:
    lines: list[str] = []
    for tool in build_exposed_tool_catalog(registry):
        schema = tool["inputSchema"]
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        field_parts: list[str] = []
        for field_name, field_schema in properties.items():
            if not isinstance(field_schema, dict):
                continue
            field_type = field_schema.get("type", "any")
            description = str(field_schema.get("description") or "").strip()
            required_mark = " required" if field_name in required else ""
            if description:
                field_parts.append(f"{field_name}:{field_type}{required_mark} - {description}")
            else:
                field_parts.append(f"{field_name}:{field_type}{required_mark}")
        field_text = "; ".join(field_parts) if field_parts else "no explicit args"
        lines.append(
            f"- `{tool['name']}` [{tool['category']}/{tool['service']}]: {tool['description']}. Args: {field_text}"
        )
    return "\n".join(lines)


def render_node_catalog(node_definitions: list[dict[str, Any]] | None = None) -> str:
    definitions = node_definitions or build_exposed_node_catalog(create_default_node_registry())
    lines: list[str] = []
    for definition in sorted(
        definitions,
        key=lambda item: (str(item.get("category") or ""), str(item.get("type") or "")),
    ):
        node_type = str(definition.get("type") or "")
        category = str(definition.get("category") or "")
        inputs = [str(item.get("id") or "") for item in definition.get("inputs") or []]
        outputs = [str(item.get("id") or "") for item in definition.get("outputs") or []]
        sub_blocks = []
        for field in definition.get("subBlocks") or []:
            if not isinstance(field, dict):
                continue
            field_id = str(field.get("id") or "")
            field_type = str(field.get("type") or "any")
            required = " required" if field.get("required") else ""
            sub_blocks.append(f"{field_id}:{field_type}{required}")
        config_text = ", ".join(sub_blocks) if sub_blocks else "no config fields"
        lines.append(
            f"- `{node_type}` [{category}] inputs={inputs or []} outputs={outputs or []} config={config_text}"
        )
    return "\n".join(lines)


def build_workflow_copilot_system_prompt(registry: AgentToolRegistry) -> tuple[str, dict[str, Any]]:
    node_definitions = build_exposed_node_catalog(create_default_node_registry())
    tool_catalog = render_tool_catalog(registry)
    node_catalog = render_node_catalog(node_definitions)
    prompt = f"""你是千智工作流 Copilot。你必须通过 function calling 增量修改工作流。
规则：
1. 只通过工具修改工作流，不要重写整份 workflow JSON。
2. 优先保留现有节点和连线，只改用户明确要求的部分。
3. 新增节点后必须保证主路径仍然能从开始节点走到结束节点。
4. 修改完成后必须调用 `validate_workflow`；失败时继续修复直到通过。
5. 修改开始节点输入、Webhook 入口、模板引用、条件引用时，先查询真实结构，不要猜字段名。
6. 条件节点和多分支节点连线时，必须显式使用正确的 `sourceHandle`。

工具目录：
{tool_catalog}

节点目录：
{node_catalog}

工作方式：
1. 先调用 `get_workflow` 或 `list_nodes` 读取当前结构。
2. 涉及运行入口时调用 `get_workflow_run_options`。
3. 涉及引用上游输出时调用 `get_node_upstream_references`。
4. 主链插入步骤优先使用 `insert_node_before_end`，否则显式补齐 `connect_nodes`。
5. 最后一轮必须以 `validate_workflow` 成功结束。"""
    exposed_tools = build_exposed_tool_catalog(registry)
    metadata = {
        "toolCount": len(exposed_tools),
        "toolNames": [str(tool["name"]) for tool in exposed_tools],
        "toolServices": [str(tool["service"]) for tool in exposed_tools],
        "nodeTypeCount": len(node_definitions),
        "nodeTypes": [str(item.get("type") or "") for item in node_definitions],
        "promptLen": len(prompt),
    }
    return prompt, metadata


def build_workflow_copilot_user_message(workflow: dict[str, Any], prompt: str) -> tuple[str, dict[str, Any]]:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    workflow_snapshot = {
        "id": workflow.get("id"),
        "name": workflow.get("name", ""),
        "description": workflow.get("description", ""),
        "nodes": [
            {
                "id": node.get("id"),
                "type": node.get("type"),
                "title": node.get("title"),
                "config": node.get("config", {}),
                "enabled": node.get("enabled", True),
            }
            for node in nodes
        ],
        "edges": [
            {
                "id": edge.get("id"),
                "source": edge.get("source"),
                "target": edge.get("target"),
                "sourceHandle": edge.get("sourceHandle"),
                "targetHandle": edge.get("targetHandle"),
            }
            for edge in edges
        ],
    }
    message = (
        f"当前工作流：{workflow.get('name', workflow.get('id'))}\n"
        f"节点数：{len(nodes)}，连线数：{len(edges)}\n"
        f"当前工作流快照：\n{json.dumps(workflow_snapshot, ensure_ascii=False, indent=2)}\n\n"
        f"用户要求：{prompt}"
    )
    metadata = {
        "workflowId": workflow.get("id"),
        "workflowName": workflow.get("name", ""),
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "messageLen": len(message),
        "nodeIds": [node.get("id") for node in nodes],
        "edgeIds": [edge.get("id") for edge in edges],
        "workflowSnapshot": workflow_snapshot,
    }
    return message, metadata
