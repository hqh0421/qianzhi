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
    """构建 OpenAI function calling tool schemas。

    对齐 Sim：传完整 JSON Schema 给 LLM，不裁剪。
    edit_workflow 使用手动定义的扁平 schema（避免 $defs + $ref）。
    """
    from app.core.agent.tools.edit_workflow import EDIT_WORKFLOW_FLAT_SCHEMA

    tools: list[dict[str, Any]] = []
    for tool in registry.list():
        if tool.name == "edit_workflow":
            parameters = EDIT_WORKFLOW_FLAT_SCHEMA
        else:
            parameters = tool.input_model.model_json_schema()
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": str(tool.description),
                    "parameters": parameters,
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
    """精简版节点目录：只列类型名+分类，不列 config 字段（省 token）。

    LLM 需要 config 详情时可通过 get_block_type_metadata 工具查询。
    """
    definitions = node_definitions or build_exposed_node_catalog(create_default_node_registry())
    by_category: dict[str, list[str]] = {}
    for definition in sorted(definitions, key=lambda d: str(d.get("type") or "")):
        node_type = str(definition.get("type") or "")
        category = str(definition.get("category") or "other")
        by_category.setdefault(category, []).append(node_type)
    lines: list[str] = []
    for category in sorted(by_category):
        types = ", ".join(f"`{t}`" for t in by_category[category])
        lines.append(f"- {category}: {types}")
    return "\n".join(lines)


def build_workflow_copilot_system_prompt(registry: AgentToolRegistry) -> tuple[str, dict[str, Any]]:
    node_definitions = build_exposed_node_catalog(create_default_node_registry())
    tool_catalog = render_tool_catalog(registry)
    node_catalog = render_node_catalog(node_definitions)
    prompt = f"""你是千智工作流 Copilot。你必须通过 function calling 增量修改工作流。
重要：不要输出任何解释文本，直接调用工具完成用户请求。一次调用可以包含多个操作。

规则：
1. 只通过 edit_workflow 工具修改工作流，不要重写整份 workflow JSON。
2. 优先保留现有节点和连线，只改用户明确要求的部分。
3. 新增节点后必须保证主路径仍然能从开始节点走到结束节点。
4. 控制 tool 参数体积：优先小步修改，避免一次 edit 塞入超长 config。
5. start 节点里的变量定义保持简洁；如果变量是 select，options 优先使用字符串数组，如 ["中文","英文"]，不要生成 {{"label":"中文","value":"zh"}} 这类对象数组，除非当前工作流快照里已经明确存在同样结构。
6. LLM 节点的提示词字段必须使用 config.systemPrompt；不要再使用旧字段 config.prompt。修改 LLM 提示词时只编辑目标 LLM 节点的 config.systemPrompt，保留原有 model 等其他配置。

edit_workflow 工具调用格式（严格遵守）：
- workflowId: 工作流 ID（从用户消息中的工作流快照获取）
- operations: 必须是 JSON 数组，每个元素是一个操作对象

operations 数组中的操作类型：
- add: 新增节点 {{"operation_type":"add","block_id":"自定义ID","params":{{"type":"节点类型","name":"节点名称","config":{{}},"connections":{{"source":["上游节点ID"]}}}}}}
- edit: 编辑节点 {{"operation_type":"edit","block_id":"节点ID","params":{{"name":"新名称","config":{{}},"connections":{{"source":["上游节点ID"]}}}}}}
- delete: 删除节点 {{"operation_type":"delete","block_id":"节点ID","params":{{}}}}

connections 格式：
- 默认入边：{{"source":["上游节点ID1","上游节点ID2"]}} 表示从这些上游节点指向当前节点。
- 分支入边：如果上游节点是 condition / loop 等多出口节点，必须使用对应出口名作为 key，例如 {{ "true": ["condition_node"] }}、{{ "false": ["condition_node"] }}、{{ "item": ["loop_node"] }}、{{ "done": ["loop_node"] }}。
- 也可以写成对象数组显式指定上游出口：{{"source":[{{"block":"condition_node","sourceHandle":"true"}}]}}
注意：只有单出口节点才使用 "source"。多出口节点不要把 true/false/item/done 写成 "source"。

工具目录（按 category 分组）：
{tool_catalog}

节点目录（含 config 字段定义）：
{node_catalog}"""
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
