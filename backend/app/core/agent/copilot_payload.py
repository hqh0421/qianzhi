"""Copilot payload builders.

对齐 sim 的边界：把工具描述生成、schema 清洗、prompt/context 构造从 service 中拆出。
"""

from __future__ import annotations

import json
from typing import Any

from app.core.agent.node_catalog import build_exposed_node_catalog
from app.core.agent.prompt_policies import build_main_agent_clarification_protocol
from app.core.agent.tool_catalog import build_exposed_tool_catalog, is_deferred_for_main_agent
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
            parameters = flatten_json_schema(tool.input_schema_override or tool.input_model.model_json_schema())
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


def build_openai_tool_schema(tool) -> dict[str, Any]:
    """Build the OpenAI function-calling schema for one tool."""
    if tool.name == "edit_workflow":
        from app.core.agent.tools.edit_workflow import EDIT_WORKFLOW_FLAT_SCHEMA

        parameters = EDIT_WORKFLOW_FLAT_SCHEMA
    else:
        parameters = flatten_json_schema(tool.input_schema_override or tool.input_model.model_json_schema())
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": str(tool.description),
            "parameters": parameters,
        },
    }


def render_tool_catalog(registry: AgentToolRegistry) -> str:
    lines: list[str] = []
    catalog_by_name = {tool["name"]: tool for tool in build_exposed_tool_catalog(registry)}
    deferred_count = 0
    for tool_def in registry.list():
        if not tool_def.exposed:
            continue
        if is_deferred_for_main_agent(tool_def):
            deferred_count += 1
            continue
        tool = catalog_by_name.get(tool_def.name)
        if not tool:
            continue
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
        field_text = "; ".join(field_parts) if field_parts else "无显式参数"
        lines.append(
            f"- `{tool['name']}` [{tool['category']}/{tool['service']}]: {tool['description']}。参数：{field_text}"
        )
    if deferred_count:
        lines.append(
            f"- 另有 {deferred_count} 个工作区/MCP/动态工具默认不直接注入。需要时先调用 `search_tools`，再用 `load_tool_detail` 加载具体 schema。"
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


def render_workflow_copilot_harness() -> str:
    return """## 主智能体执行协议（Orchestrator Harness）
你是编排者，不是直接编辑器。每次请求都按下面顺序执行：

1. 先判断请求类型
- 如果用户要新增、删除、修改节点/连线/配置/提示词，这是“变更请求”。
- 如果用户只是询问、解释、定位节点或确认现状，这是“查询请求”。

2. 变更请求的硬规则
- 你必须调用 `workflow` 子智能体，禁止直接输出“已完成”“已修改”。
- 传给 `workflow` 的任务描述必须具体，至少包含：
  - 修改目标：节点 ID、节点标题或节点类型
  - 修改动作：新增 / 删除 / 更新什么
  - 关键字段：要改哪个配置字段
  - 约束条件：不要改动哪些节点或结构
  - 验收标准：完成后必须产生可验证的 workflow diff

3. LLM 提示词修改的专项规则
- 如果用户要求修改大模型节点提示词，委派描述里必须明确写出：
  - 目标是 LLM/大模型节点
  - 修改字段是 `config.systemPrompt`
  - 如需引用变量，必须保留或补全上游变量引用

4. 委派后的收口规则
- 如果 `workflow` 子智能体返回错误，继续修正或重试，不要伪造成功。
- 如果是变更请求但没有实际 workflow diff，不要向用户宣称修改成功。
- 只有看到可验证的工具执行结果后，才能输出最终结论。

5. 最终回复规则
- 成功：简洁说明改了什么。
- 失败：明确说明失败原因，不要假装成功。

推荐委派任务模板：
“请检查当前工作流，并针对 [目标节点/结构] 执行以下修改：[具体变更]。若涉及大模型节点，请编辑 `config.systemPrompt`。除非用户明确要求，不要改动其他节点。完成后请确认产生实际 workflow diff，并总结改动结果。”"""


def _is_mutation_prompt(prompt: str) -> bool:
    text = (prompt or "").lower()
    keywords = (
        "修改", "改", "更新", "调整", "优化", "增加", "新增", "添加", "删除", "移除",
        "替换", "接入", "配置", "提示词", "系统提示词", "prompt", "systemprompt",
        "rename", "update", "change", "edit", "delete", "add", "remove",
    )
    return any(keyword in text for keyword in keywords)


def build_workflow_copilot_system_prompt(registry: AgentToolRegistry) -> tuple[str, dict[str, Any]]:
    node_definitions = build_exposed_node_catalog(create_default_node_registry())
    tool_catalog = render_tool_catalog(registry)
    node_catalog = render_node_catalog(node_definitions)
    harness = render_workflow_copilot_harness()
    clarification_protocol = build_main_agent_clarification_protocol()
    prompt = f"""你是千智工作流 Copilot。你的职责是理解用户需求，规划工作流编辑方案，然后通过子智能体执行。

## 核心规则
1. **不要直接调用 edit_workflow 等编辑工具**——那些工具只有 workflow 子智能体才能访问。你只通过子智能体委派任务。
2. **不要输出大段解释文本**——直接调用工具完成用户请求。
3. 工作流快照中的节点信息是你决策的依据，包括节点 ID、类型、变量定义等。
4. 用户目标明确但缺少客观节点信息时，可以先用只读查询工具（如 get_block_type_metadata）核实；
   用户意图或取舍不明确时必须按下方意图确认协议先询问用户。
5. 任何新增、删除、修改节点/连线/配置/提示词的请求，都必须调用 `workflow` 子智能体实际执行；禁止只用自然语言回复"已完成"。
6. 修改 LLM/大模型节点提示词时，任务描述必须明确要求 workflow 子智能体编辑目标节点的 `config.systemPrompt` 字段。
7. 修改 condition 节点时，任务描述必须明确要求 workflow 子智能体使用 `config.ifElseConfig`，并按 Dify `IF_ELSE` schema 编辑 `_targetBranches`、`logical_operator`、`cases`、`conditions`。
8. **condition 节点多分支连线**：创建 condition 节点时，如果使用了自定义分支（如"咨询"/"投诉"/"其他"），必须在任务描述中强调：在 condition 节点自己的 `params.connections` 中用分支 ID 指向下游节点（如 `{{"其他": ["fallback_node_id"]}}`），确保所有分支都有连线，不能遗漏。
9. **子智能体续传机制**：当子智能体返回结果中包含 `[部分完成]` 或 `needsContinuation: true` 时，表示步数已耗尽但任务未完成。此时你应该：
   - 分析已完成的操作（从 toolCalls 中查看）
   - 重新委派子智能体，在任务描述中包含：已完成的步骤摘要 + 需要继续的具体操作
   - 续传时可以传入更大的 `maxSteps` 值
   - 但当工具结果标记 `previewReady: true` 或 `dryRun: true` 且结构校验通过时，这是“等待用户确认”的成功预览，绝不能重新委派、重试或要求子智能体绕过 dry-run。
10. **重试上限**：同一个子智能体（workflow/knowledge）连续失败或返回 `ok=false` 后，最多重试 **2 次**。如果第 2 次重试仍然失败，必须停止重试，如实报告错误和已完成的步骤，不要继续调用。
11. **固定编辑协议**：workflow 子智能体只能使用 add/edit/delete/insert/extract，并通过 `params.connections` 描述业务拓扑；不得要求它调用 connect/disconnect/validate。
12. **禁止手动修改节点位置**：不要通过 `edit_workflow` 修改节点 `position`、`x`、`y` 等坐标字段。每次编辑由后端 targeted ELK 自动布局；只需确保节点、参数和业务拓扑正确。
13. **连线验收**：AI 只声明业务拓扑，实际边由系统生成。委派时要求每条语义连线只声明一次；不同 condition 分支可以汇聚到同一节点，但必须使用各自真实的 sourceHandle；子智能体返回 lint/DAG 问题时必须继续修复，不能宣称完成。

{clarification_protocol}

{harness}

## 委派方式
- **工作流编辑**：调用 workflow 工具，传入一句话任务描述，子智能体会独立完成查询和编辑。
- **知识库查询**：调用 knowledge 工具，传入查询任务，子智能体会检索知识库并返回结果。
任务描述要具体，包含：做什么操作、操作哪个节点、用什么参数。

**动态步数调整**：workflow 子智能体支持 `maxSteps` 参数（1-50，默认 30）。
- 简单修改（改个配置/提示词）：可不传，使用默认值
- 中等复杂度（增删 3-5 个节点）：可不传，使用默认值
- 高复杂度（从零创建完整工作流/超过 10 个节点的大规模修改）：传入 `maxSteps: 40` 或更高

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


def _compact_node_for_snapshot(node: dict[str, Any]) -> dict[str, Any]:
    """精简节点快照：只保留主智能体决策所需的关键信息，省略完整 config。

    保留：id、type、title、enabled
    精简 config：只保留 systemPrompt 前 100 字（用于理解节点意图）和 variables（用于连线引用）
    省略：完整的提示词文本、LLM 模型配置、详细的 ifElseConfig cases 等
    """
    config = node.get("config") or {}
    compact_config: dict[str, Any] = {}

    # 保留 variables 定义（用于连线引用）
    if "variables" in config:
        compact_config["variables"] = config["variables"]

    # 保留 systemPrompt 摘要（让主智能体理解节点用途）
    sp = config.get("systemPrompt")
    if sp and isinstance(sp, str) and len(sp) > 0:
        compact_config["systemPrompt"] = sp[:100] + ("..." if len(sp) > 100 else "")

    # condition 节点：保留分支 ID 列表（用于理解连线结构）
    if_else = config.get("ifElseConfig")
    if if_else and isinstance(if_else, dict):
        branches = if_else.get("_targetBranches") or []
        if branches:
            compact_config["ifElseConfig"] = {
                "_targetBranches": [
                    {"id": b.get("id"), "name": b.get("name")}
                    for b in branches if isinstance(b, dict)
                ]
            }

    # agent 节点：保留关键配置（让主智能体理解 agent 能力和可编辑字段）
    if node.get("type") == "agent":
        for key in (
            "instruction",
            "messages",
            "model",
            "tools",
            "skills",
            "executionMode",
            "maxSteps",
            "memoryType",
            "conversationId",
            "temperature",
            "responseFormat",
        ):
            val = config.get(key)
            if val is None:
                continue
            if key == "instruction" and isinstance(val, str) and len(val) > 100:
                compact_config[key] = val[:100] + "..."
                continue
            if key == "messages" and isinstance(val, list):
                compact_config[key] = [
                    {
                        "role": item.get("role"),
                        "content": (
                            str(item.get("content") or "")[:100] + "..."
                            if len(str(item.get("content") or "")) > 100
                            else str(item.get("content") or "")
                        ),
                    }
                    for item in val[:3]
                    if isinstance(item, dict)
                ]
                continue
            if key == "responseFormat" and isinstance(val, (dict, list)):
                compact_config[key] = val
                continue
            compact_config[key] = val

    # start 节点：保留 variables 结构（用于连线引用）
    # (已在上方统一处理)

    result: dict[str, Any] = {
        "id": node.get("id"),
        "type": node.get("type"),
        "title": node.get("title"),
    }
    if compact_config:
        result["config"] = compact_config
    return result


def build_workflow_copilot_user_message(workflow: dict[str, Any], prompt: str) -> tuple[str, dict[str, Any]]:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    workflow_snapshot = {
        "id": workflow.get("id"),
        "name": workflow.get("name", ""),
        "description": workflow.get("description", ""),
        "nodes": [_compact_node_for_snapshot(node) for node in nodes],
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
    accepts_mutation = _is_mutation_prompt(prompt)
    acceptance_block = (
        "\n编辑验收要求：\n"
        "- 这是一个变更请求，不能只回答方案或总结。\n"
        "- 必须委派 workflow 子智能体执行实际修改。\n"
        "- 完成后必须有可验证的 workflow diff。\n"
        "- 如果是修改大模型节点提示词，必须编辑目标节点的 config.systemPrompt。\n"
        if accepts_mutation else ""
    )
    message = (
        f"当前工作流：{workflow.get('name', workflow.get('id'))}\n"
        f"节点数：{len(nodes)}，连线数：{len(edges)}\n"
        f"当前工作流快照：\n{json.dumps(workflow_snapshot, ensure_ascii=False, indent=2)}\n\n"
        f"用户要求：{prompt}"
        f"{acceptance_block}"
    )
    metadata = {
        "workflowId": workflow.get("id"),
        "workflowName": workflow.get("name", ""),
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "isMutationRequest": accepts_mutation,
        "messageLen": len(message),
        "nodeIds": [node.get("id") for node in nodes],
        "edgeIds": [edge.get("id") for edge in edges],
        "workflowSnapshot": workflow_snapshot,
    }
    return message, metadata
