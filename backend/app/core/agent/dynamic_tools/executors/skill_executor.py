from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.agent.dynamic_tools.executors.common import parse_json_like, render_value, resolve_workspace_file
from app.core.agent.tools.registry import AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.dynamic_tools.skill")


def _normalize_skill_entry(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict):
        return dict(entry)
    if isinstance(entry, str):
        return {"content": entry}
    return {}


def _resolve_skill_entry(tool_config: dict[str, Any], payload: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    requested_name = payload.get("skill_name") or payload.get("skillName") or payload.get("name")
    skills = tool_config.get("skills")
    if isinstance(skills, dict) and requested_name:
        entry = _normalize_skill_entry(skills.get(str(requested_name)))
        if entry:
            return str(requested_name), entry
    entry = _normalize_skill_entry(tool_config)
    fallback_name = str(requested_name or tool_config.get("name") or "skill")
    return fallback_name, entry


def _load_skill_content(entry: dict[str, Any], payload: dict[str, Any]) -> tuple[str, str]:
    if entry.get("content") not in (None, ""):
        return str(render_value(entry.get("content"), payload)), "inline"

    file_path = entry.get("filePath") or entry.get("file_path") or entry.get("path")
    if file_path not in (None, ""):
        resolved = resolve_workspace_file(str(render_value(file_path, payload)))
        content = Path(resolved).read_text(encoding="utf-8")
        return content, str(resolved)

    raise ValueError("skill config requires content or filePath")


async def execute_skill_tool(tool_name: str, tool_config: dict[str, Any], payload: dict[str, Any]) -> AgentToolExecutionResult:
    try:
        skill_name, entry = _resolve_skill_entry(tool_config, payload)
        if not entry:
            return AgentToolExecutionResult(
                ok=False,
                summary="动态 Skill 未找到对应定义",
                errors=[f'skill "{skill_name or tool_name}" not found'],
            )

        content, source = _load_skill_content(entry, payload)
        rendered = render_value(content, payload)
        parsed_metadata = parse_json_like(entry.get("metadata")) if entry.get("metadata") not in (None, "") else {}
        logger.info("Execute dynamic skill tool: tool=%s skill=%s source=%s", tool_name, skill_name, source)
        return AgentToolExecutionResult(
            ok=True,
            summary=f'已加载 Skill: {skill_name or tool_name}',
            data={
                "skillName": skill_name or tool_name,
                "source": source,
                "content": rendered,
                "metadata": parsed_metadata if isinstance(parsed_metadata, dict) else {},
            },
        )
    except Exception as exc:
        logger.exception("Dynamic skill tool execution failed: tool=%s", tool_name)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"动态 Skill 执行失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )
