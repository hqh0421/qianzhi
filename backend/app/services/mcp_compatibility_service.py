"""Fail-closed compatibility checks for managed upstream MCP servers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from app.core.agent.mcp_client import McpServerInfo, McpToolInfo

SUPPORTED_MCP_PROTOCOL_VERSIONS = frozenset({"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"})


@dataclass(frozen=True)
class McpCompatibilityReport:
    server_name: str
    server_version: str
    protocol_version: str
    resolved_tools: dict[str, str]
    discovered_tool_count: int

    def sanitized(self) -> dict[str, object]:
        return {
            "serverName": self.server_name,
            "serverVersion": self.server_version,
            "protocolVersion": self.protocol_version,
            "resolvedTools": dict(self.resolved_tools),
            "discoveredToolCount": self.discovered_tool_count,
        }


def check_mcp_compatibility(
    server_info: McpServerInfo,
    tools: Sequence[McpToolInfo],
    required_tools: Mapping[str, Iterable[str]],
) -> McpCompatibilityReport:
    protocol = str(server_info.protocol_version or "").strip()
    if protocol not in SUPPORTED_MCP_PROTOCOL_VERSIONS:
        raise ValueError("上游 MCP 协议版本不在受支持范围内，请先完成兼容评估")
    by_name = {tool.name: tool for tool in tools if tool.name}
    resolved: dict[str, str] = {}
    for semantic_name, aliases in required_tools.items():
        selected = next((name for name in aliases if name in by_name), "")
        if not selected:
            raise ValueError(f"上游 MCP 缺少受管工具：{semantic_name}")
        schema = by_name[selected].input_schema
        if not isinstance(schema, dict) or schema.get("type", "object") != "object":
            raise ValueError(f"上游 MCP 工具参数契约不兼容：{semantic_name}")
        resolved[semantic_name] = selected
    return McpCompatibilityReport(
        str(server_info.name or ""), str(server_info.version or ""), protocol, resolved, len(by_name)
    )
