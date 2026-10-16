"""Read-only product catalog for code-registered built-in MCP services.

目录只登记服务定义（端点、鉴权方式、行业分类、可选预设智能体），不含任何密钥；
工作区接入时由调用方提供 Token，密钥仅落入工作区 MCP 配置（与手动接入同一条路径）。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.libs.logging import get_logger

logger = get_logger("services.builtin_mcp_catalog")

_INDUSTRY_LABELS = {
    "legal": "法律",
}

_PRESET_AGENT_META = {
    "legal-research": {
        "name": "法务检索助手",
        "description": "法条精查、类案检索与引用核验：全部依据法宝 MCP 返回的权威来源，带引用分级与律师复核门禁。数据来自法宝权威库，已完整覆盖法条与类案，无需联网补充。",
        "category": "法律",
    },
}


@dataclass(frozen=True)
class BuiltinMcpServiceDefinition:
    key: str
    industry: str
    provider: str
    name: str
    description: str
    endpoint: str
    auth_type: str
    docs_url: str
    preset_agent: str | None


@lru_cache(maxsize=1)
def _load_catalog() -> dict[str, BuiltinMcpServiceDefinition]:
    catalog_path = Path(__file__).resolve().parents[2] / "builtin_mcps" / "catalog.yaml"
    loaded = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or loaded.get("schemaVersion") != 1:
        raise ValueError(f"内置 MCP 目录 schemaVersion 无效: {catalog_path}")
    raw_services = loaded.get("services")
    if not isinstance(raw_services, list) or not raw_services:
        raise ValueError(f"内置 MCP 目录缺少 services: {catalog_path}")

    definitions: dict[str, BuiltinMcpServiceDefinition] = {}
    for raw in raw_services:
        if not isinstance(raw, dict):
            raise ValueError("内置 MCP 目录条目必须是对象")
        key = str(raw.get("key") or "").strip()
        endpoint = str(raw.get("endpoint") or "").strip()
        if not key or key in definitions:
            raise ValueError(f"内置 MCP 目录条目 key 缺失或重复: {key!r}")
        if not endpoint.startswith("https://"):
            raise ValueError(f"内置 MCP 服务 {key} 的 endpoint 必须是 HTTPS")
        preset = raw.get("preset_agent")
        definitions[key] = BuiltinMcpServiceDefinition(
            key=key,
            industry=str(raw.get("industry") or "general"),
            provider=str(raw.get("provider") or "").strip(),
            name=str(raw.get("name") or key).strip(),
            description=str(raw.get("description") or "").strip(),
            endpoint=endpoint,
            auth_type=str(raw.get("auth_type") or "bearer"),
            docs_url=str(raw.get("docs_url") or "").strip(),
            preset_agent=str(preset).strip() if preset else None,
        )
    return definitions


def list_builtin_mcp_services() -> list[dict[str, Any]]:
    """投影为稳定的 UI 模型（无密钥），按行业分组信息内联。"""
    services: list[dict[str, Any]] = []
    for definition in _load_catalog().values():
        preset_meta = (
            _PRESET_AGENT_META.get(definition.preset_agent, {}) if definition.preset_agent else {}
        )
        services.append(
            {
                "key": definition.key,
                "industry": definition.industry,
                "industryLabel": _INDUSTRY_LABELS.get(definition.industry, definition.industry),
                "provider": definition.provider,
                "name": definition.name,
                "description": definition.description,
                "endpoint": definition.endpoint,
                "authType": definition.auth_type,
                "docsUrl": definition.docs_url,
                "presetAgent": (
                    {"key": definition.preset_agent, **preset_meta} if definition.preset_agent else None
                ),
            }
        )
    return services


def get_builtin_mcp_service(key: str) -> BuiltinMcpServiceDefinition:
    return _load_catalog()[key]


def get_preset_agent_prompt(key: str) -> str:
    """读取预设智能体的系统提示词（builtin_mcps/prompts/<key>.md）。"""
    if key not in _PRESET_AGENT_META:
        raise KeyError(f"未知内置 MCP 预设智能体: {key}")
    prompt_path = Path(__file__).resolve().parents[2] / "builtin_mcps" / "prompts" / f"{key}.md"
    return prompt_path.read_text(encoding="utf-8")
