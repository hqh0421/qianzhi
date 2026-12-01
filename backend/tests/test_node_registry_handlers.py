from types import SimpleNamespace

import pytest

from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._knowledge import KnowledgeNodeHandler
from app.core.nodes.handlers._parallel import MergeNodeHandler, ParallelNodeHandler
from app.core.nodes.handlers._start import PatchedStartNodeHandler
from app.core.nodes.handlers._tool import ToolNodeHandler
from app.core.nodes.registry import create_default_node_registry


def test_registry_uses_real_tool_handler() -> None:
    registry = create_default_node_registry()

    assert isinstance(registry.get("tool"), ToolNodeHandler)


@pytest.mark.asyncio
async def test_start_handler_accepts_name_keyed_variables() -> None:
    """LLM 生成的工作流把变量键名写成 name，start 节点不能静默丢弃。"""
    context = NodeExecutionContext(
        node={
            "id": "start",
            "title": "开始",
            "config": {
                "variables": [
                    {"name": "text", "type": "string", "label": "待翻译文本", "required": True},
                    {"name": "target_language", "type": "string", "label": "目标语言", "required": True},
                ]
            },
        },
        workflow={},
        user_input="",
        step_outputs={},
        variables={"text": "hello", "target_language": "英语"},
        workspace_id="workspace-1",
    )

    result = await PatchedStartNodeHandler().execute(context)

    assert result.status == "succeeded"
    assert context.variables["text"] == "hello"
    assert context.variables["target_language"] == "英语"


def test_registry_registers_real_parallel_and_merge_handlers() -> None:
    registry = create_default_node_registry()

    assert isinstance(registry.get("parallel"), ParallelNodeHandler)
    assert isinstance(registry.get("merge"), MergeNodeHandler)
    assert registry.get("human_in_the_loop") is None
    assert registry.get("tts") is None


@pytest.mark.asyncio
async def test_knowledge_node_uses_the_current_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str] = {}

    async def fake_retrieve(self, knowledge_base_id, workspace_id, request, *, actor_user_id=None, actor_is_owner_admin=False):
        captured["knowledge_base_id"] = knowledge_base_id
        captured["workspace_id"] = workspace_id
        captured["actor_user_id"] = actor_user_id
        return SimpleNamespace(results=[], total=0)

    monkeypatch.setattr(
        "app.services.knowledge_service.KnowledgeService.retrieve",
        fake_retrieve,
    )
    context = NodeExecutionContext(
        node={
            "id": "knowledge-1",
            "title": "知识库检索",
            "config": {"knowledgeBaseId": "kb-1", "query": "测试"},
        },
        workflow={},
        user_input="测试",
        step_outputs={},
        variables={},
        workspace_id="workspace-1",
    )

    result = await KnowledgeNodeHandler().execute(context)

    assert result.status == "succeeded"
    assert captured == {
        "knowledge_base_id": "kb-1",
        "workspace_id": "workspace-1",
        "actor_user_id": None,
    }
