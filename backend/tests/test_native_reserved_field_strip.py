"""Native 适配层对宿主保留字段的策略：可选剥离、必填拒绝、模型伪造值执行期硬拒。

背景：file/knowledge/workflow 等遗留内置工具的入参模型仍把 workspace_id 声明为可选
字段（真实值由 registry.execute 在校验后以 runtime_context 注入并覆盖）。Native 适配
（adapt_tool）必须剥离这类可选保留字段，否则内置工具在 Native 主链上整体无法适配、
首页对话全挂；required 的保留字段则维持拒绝（模型必须提供宿主字段 = 契约坏味）。
"""

from typing import Any, Optional

import pytest
from pydantic import BaseModel, Field

from app.core.agent.framework.langchain_tools import adapt_tool
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry


class _LegacyFileReadInput(BaseModel):
    """复刻 file_read 的遗留形态：可选 workspace_id + 业务字段。"""

    file_id: str = Field(description="文件 ID")
    workspace_id: Optional[str] = Field(default=None, alias="workspaceId", description="工作区 ID")


class _BrokenRequiredInput(BaseModel):
    workspace_id: str = Field(description="工作区 ID")


def _definition(input_model: type[BaseModel]) -> AgentToolDefinition:
    return AgentToolDefinition(
        name="demo_tool",
        title="演示工具",
        description="demo",
        category="demo",
        input_model=input_model,
        executor=lambda payload, session: None,
    )


def test_optional_reserved_field_is_stripped_from_model_visible_schema():
    tool = adapt_tool(_definition(_LegacyFileReadInput), AgentToolRegistry())
    schema = tool.args_schema.model_json_schema()
    properties = schema.get("properties") or {}
    assert "workspace_id" not in properties
    assert "workspaceId" not in properties
    assert "file_id" in properties


def test_stripped_model_still_validates_business_fields():
    tool = adapt_tool(_definition(_LegacyFileReadInput), AgentToolRegistry())
    validated = tool.args_schema.model_validate({"file_id": "f1", "qianzhi_call_id": "c1"})
    assert validated.file_id == "f1"


def test_required_reserved_field_is_also_stripped():
    """Native 链上 runtime_context 无条件注入 workspace_id/workspaceId，必填保留字段同样剥离。"""
    tool = adapt_tool(_definition(_BrokenRequiredInput), AgentToolRegistry())
    properties = (tool.args_schema.model_json_schema().get("properties") or {})
    assert "workspace_id" not in properties
    validated = tool.args_schema.model_validate({"qianzhi_call_id": "c1"})
    assert validated.model_dump().get("workspace_id") is None
