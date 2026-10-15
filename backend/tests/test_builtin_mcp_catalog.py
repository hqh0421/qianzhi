"""内置 MCP 目录（builtin_mcp_catalog_service）的产品契约。"""

import pytest

from app.services.builtin_mcp_catalog_service import (
    get_builtin_mcp_service,
    get_preset_agent_prompt,
    list_builtin_mcp_services,
)


def test_builtin_mcp_catalog_loads_services_with_industry():
    services = list_builtin_mcp_services()
    assert len(services) >= 9
    assert all(service["industry"] == "legal" for service in services)
    assert {service["industryLabel"] for service in services} == {"法律"}
    keys = [service["key"] for service in services]
    assert len(keys) == len(set(keys))
    for service in services:
        assert service["endpoint"].startswith("https://")
        assert service["authType"] == "bearer"


def test_builtin_mcp_catalog_declares_preset_agent_for_flagship():
    services = {service["key"]: service for service in list_builtin_mcp_services()}
    preset = services["pkulaw-doc-link"]["presetAgent"]
    assert preset is not None
    assert preset["key"] == "legal-research"
    assert preset["name"] == "法务检索助手"


def test_builtin_mcp_preset_prompt_is_available():
    prompt = get_preset_agent_prompt("legal-research")
    assert "法宝" in prompt
    assert "非法律意见" in prompt


def test_builtin_mcp_unknown_keys_fail_closed():
    with pytest.raises(KeyError):
        get_builtin_mcp_service("nonexistent")
    with pytest.raises(KeyError):
        get_preset_agent_prompt("nonexistent")
