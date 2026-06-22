"""Agent 服务：管理 Agent 定义和执行。"""

import time

from app.libs.logging import get_logger
from app.schemas.agent import AgentInput

logger = get_logger("service.agent")


# Agent 静态定义（后续迁移到数据库）
AGENT_DEFINITIONS: dict[str, dict] = {
    "xhs-copywriter": {
        "id": "xhs-copywriter",
        "name": "小红书 / 抖音文案助手",
        "priority": "P0",
        "audience": "商家 / 博主 / 运营团队",
        "promise": "把产品卖点变成可直接发布的种草内容。",
        "example": "为一家杭州咖啡店生成 10 条小红书种草文案，突出安静办公和手冲咖啡。",
    },
    "meeting-notes": {
        "id": "meeting-notes",
        "name": "会议纪要助手",
        "priority": "P0",
        "audience": "企业团队 / 项目负责人",
        "promise": "把会议内容整理成结论、待办、负责人和风险。",
        "example": "整理这段会议记录，输出项目结论、待办事项、负责人和截止时间。",
    },
    "resume-polish": {
        "id": "resume-polish",
        "name": "简历优化助手",
        "priority": "P1",
        "audience": "求职者 / 学生",
        "promise": "把普通经历改成更清晰、更有结果感的简历表达。",
        "example": "把这段运营实习经历优化成适合新媒体运营岗位的简历描述。",
    },
    "local-review": {
        "id": "local-review",
        "name": "探店文案助手",
        "priority": "P1",
        "audience": "本地生活商家 / 达人",
        "promise": "把店铺信息变成自然、不生硬的点评风格内容。",
        "example": "输入店名和特色，生成大众点评风格评价，突出环境和性价比。",
    },
    "mood-companion": {
        "id": "mood-companion",
        "name": "情绪树洞",
        "priority": "P2",
        "audience": "个人用户",
        "promise": "给用户一个有边界、不过度承诺的情绪回应。",
        "example": "今天被老板批评了，帮我整理情绪，并给我一个今晚能做的小行动。",
    },
}


def list_agents() -> list[dict]:
    """获取所有 Agent 定义。"""
    return list(AGENT_DEFINITIONS.values())


def get_agent(agent_id: str) -> dict | None:
    """获取单个 Agent 定义。"""
    return AGENT_DEFINITIONS.get(agent_id)


def build_system_prompt(agent: dict) -> str:
    """构建 Agent 系统提示词。"""
    return "\n".join([
        f"你是千智平台的「{agent['name']}」。",
        f"面向用户：{agent['audience']}。",
        f"承诺：{agent['promise']}",
        "请直接输出可用结果，结构清晰，避免空泛解释。",
        "如果用户信息不足，请先基于已有信息给出可执行版本，并列出需要补充的信息。",
        "输出必须使用中文。",
    ])


def build_user_prompt(input_data: AgentInput) -> str:
    """构建 Agent 用户提示词。"""
    return "\n".join([
        f"任务：{input_data.goal}",
        f"补充信息：{input_data.context or '暂无'}",
        f"输出风格：{input_data.tone or '默认'}",
    ])


async def run_agent(
    agent_id: str,
    input_data: AgentInput,
    model_config=None,
) -> dict:
    """执行 Agent：调用模型并返回结果。"""
    agent = get_agent(agent_id)
    if not agent:
        raise ValueError(f"Agent {agent_id} 不存在")

    started_at = time.time()

    if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
        logger.info("Running with real model: provider=%s model=%s", model_config.provider_id, model_config.model)
        from app.core.model.openai_provider import create_provider

        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        response = await provider.chat_completion(
            model=model_config.model,
            messages=[
                {"role": "system", "content": build_system_prompt(agent)},
                {"role": "user", "content": build_user_prompt(input_data)},
            ],
            temperature=model_config.temperature,
            max_tokens=model_config.max_tokens,
        )
        output = response.text
        tokens = response.input_tokens + response.output_tokens
        logger.info("Real model done: tokens=%d", tokens)
    else:
        logger.info("Running with mock output")
        output = _mock_output(agent_id, input_data)
        tokens = max(680, min(2200, len(input_data.goal) * 7))

    duration_ms = int((time.time() - started_at) * 1000)
    logger.info("Agent %s completed: tokens=%d duration=%dms", agent_id, tokens, duration_ms)

    return {
        "id": f"run_{int(time.time() * 1000)}",
        "agentId": agent_id,
        "agentName": agent["name"],
        "input": {"goal": input_data.goal, "context": input_data.context, "tone": input_data.tone},
        "output": output,
        "status": "succeeded",
        "model": model_config.model if model_config else "mock-deepseek-chat",
        "tokens": tokens,
        "costCents": max(1, tokens * 2 // 1000),
        "durationMs": duration_ms,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _mock_output(agent_id: str, input_data: AgentInput) -> str:
    """生成 Mock 输出。"""
    sections = {
        "xhs-copywriter": ("爆款角度", "可发布文案", "标签建议", "转化提醒"),
        "meeting-notes": ("会议结论", "待办事项", "风险提醒", "下一步"),
        "resume-polish": ("优化版本", "量化建议", "关键词补齐", "面试追问"),
        "local-review": ("点评正文", "亮点提炼", "适合人群", "发布建议"),
        "mood-companion": ("情绪回应", "事实拆分", "今晚小行动", "边界提醒"),
    }
    s = sections.get(agent_id, ("分析", "结果", "建议", "备注"))
    goal = input_data.goal.strip()
    tone = input_data.tone or "默认"

    return (
        f"已按「{tone}」风格处理：{goal}\n\n"
        f"## {s[0]}\n核心分析已完成，基于输入信息提取关键要素。\n\n"
        f"## {s[1]}\n已生成可直接使用的内容，结构清晰，可复制使用。\n\n"
        f"## {s[2]}\n补充完善建议：可根据实际场景微调细节。\n\n"
        f"## {s[3]}\n本次为 MVP 模拟输出，后续将接入真实模型 Provider。"
    )
