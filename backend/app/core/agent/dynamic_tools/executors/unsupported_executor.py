from __future__ import annotations

from app.core.agent.tools.registry import AgentToolExecutionResult


async def execute_unsupported_tool(tool_type: str) -> AgentToolExecutionResult:
    return AgentToolExecutionResult(
        ok=False,
        summary=f"{tool_type} 动态工具已注册，但后端执行器尚未接入",
        errors=[f"{tool_type} dynamic executor is not implemented yet"],
    )
