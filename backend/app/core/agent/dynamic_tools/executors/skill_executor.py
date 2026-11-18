"""Skill 工具执行器。

支持三种 Skill 内容来源：
1. 内联 content: 直接在 tool config 中提供 prompt 文本
2. 文件路径 filePath: 从工作区文件系统中加载 .md 文件
3. 数据库 Skill: 通过 load_user_skill 工具从 workspace_skills 表加载

增强特性：
- 参数替换：Skill 内容中 {{paramName}} 占位符自动替换为 payload 中的值
- YAML frontmatter 解析：支持 .md 文件的 --- YAML frontmatter --- 格式
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.core.agent.dynamic_tools.executors.common import (
    first_non_empty,
    parse_json_like,
    render_value,
    resolve_workspace_file,
)
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.dynamic_tools.skill")

# ---------------------------------------------------------------------------
# Frontmatter 解析
# ---------------------------------------------------------------------------

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# 简易 YAML 解析（不依赖 PyYAML，只解析顶层 key: value）
# 支持 key 中包含连字符（如 allowed-tools）
_SIMPLE_YAML_RE = re.compile(r"^([a-zA-Z_][a-zA-Z0-9_-]*)\s*:\s*(.*?)\s*$", re.MULTILINE)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """解析 markdown 文件的 YAML frontmatter。

    返回 (metadata, body) 元组。
    如果没有 frontmatter，返回 ({}, text)。
    """
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    frontmatter_text = match.group(1)
    body = text[match.end():]

    metadata: dict[str, str] = {}
    for line in frontmatter_text.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        kv_match = _SIMPLE_YAML_RE.match(line)
        if kv_match:
            key = kv_match.group(1).strip()
            value = kv_match.group(2).strip().strip('"').strip("'")
            metadata[key] = value

    return metadata, body


def extract_skill_params(text: str) -> set[str]:
    """从 skill 文本中提取所有 {{paramName}} 占位符。"""
    return set(re.findall(r"\{\{(\w+)\}\}", text))


def apply_skill_params(text: str, params: dict[str, Any]) -> str:
    """将 skill 文本中的 {{paramName}} 替换为实际值。

    支持嵌套 payload 访问：{{payload.field}} 会从 params['payload'] 中取值。
    未提供的参数保留原样。
    """
    def _replace(match: re.Match) -> str:
        param_name = match.group(1)
        # 直接匹配
        if param_name in params:
            value = params[param_name]
            return "" if value is None else str(value)
        # 嵌套访问: {{payload.field}}
        if "." in param_name:
            parts = param_name.split(".", 1)
            if parts[0] in params and isinstance(params[parts[0]], dict):
                nested = params[parts[0]].get(parts[1])
                return "" if nested is None else str(nested)
        return match.group(0)  # 保留原样

    return re.sub(r"\{\{(\w+(?:\.\w+)?)\}\}", _replace, text)


# ---------------------------------------------------------------------------
# Skill entry resolution
# ---------------------------------------------------------------------------

def _normalize_skill_entry(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict):
        return dict(entry)
    if isinstance(entry, str):
        return {"content": entry}
    return {}


def _resolve_skill_entry(
    tool_config: dict[str, Any],
    payload: dict[str, Any],
) -> tuple[str | None, dict[str, Any]]:
    """从 tool_config 中解析 skill 条目。

    支持 tool_config.skills 字典（按名称索引）或直接使用 tool_config 作为 skill 定义。
    """
    requested_name = payload.get("skill_name") or payload.get("skillName") or payload.get("name")
    skills = tool_config.get("skills")
    if isinstance(skills, dict):
        if requested_name:
            entry = _normalize_skill_entry(skills.get(str(requested_name)))
            if entry:
                return str(requested_name), entry
        # skills 字典存在但找不到对应条目 → 返回空
        return str(requested_name or "skill"), {}
    # 没有 skills 字典，使用 tool_config 本身作为 skill 定义
    entry = _normalize_skill_entry(tool_config)
    fallback_name = str(requested_name or tool_config.get("name") or "skill")
    return fallback_name, entry


def _load_skill_content(entry: dict[str, Any], payload: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
    """加载 skill 内容，返回 (content, source, metadata)。

    优先级: inline content > filePath > path
    """
    # 内联内容
    if entry.get("content") not in (None, ""):
        raw = entry.get("content")
        metadata, body = parse_frontmatter(raw)
        return body, "inline", metadata

    # 文件路径
    file_path = entry.get("filePath") or entry.get("file_path") or entry.get("path")
    if file_path not in (None, ""):
        workspace_id = first_non_empty(payload, "workspaceId", "workspace_id")
        resolved = resolve_workspace_file(
            str(render_value(file_path, payload)),
            workspace_id=str(workspace_id) if workspace_id else None,
        )
        raw = Path(resolved).read_text(encoding="utf-8")
        metadata, body = parse_frontmatter(raw)
        return body, str(resolved), metadata

    raise ValueError("skill config requires content or filePath")


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

async def execute_skill_tool(
    tool_name: str,
    tool_config: dict[str, Any],
    payload: dict[str, Any],
) -> AgentToolExecutionResult:
    """执行 Skill 工具。

    流程：
    1. 解析 skill 条目（按名称或默认）
    2. 加载 skill 内容（内联或文件）
    3. 解析 YAML frontmatter（如有）
    4. 渲染模板变量 {{param}}
    5. 返回渲染后的 skill 内容
    """
    try:
        skill_name, entry = _resolve_skill_entry(tool_config, payload)
        if not entry:
            return AgentToolExecutionResult(
                ok=False,
                summary="动态 Skill 未找到对应定义",
                errors=[f'skill "{skill_name or tool_name}" not found'],
            )

        content, source, metadata = _load_skill_content(entry, payload)

        # 提取参数并渲染
        available_params = extract_skill_params(content)
        if available_params:
            content = apply_skill_params(content, payload)

        rendered = content
        parsed_extra_meta = (
            parse_json_like(entry.get("metadata"))
            if entry.get("metadata") not in (None, "")
            else {}
        )
        merged_metadata = {**metadata, **(parsed_extra_meta if isinstance(parsed_extra_meta, dict) else {})}

        logger.info(
            "Execute skill tool: tool=%s skill=%s source=%s params=%s",
            tool_name, skill_name, source, sorted(available_params) if available_params else [],
        )

        return AgentToolExecutionResult(
            ok=True,
            summary=f"已加载 Skill: {skill_name or tool_name}",
            data={
                "skillName": skill_name or tool_name,
                "source": source,
                "content": rendered,
                "metadata": merged_metadata,
                "params": sorted(available_params) if available_params else [],
            },
        )
    except Exception as exc:
        logger.exception("Dynamic skill tool execution failed: tool=%s", tool_name)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"动态 Skill 执行失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )
