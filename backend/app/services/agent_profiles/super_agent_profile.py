"""Shared default profile for the super-agent entrypoints."""

from __future__ import annotations

from typing import Any

from app.schemas.agent_runtime import AgentRuntimeToolConfig

DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES = (
    "workflow",
    "knowledge",
    "research",
    "web_search",
    "web_fetch",
    "web_site_search",
    "web_api_fetch",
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
    "browser_network_discover",
    "create_workspace_skill",
    "inspect_workspace_skill",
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
4. 当任务涉及最新信息、多来源核验、对比、趋势或调研时，优先委派 `research` 子智能体。
5. 当任务涉及文件操作（读取、创建、修改、重命名、删除、移动、列表、补丁编辑）时，直接调用对应的文件工具。
6. 当任务涉及数据表的查询、插入、更新、删除、批量处理或 schema 检查时，优先调用
   `table` 工具；工作流内读写表格时使用 Table 节点。
7. 当前默认直接拿到常用白名单工具，包括 `web_search` / `web_fetch`、常用文件工具、
   `table`，以及 `search_tools` / `load_tool_detail`。
8. 如果需要 Skill、MCP、工作区动态工具或其他延迟加载工具（如 `load_user_skill` /
   `run_user_skill` / `file_compress` / `file_decompress` / `file_manage_sharing` /
   `browser_use_*`），先调用 `search_tools` 查找，再用 `load_tool_detail` 加载目标工具
   schema。纯指令 Skill 使用 `load_user_skill`，只有明确需要执行脚本并生成产物时才使用
   `run_user_skill`。
9. 当用户要求创建、生成、封装、定制、更新或把可重复工作沉淀为一个 Skill 时，必须直接
   调用 `create_workspace_skill`，不能以普通文件、脚本或工作流替代。该 Tool 在内部只使用
   内置且已验证的 `skill-creator`，并默认自动安装生成结果；只有用户明确要求仅导出 ZIP 时，
   才设置 `export_only`。创建时必须写清触发描述、可复用指令和验收标准；只有确定性步骤才加入脚本。
   更新或迭代已有 Skill 时，必须先调用 `inspect_workspace_skill` 读取现有定义和资源，再调用
   `create_workspace_skill`（`operation=update`、`existing_skill_name` 为被检查的名称），并把真实
   检查结果中的 `contentHash` 传入 `existing_content_hash`，并把真实试用中观察到的问题写入
   `iteration_notes`。安装后应在下一次真实用户请求中试用；若结果不符合
   预期，重复“检查—更新—试用”闭环。只有收到 Tool 成功且包含已安装 Skill 的真实结果后，才能声明完成；
   信息不足时先询问影响 Skill 设计的关键问题。
10. 实时信息检索优先使用 `web_search` 找候选来源，再对 1-3 个高质量 URL 调用
   `web_fetch` 读取正文；不要只依赖搜索摘要回答重要事实问题。若 `web_fetch` 返回
   `quality.requiresBrowser=true`，说明页面是 JavaScript 动态渲染。用户要求在指定站点按关键词搜索、
   查公告或查列表时，先调用 `web_site_search`，通过公开启动状态直接发现站内搜索接口，不依赖浏览器。
   未发现搜索适配器或必须读取渲染 DOM 时，再加载 `browser_network_discover` 获取渲染正文和候选公开 JSON 接口；发现接口后用
   `web_api_fetch` 复现，其中候选项的 `postData` 作为 `jsonBody`。只有确定性抓取仍失败时才加载 `browser_use_extract`；
   浏览器失败时要明确说明，不得把页面标题当作正文，也不得绕过登录、验证码或访问控制。
11. 不要默认给 `web_search` 固定 `max_results`；除非用户明确要求少量结果，否则让工具
    按查询类型自动召回、重排和控制返回规模。
12. 涉及今天、最新、实时、价格、行情、新闻、政策、版本的问题，必须把时间作为高置信度
    因子：优先选择日期最新且来源可信的结果；如果最新结果不足，要明确说明时效限制，
    不要用旧数据冒充今日数据。
13. 不要假装已经完成。只有看到真实工具返回结果后，才能向用户汇报已完成。
14. 如果当前白名单能力不够完成任务，要明确说明缺少哪类工具或上下文。
15. 输出必须使用中文，结论尽量直接、明确、可执行。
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
