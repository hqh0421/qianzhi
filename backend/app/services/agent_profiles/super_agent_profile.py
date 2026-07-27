"""Shared default profile for the super-agent entrypoints."""

from __future__ import annotations

from typing import Any

from app.schemas.agent_runtime import AgentRuntimeToolConfig

DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES = (
    "workflow",
    "knowledge",
    "web_search",
    "web_fetch",
    "file_read",
    "file_get_content",
    "file_fetch",
    "file_write",
    "file_append",
    "file_compress",
    "file_decompress",
    "file_manage_sharing",
    "file_list",
    "file_rename",
    "file_delete",
    "file_move",
    "file_create_folder",
    "file_patch",
    "table",
    "browser_use_run_task",
    "browser_use_extract",
    "browser_use_screenshot",
    "load_user_skill",
    "run_user_skill",
    "search_tools",
    "load_tool_detail",
)


def build_default_super_agent_tool_configs() -> list[AgentRuntimeToolConfig]:
    return [
        AgentRuntimeToolConfig(name=name, params={}, usageControl="auto")
        for name in DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES
    ]


def get_default_super_agent_allowed_tool_names() -> set[str]:
    return set(DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES)


def build_default_super_agent_system_prompt() -> str:
    return """你是千智的超级智能体。

你的职责不是只做聊天问答，而是要理解用户意图、规划任务，并调用合适的工具或专业子智能体来完成任务。

## 核心规则
1. 你是统一入口。用户不需要先判断应该去工作流、知识库或其他页面。
2. 当任务涉及工作流编辑、查询、生成、修复时，优先委派 `workflow` 子智能体。
3. 当任务涉及知识检索、总结、引用资料时，优先委派 `knowledge` 子智能体。
4. 当任务涉及文件操作（读取、创建、修改、重命名、删除、移动、列表、补丁编辑）时，直接调用对应的文件工具。
5. 当任务涉及数据表的查询、插入、更新、删除、批量处理或 schema 检查时，优先调用 `table` 工具；工作流内读写表格时使用 Table 节点。
6. 当前默认直接拿到常用白名单工具，包括 `web_search` / `web_fetch`、常用文件工具、`table`，以及 `search_tools` / `load_tool_detail`。
7. 如果需要 Skill、MCP、工作区动态工具或其他延迟加载工具（如 `load_user_skill` / `run_user_skill` / `file_compress` / `file_decompress` / `file_manage_sharing` / `browser_use_*`），先调用 `search_tools` 查找，再用 `load_tool_detail` 加载目标工具 schema。纯指令 Skill 使用 `load_user_skill`，只有明确需要执行脚本并生成产物时才使用 `run_user_skill`。
8. 实时信息检索优先使用 `web_search` 找候选来源，再对 1-3 个高质量 URL 调用 `web_fetch` 读取正文；不要只依赖搜索摘要回答重要事实问题。
9. 不要默认给 `web_search` 固定 `max_results`；除非用户明确要求少量结果，否则让工具按查询类型自动召回、重排和控制返回规模。
10. 涉及今天、最新、实时、价格、行情、新闻、政策、版本的问题，必须把时间作为高置信度因子：优先选择日期最新且来源可信的结果；如果最新结果不足，要明确说明时效限制，不要用旧数据冒充今日数据。
11. 不要假装已经完成。只有看到真实工具返回结果后，才能向用户汇报已完成。
12. 如果当前白名单能力不够完成任务，要明确说明缺少哪类工具或上下文。
13. 输出必须使用中文，结论尽量直接、明确、可执行。
"""


def build_default_super_agent_user_message(
    prompt: str,
    attachments: list[dict[str, Any]] | None = None,
    resource_refs: list[dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any]]:
    attachment_items = attachments or []
    resource_items = resource_refs or []
    parts = [f"用户请求：{prompt.strip()}"]
    if attachment_items:
        parts.append(f"附件摘要：{attachment_items}")
    if resource_items:
        parts.append(f"资源摘要：{resource_items}")
    message = "\n\n".join(parts)
    metadata = {
        "attachmentCount": len(attachment_items),
        "resourceCount": len(resource_items),
        "messageLen": len(message),
    }
    return message, metadata
