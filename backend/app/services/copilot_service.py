"""Workflow Copilot service.

This service coordinates workflow-scoped Copilot editing. It keeps the API
layer thin, persists the conversation trail, and delegates executable changes
to AgentRuntime workflow tools.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.runtime import AgentRuntime
from app.core.nodes.catalog import list_node_definitions
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeToolConfig
from app.schemas.copilot import WorkflowCopilotEditRequest, WorkflowCopilotEditResponse
from app.services import workflow_service


COPILOT_SYSTEM_PROMPT = """你是千智工作流 Copilot。你通过工具调用（function calling）来编辑工作流。

## 核心规则
1. 使用 workflow tools 做增量修改，不要整流覆盖 workflow JSON
2. 优先保持已有节点和连线，只新增或修改用户明确要求的部分
3. 一次可以调用多个工具（如先 add_node 再 connect_nodes）
4. 修改完成后调用 validate_workflow 校验

## 可用工具
你有以下 workflow tools 可用：
- list_nodes: 查看当前工作流的节点和连接
- add_node: 新增节点（需要指定 nodeType, title, config）
- insert_node_before_end: 在结束节点前插入节点
- edit_node: 编辑节点配置
- rename_node: 重命名节点
- delete_node: 删除节点
- connect_nodes: 连接两个节点
- disconnect_nodes: 删除连接
- validate_workflow: 校验工作流
- search_nodes: 搜索节点
- move_node: 移动节点位置

## 节点类型与配置（add_node 时 config 必须包含这些字段）

### trigger
- **starter** (开始): config.variables=[{id, type:"paragraph", label, required:true}]
- **webhook** (Webhook): config.method, config.path, config.headers
- **schedule** (定时): config.cron, config.timezone

### ai
- **llm** (大模型): config.model, config.prompt, config.temperature, config.maxTokens, config.systemMessage
- **agent** (Agent): config.messages, config.model, config.tools, config.memoryType, config.maxSteps

### flow
- **condition** (条件): config.variable, config.operator(==,!=,>,<,contains), config.value — 有 true/false 分支
- **loop** (循环): config.items, config.maxIterations
- **iteration** (迭代): config.items, config.maxConcurrency
- **parallel** (并行): config.branches

### data
- **variable** (变量赋值): config.assignments=[{variable, expression}]
- **code** (代码): config.language(python/javascript), config.code
- **template** (模板): config.template

### integration
- **api** (API): config.method, config.url, config.headers, config.body
- **knowledge** (知识库): config.knowledgeBaseId, config.query

### output
- **end** (结束): config.answer — 支持 {{nodeId.output}} 引用上游输出
- **wecom** (企业微信): config.webhookUrl, config.message
- **email** (邮件): config.to, config.subject, config.body

### utility
- **error** (错误处理): config.errorMessage
- **datetime** (时间): config.operation, config.format

## 工作流程
1. 先用 list_nodes 了解当前工作流结构
2. 根据用户需求选择合适的工具执行修改
3. 连接节点时确保 source → target 方向正确
4. 最后调用 validate_workflow 确认可运行"""


async def edit_workflow_with_copilot(
    session: AsyncSession,
    workflow_id: str,
    request: WorkflowCopilotEditRequest,
    *,
    model_config=None,
) -> WorkflowCopilotEditResponse:
    workflow = await workflow_service.get_workflow_db(session, workflow_id)
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")

    conversation_repo = ConversationRepository(session)
    conversation = (
        await conversation_repo.get(request.conversation_id)
        if request.conversation_id
        else await conversation_repo.get_or_create_default(workflow_id, title="工作流助手")
    )
    if not conversation or conversation.workflow_id != workflow_id:
        raise ValueError("会话不存在或不属于当前工作流")

    await conversation_repo.add_message(
        conversation,
        role="user",
        content=request.prompt,
        metadata={"source": "workflow_copilot_edit"},
    )

    # LLM tool calling 模式：不传 tools，让模型自主决定调用哪些工具
    # 规则 fallback 已移至 AgentRuntime 内部
    runtime_request = AgentRuntimeRunRequest(
        workflowId=workflow_id,
        messages=[
            AgentRuntimeMessage(role="system", content=COPILOT_SYSTEM_PROMPT),
            AgentRuntimeMessage(role="user", content=_build_user_message(workflow, request.prompt)),
        ],
        tools=[],
        maxSteps=request.max_steps,
    )
    runtime_response = await AgentRuntime().run(runtime_request, model_config=model_config, session=session)
    workflow_diff = _merge_workflow_diffs([call.result.get("workflowDiff", {}) for call in runtime_response.tool_calls])
    updated_workflow = await workflow_service.get_workflow_db(session, workflow_id)

    content = _build_assistant_content(runtime_response.content, runtime_response.tool_calls, runtime_response.errors)
    await conversation_repo.add_message(
        conversation,
        role="assistant",
        content=content,
        tool_calls=[call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
        workflow_diff=workflow_diff,
        metadata={
            "source": "workflow_copilot_edit",
            "status": runtime_response.status,
            "tokens": runtime_response.tokens,
            "toolCallCount": len(runtime_response.tool_calls or []),
        },
    )

    return WorkflowCopilotEditResponse(
        workflowId=workflow_id,
        conversationId=conversation.id,
        content=content,
        status=runtime_response.status,
        toolCalls=runtime_response.tool_calls,
        workflowDiff=workflow_diff,
        workflow=updated_workflow,
        errors=runtime_response.errors,
    )


def _build_user_message(workflow: dict[str, Any], prompt: str) -> str:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    node_summary = ", ".join(f"{node.get('title')}({node.get('type')})" for node in nodes[:20])
    return (
        f"当前工作流：{workflow.get('name', workflow.get('id'))}\n"
        f"节点：{node_summary or '暂无节点'}\n"
        f"连线数量：{len(edges)}\n"
        f"用户要求：{prompt}"
    )


def _plan_workflow_tools(workflow: dict[str, Any], request: WorkflowCopilotEditRequest) -> list[AgentRuntimeToolConfig]:
    prompt = request.prompt.lower()
    dry_run = not request.apply
    position = _next_position(workflow)

    time_update = _plan_time_update(workflow, request.prompt, dry_run)
    if time_update:
        return time_update

    if any(keyword in prompt for keyword in ("企业微信", "企微", "wecom")):
        return [_add_node_tool("wecom", "企业微信通知", "发送企业微信通知", position, dry_run)]
    if any(keyword in prompt for keyword in ("邮件", "邮箱", "email", "mail")):
        return [_add_node_tool("email", "邮件通知", "发送邮件通知", position, dry_run)]
    if any(keyword in prompt for keyword in ("http", "api", "接口", "请求")):
        return [_add_node_tool("api", "API 请求", "发送 HTTP 请求", position, dry_run)]
    if any(keyword in prompt for keyword in ("大模型", "llm", "模型", "生成", "总结")):
        return [_add_node_tool("llm", "LLM", "调用大语言模型生成文本", position, dry_run)]
    if any(keyword in prompt for keyword in ("代码", "python", "javascript", "脚本")):
        return [_add_node_tool("code", "代码执行", "执行代码处理数据", position, dry_run)]
    if any(keyword in prompt for keyword in ("变量", "赋值")):
        return [_add_node_tool("variable", "变量赋值", "设置流程变量", position, dry_run)]
    if any(keyword in prompt for keyword in ("校验", "检查", "验证")):
        return [AgentRuntimeToolConfig(name="validate_workflow", params={})]

    return [AgentRuntimeToolConfig(name="list_nodes", params={})]


def _plan_time_update(
    workflow: dict[str, Any],
    prompt: str,
    dry_run: bool,
) -> list[AgentRuntimeToolConfig] | None:
    target_time = _extract_chinese_time(prompt)
    if not target_time:
        return None

    candidates = _find_time_related_nodes(workflow)
    if not candidates:
        return [AgentRuntimeToolConfig(name="list_nodes", params={})]

    tools: list[AgentRuntimeToolConfig] = []
    for node in candidates[:2]:
        node_id = node.get("id")
        if not node_id:
            continue
        title = str(node.get("title") or "")
        next_title = _replace_time_in_title(title, target_time["label"])
        if next_title != title:
            tools.append(
                AgentRuntimeToolConfig(
                    name="rename_node",
                    params={
                        "nodeId": node_id,
                        "title": next_title,
                        "dryRun": dry_run,
                    },
                )
            )
        tools.append(
            AgentRuntimeToolConfig(
                name="update_node_config",
                params={
                    "nodeId": node_id,
                    "config": {
                        "targetTime": target_time["label"],
                        "targetHour": target_time["hour"],
                        "targetMinute": target_time["minute"],
                        "timeCondition": target_time["condition"],
                    },
                    "merge": True,
                    "dryRun": dry_run,
                },
            )
        )

    if tools:
        tools.append(AgentRuntimeToolConfig(name="validate_workflow", params={}))
        return tools
    return None


def _find_time_related_nodes(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = workflow.get("nodes", [])
    scored: list[tuple[int, dict[str, Any]]] = []
    for node in nodes:
        node_type = str(node.get("type") or "").lower()
        title = str(node.get("title") or "")
        config_text = str(node.get("config") or "")
        haystack = f"{title} {config_text}".lower()
        score = 0
        if node_type in {"condition", "datetime", "schedule", "trigger"}:
            score += 4
        if any(keyword in haystack for keyword in ("时间", "闹钟", "提醒", "点", "小时", "minute", "hour", "time")):
            score += 3
        if node_type == "condition" and any(keyword in haystack for keyword in ("是否", "判断", "到")):
            score += 2
        if score > 0:
            scored.append((score, node))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [node for _, node in scored]


def _extract_chinese_time(prompt: str) -> dict[str, Any] | None:
    normalized = prompt.strip()
    digit_match = re.search(r"([01]?\d|2[0-3])\s*[点:：]\s*(半|[0-5]?\d分?)?", normalized)
    if digit_match:
        hour = int(digit_match.group(1))
        minute_raw = digit_match.group(2) or ""
        minute = 30 if minute_raw == "半" else int(re.sub(r"\D", "", minute_raw) or "0")
        return _time_payload(hour, minute)

    zh_digits = {
        "零": 0,
        "一": 1,
        "二": 2,
        "两": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    zh_match = re.search(r"([零一二两三四五六七八九十]{1,3})点(半)?", normalized)
    if not zh_match:
        return None
    hour = _parse_zh_hour(zh_match.group(1), zh_digits)
    minute = 30 if zh_match.group(2) else 0
    if hour is None:
        return None
    return _time_payload(hour, minute)


def _parse_zh_hour(text: str, zh_digits: dict[str, int]) -> int | None:
    if text in zh_digits:
        return zh_digits[text]
    if text == "十一":
        return 11
    if text == "十二":
        return 12
    if text.startswith("十") and len(text) == 2:
        return 10 + zh_digits.get(text[1], -10)
    if text.endswith("十") and len(text) == 2:
        return zh_digits.get(text[0], 0) * 10
    if "十" in text and len(text) == 3:
        return zh_digits.get(text[0], 0) * 10 + zh_digits.get(text[2], 0)
    return None


def _time_payload(hour: int, minute: int) -> dict[str, Any]:
    label = f"{hour}点半" if minute == 30 else f"{hour}点" if minute == 0 else f"{hour}点{minute:02d}分"
    return {
        "label": label,
        "hour": hour,
        "minute": minute,
        "condition": f"当前时间到达 {hour:02d}:{minute:02d}",
    }


def _replace_time_in_title(title: str, label: str) -> str:
    if not title:
        return f"是否到{label}？"
    next_title = re.sub(r"([零一二两三四五六七八九十]{1,3}|\d{1,2})点半?", label, title)
    next_title = re.sub(r"([01]?\d|2[0-3])[:：][0-5]\d", f"{label}", next_title)
    if next_title == title and any(keyword in title for keyword in ("时间", "闹钟", "提醒", "是否")):
        return f"{title}（{label}）"
    return next_title


def _add_node_tool(
    node_type: str,
    title: str,
    description: str,
    position: dict[str, float],
    dry_run: bool,
) -> AgentRuntimeToolConfig:
    return AgentRuntimeToolConfig(
        name="insert_node_before_end",
        params={
            "nodeType": node_type,
            "title": title,
            "description": description,
            "position": position,
            "config": _default_config_for_node(node_type),
            "dryRun": dry_run,
        },
    )


def _default_config_for_node(node_type: str) -> dict[str, Any]:
    defaults = {
        "wecom": {"recipient": "", "message": "{{input}}"},
        "email": {"recipient": "", "subject": "工作流通知", "body": "{{input}}"},
        "api": {"method": "GET", "url": "", "headers": "{}", "body": ""},
        "llm": {"prompt": "请根据上游输入生成结果。"},
        "code": {"language": "python", "code": "result = input"},
        "variable": {"variableName": "value", "value": "{{input}}"},
    }
    return defaults.get(node_type, {})


def _next_position(workflow: dict[str, Any]) -> dict[str, float]:
    nodes = workflow.get("nodes", [])
    if not nodes:
        return {"x": 120, "y": 120}
    max_x = max(float((node.get("position") or {}).get("x", 0)) for node in nodes)
    avg_y = sum(float((node.get("position") or {}).get("y", 0)) for node in nodes) / max(len(nodes), 1)
    return {"x": max_x + 220, "y": avg_y}


def _merge_workflow_diffs(diffs: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, Any] = {
        "addedNodes": [],
        "updatedNodes": [],
        "removedNodeIds": [],
        "addedEdges": [],
        "updatedEdges": [],
        "removedEdgeIds": [],
    }
    workflow_id = None
    for diff in diffs:
        if not diff:
            continue
        workflow_id = workflow_id or diff.get("workflowId")
        for key in merged:
            value = diff.get(key) or []
            if isinstance(value, list):
                merged[key].extend(value)
    if workflow_id:
        merged["workflowId"] = workflow_id
    return merged


def _build_assistant_content(content: str, tool_calls: list[Any], errors: list[str]) -> str:
    if errors:
        return f"修改失败：{errors[0]}"
    changed = [call for call in tool_calls if (call.result or {}).get("workflowDiff")]
    if changed:
        summaries = [str((call.result or {}).get("summary") or call.name) for call in changed]
        return "已完成：" + "；".join(summaries)
    return content or "我已查看当前工作流，暂未做结构修改。"
