"""工作流服务：管理工作流的生成、持久化和执行。"""

import asyncio
import time
import uuid

from app.libs.logging import get_logger

logger = get_logger("service.workflow")


# 内存存储（后续迁移到数据库）
_workflows: list[dict] = []


def list_workflows() -> list[dict]:
    """获取所有工作流。"""
    return _workflows


def get_workflow(workflow_id: str) -> dict | None:
    """获取单个工作流。"""
    for wf in _workflows:
        if wf["id"] == workflow_id:
            return wf
    return None


def save_workflow(workflow: dict) -> dict:
    """保存工作流（覆盖已有）。"""
    global _workflows
    _workflows = [wf for wf in _workflows if wf["id"] != workflow["id"]]
    _workflows.insert(0, workflow)
    _workflows = _workflows[:50]
    return workflow


def create_fallback_workflow(prompt: str) -> dict:
    """规则兜底生成工作流（不依赖模型）。"""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    wf_id = f"wf_{int(time.time() * 1000)}"
    topic = prompt.strip() or "智能体任务"

    name = "智能任务执行工作流"
    if "小红书" in topic or "抖音" in topic:
        name = "内容种草生成工作流"
    elif "会议" in topic:
        name = "会议纪要整理工作流"
    elif "简历" in topic:
        name = "简历优化工作流"
    elif "客户" in topic or "回复" in topic:
        name = "客户自动回复工作流"

    workflow = {
        "id": wf_id,
        "name": name,
        "description": f"根据自然语言需求生成的初版工作流：{topic}",
        "prompt": topic,
        "nodes": [
            {
                "id": "schedule",
                "type": "schedule",
                "title": "计划触发",
                "description": "按计划或手动触发工作流。",
                "config": {},
                "position": {"x": 60, "y": 160},
            },
            {
                "id": "input",
                "type": "input",
                "title": "整理输入",
                "description": "提取目标、背景、约束和期望输出。",
                "config": {"outputKey": "brief"},
                "position": {"x": 300, "y": 160},
            },
            {
                "id": "llm_plan",
                "type": "llm",
                "title": "生成方案",
                "description": "调用模型生成结构化方案。",
                "config": {
                    "prompt": f"你是千智工作流节点。请根据用户输入完成任务：{topic}。先给出清晰结构，再给出可直接使用的结果。"
                },
                "position": {"x": 540, "y": 160},
            },
            {
                "id": "output",
                "type": "output",
                "title": "输出结果",
                "description": "汇总前序节点结果，返回给用户。",
                "config": {"template": "输出最终可用结果，并列出下一步建议。"},
                "position": {"x": 780, "y": 160},
            },
        ],
        "edges": [
            {"id": "e_schedule_input", "source": "schedule", "target": "input"},
            {"id": "e_input_llm_plan", "source": "input", "target": "llm_plan"},
            {"id": "e_llm_plan_output", "source": "llm_plan", "target": "output"},
        ],
        "createdAt": now,
        "updatedAt": now,
    }
    return workflow


async def generate_workflow(prompt: str, model_config=None) -> dict:
    """自然语言生成工作流。"""
    logger.info("Generating workflow: prompt=%s", prompt[:100])

    if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
        logger.info("Using model to generate: provider=%s model=%s", model_config.provider_id, model_config.model)
        from app.core.model.openai_provider import create_provider

        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
        )
        try:
            response = await asyncio.wait_for(provider.chat_completion(
                model=model_config.model,
                messages=[
                    {
                        "role": "system",
                        "content": "\n".join([
                            "你是千智平台的工作流生成器。",
                            "根据用户需求生成一个简单、可执行的工作流 JSON。",
                            "只输出 JSON，不要 markdown，不要解释。",
                            'JSON 字段：name, description, nodes, edges。',
                            "type 只能是 trigger, schedule, webhook, input, llm, tool, http, code, knowledge, condition, email, transform, output。",
                            "至少包含一个触发节点、一个处理节点、一个输出节点。",
                        ]),
                    },
                    {"role": "user", "content": f"用户需求：{prompt}"},
                ],
                temperature=0.2,
                max_tokens=900,
            ), timeout=12.0)
            import json

            cleaned = response.text.strip().removeprefix("```json").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            if "name" in parsed and "nodes" in parsed and "edges" in parsed:
                now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                parsed["id"] = f"wf_{int(time.time() * 1000)}"
                parsed["prompt"] = prompt
                parsed["createdAt"] = now
                parsed["updatedAt"] = now
                result = save_workflow(parsed)
                logger.info("Model-generated workflow: id=%s name=%s nodes=%d", result["id"], result["name"], len(result.get("nodes", [])))
                return result
            else:
                logger.warning("Model output missing required fields, falling back to rule-based")
        except Exception as e:
            logger.warning("Model generation failed: %r, falling back to rule-based", e)

    logger.info("Using rule-based fallback generation")
    workflow = create_fallback_workflow(prompt)
    result = save_workflow(workflow)
    logger.info("Fallback workflow: id=%s name=%s nodes=%d", result["id"], result["name"], len(result.get("nodes", [])))
    return result


async def run_workflow(workflow_id: str, input_text: str, model_config=None) -> dict:
    """执行工作流：顺序执行各节点。"""
    workflow = get_workflow(workflow_id)
    if not workflow:
        logger.error("Workflow %s not found", workflow_id)
        raise ValueError(f"工作流 {workflow_id} 不存在")

    started_at = time.time()
    steps = []
    step_outputs: dict[str, str] = {}
    total_tokens = 0

    ordered_nodes = workflow["nodes"]
    logger.info("Running workflow: id=%s name=%s nodes=%d", workflow_id, workflow["name"], len(ordered_nodes))

    for i, node in enumerate(ordered_nodes):
        logger.info("  [%d/%d] Executing node: id=%s type=%s title=%s", i + 1, len(ordered_nodes), node["id"], node["type"], node["title"])
        output = await _execute_node(node, input_text, step_outputs, workflow, model_config)
        step_outputs[node["id"]] = output
        step_tokens = max(1, len(output) // 2)
        total_tokens += step_tokens
        logger.info("  [%d/%d] Node done: outputLen=%d", i + 1, len(ordered_nodes), len(output))

        steps.append({
            "nodeId": node["id"],
            "title": node["title"],
            "type": node["type"],
            "status": "succeeded",
            "output": output,
        })

    final_output = step_outputs.get(ordered_nodes[-1]["id"], "") if ordered_nodes else ""
    duration_ms = int((time.time() - started_at) * 1000)
    logger.info("Workflow done: id=%s steps=%d tokens=%d duration=%dms", workflow_id, len(steps), total_tokens, duration_ms)

    return {
        "id": f"wfr_{int(time.time() * 1000)}",
        "workflowId": workflow_id,
        "workflowName": workflow["name"],
        "status": "succeeded",
        "input": input_text,
        "output": final_output,
        "steps": steps,
        "model": model_config.model if model_config else "mock",
        "tokens": total_tokens,
        "durationMs": int((time.time() - started_at) * 1000),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


async def _execute_node(node: dict, user_input: str, step_outputs: dict, workflow: dict, model_config) -> str:
    """执行单个节点。"""
    node_type = node["type"]

    if node_type in ("trigger", "schedule", "webhook"):
        return f"收到用户输入：{user_input}"

    if node_type == "input":
        return f"任务：{user_input}\n工作流：{workflow['name']}"

    if node_type in ("transform", "code"):
        upstream = _get_upstream(node["id"], step_outputs, workflow)
        return f"{node['title']}：{upstream or user_input}\n{node.get('config', {}).get('template', '已完成结构整理。')}"

    if node_type == "condition":
        return f"{node['title']}：条件检查通过。"

    if node_type == "http":
        return f"{node['title']}：接口请求节点已完成模拟请求。"

    if node_type == "knowledge":
        return f"{node['title']}：已完成知识检索模拟。"

    if node_type == "tool":
        return f"{node['title']}：工具调用已完成。"

    if node_type == "email":
        return f"{node['title']}：邮件节点已准备发送内容。"

    if node_type == "output":
        upstream = _get_upstream(node["id"], step_outputs, workflow)
        return upstream or user_input

    # LLM 节点
    if node_type == "llm":
        upstream = _get_upstream(node["id"], step_outputs, workflow)
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider

            provider = create_provider(model_config.provider_id, model_config.base_url, model_config.api_key)
            try:
                response = await provider.chat_completion(
                    model=model_config.model,
                    messages=[
                        {
                            "role": "system",
                            "content": f"你正在执行千智工作流节点「{node['title']}」。\n{node.get('config', {}).get('prompt', '')}",
                        },
                        {
                            "role": "user",
                            "content": f"用户输入：{user_input}" + (f"\n上游输出：{upstream}" if upstream else ""),
                        },
                    ],
                    temperature=model_config.temperature,
                    max_tokens=model_config.max_tokens,
                )
                return response.text
            except Exception as e:
                return f"模型调用失败：{str(e)[:200]}"

        return f"## {node['title']}\n基于输入「{user_input}」生成结果：\n{upstream or '暂无上游内容'}"

    return f"{node['title']}：节点执行完成。"


def _get_upstream(node_id: str, step_outputs: dict, workflow: dict) -> str:
    """获取节点的上游输出。"""
    upstream_ids = [
        edge["source"]
        for edge in workflow.get("edges", [])
        if edge["target"] == node_id
    ]
    return "\n\n".join(filter(None, [step_outputs.get(sid, "") for sid in upstream_ids]))
