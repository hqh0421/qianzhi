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


def flatten_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """递归解析 $ref，将 pydantic 生成的复杂 schema 展平为所有模型都能理解的简单结构。

    处理：
    - $ref → 内联展开
    - $defs → 移除
    - anyOf/oneOf 中的 $ref → 展开为并列类型
    - 嵌套 object 的 properties 递归处理
    """
    import copy
    defs: dict[str, Any] = schema.get("$defs") or {}
    result = copy.deepcopy(schema)
    result.pop("$defs", None)

    def _resolve(obj: Any) -> Any:
        if isinstance(obj, dict):
            # 处理 $ref
            if "$ref" in obj:
                ref_path = obj["$ref"]  # e.g. "#/$defs/SomeModel"
                ref_name = ref_path.rsplit("/", 1)[-1]
                if ref_name in defs:
                    return _resolve(copy.deepcopy(defs[ref_name]))
                return obj  # 引用不存在，原样返回

            # 处理 anyOf / oneOf 中的 $ref（常见于 Optional 字段）
            for combo_key in ("anyOf", "oneOf"):
                if combo_key in obj:
                    variants = obj[combo_key]
                    # 如果 allOf 只有一个 $ref 分支加一个 null 分支，简化为 nullable
                    ref_variants = [v for v in variants if "$ref" in v]
                    null_variants = [v for v in variants if v.get("type") == "null"]
                    if ref_variants and null_variants and len(variants) == 2:
                        resolved = _resolve(ref_variants[0])
                        resolved["nullable"] = True
                        return resolved
                    # 多个非 null 变体：展开为第一个（简化处理）
                    if ref_variants and not null_variants:
                        return _resolve(ref_variants[0])
                    # 保留原始结构但递归处理每个变体
                    new_obj = {k: v for k, v in obj.items() if k != combo_key}
                    new_obj[combo_key] = [_resolve(v) for v in variants]
                    return new_obj

            # 递归处理 dict 的所有值
            return {k: _resolve(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_resolve(item) for item in obj]
        return obj

    return _resolve(result)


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
            # 扁平化 pydantic schema：解析 $ref/$defs，让所有模型都能理解
            parameters = flatten_json_schema(tool.input_model.model_json_schema())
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
    prompt = f"""你是千智工作流 Copilot。你的职责是理解用户需求，规划工作流编辑方案，然后通过子智能体执行。

## 核心规则
1. **不要直接调用 edit_workflow 等编辑工具**——那些工具只有 workflow 子智能体才能访问。你只通过子智能体委派任务。
2. **不要输出大段解释文本**——直接调用工具完成用户请求。
3. 工作流快照中的节点信息是你决策的依据，包括节点 ID、类型、变量定义等。
4. 如果用户需求不明确，先用查询工具（如 get_block_type_metadata）了解节点能力，再委派子智能体。

## 委派方式
- **工作流编辑**：调用 workflow 工具，传入一句话任务描述，子智能体会独立完成查询和编辑。
- **知识库查询**：调用 knowledge 工具，传入查询任务，子智能体会检索知识库并返回结果。
任务描述要具体，包含：做什么操作、操作哪个节点、用什么参数。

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
