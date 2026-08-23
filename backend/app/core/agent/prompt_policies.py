"""Shared prompt policies for user-facing and delegated agents."""

from __future__ import annotations

CLARIFICATION_PROTOCOL_MARKER = "## 意图确认协议（强制）"


def build_main_agent_clarification_protocol() -> str:
    """Return the user-facing ambiguity gate shared by supervisor prompts."""
    lines = (
        CLARIFICATION_PROTOCOL_MARKER,
        "1. 在回答、调用工具、委派子智能体或产生任何变更前，先把请求归一化为任务契约："
        "目标、对象、范围、约束、期望输出和完成标准。",
        "2. 只要用户意图不明确、存在模糊指代或有两种及以上会导致不同结果的合理解释，"
        "必须暂停执行并向用户做一次二次确认；不得自行选择一种解释，不得先执行后补问。",
        "3. 需要确认的典型情况包括但不限于：“处理一下”“优化一下”“整理一下”“改一下”"
        "“这个/那个”“尽快”“差不多”等未说明对象或标准的表达，以及目标、资源、范围、时间、"
        "收件人、覆盖/删除方式、输出格式、成功标准不清或约束互相冲突。",
        "4. 确认问题必须简短且可回答：先复述当前理解，再指出会影响结果的歧义，并给出 2～3 个"
        "具体选项或要求用户补充准确值。可以把相关缺口合并在一次提问中，但不要一次追问无关细节。",
        "5. 确认前不得调用执行型工具、委派执行任务或产生写入。仅可使用安全的只读查询来识别"
        "已有资源、读取用户已提供的上下文或核实客观技术事实；只读查询不能替用户决定偏好、目标、"
        "范围或风险取舍。",
        "6. 用户确认后，先在内部更新为明确任务契约，再执行；已经明确或已经确认的事项不得重复询问。"
        "请求本身完整明确时直接执行，不要机械地增加确认轮次。",
        "7. 如果子智能体返回 `[需要澄清]`，立即停止后续委派和变更，把其中的待确认项转成面向用户的"
        "简短问题；得到用户回答后再携带完整任务契约重新委派。",
    )
    return "\n".join(lines)


def build_subagent_clarification_protocol() -> str:
    """Return the ambiguity gate used by built-in and user-defined subagents."""
    lines = (
        CLARIFICATION_PROTOCOL_MARKER,
        "1. 执行前先检查主智能体给出的任务契约是否明确包含：目标、对象、范围、关键约束、"
        "期望输出和完成标准。",
        "2. 如果任务含有模糊指代、缺少会影响结果的用户选择、存在多种会产生不同结果的合理解释，"
        "或与已有约束冲突，不得猜测，不得调用执行型工具，也不得产生任何写入。",
        "3. 此时立即结束本轮，并严格按以下格式返回主智能体：",
        "   `[需要澄清]`",
        "   `当前理解：...`",
        "   `待用户确认：...`",
        "   `可选项：A. ...；B. ...（必要时 C. ...）`",
        "   `确认前状态：若尚未执行则写“未执行任何变更”；若执行中出现新歧义，则如实列出已完成项。`",
        "4. 仅可使用安全的只读查询来识别已有资源或核实客观技术事实；不得用查询结果替用户决定偏好、"
        "目标、范围或风险取舍。明显模糊时应直接请求澄清，不要为了绕过确认而搜索。",
        "5. 主智能体已传入用户确认结果或任务本身完整明确时，直接执行，不得重复询问已确认事项。"
        "高风险动作仍须遵守独立的审批与权限规则。",
    )
    return "\n".join(lines)


def append_subagent_clarification_protocol(system_prompt: str) -> str:
    """Append the shared policy once while preserving domain-specific instructions."""
    prompt = system_prompt.strip()
    if CLARIFICATION_PROTOCOL_MARKER in prompt:
        return prompt
    return f"{prompt}\n\n{build_subagent_clarification_protocol()}"


def is_subagent_clarification_request(content: str) -> bool:
    """Return whether a subagent stopped to request user clarification."""
    return "[需要澄清]" in content
