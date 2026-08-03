from types import SimpleNamespace

import pytest

from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._knowledge import KnowledgeNodeHandler
from app.core.nodes.handlers._stubs import (
    HumanInTheLoopNodeHandler,
    ParallelNodeHandler,
    TtsNodeHandler,
)
from app.core.nodes.handlers._tool import ToolNodeHandler
from app.core.nodes.registry import create_default_node_registry


def test_registry_uses_real_tool_handler() -> None:
    registry = create_default_node_registry()

    assert isinstance(registry.get("tool"), ToolNodeHandler)


def test_registry_keeps_explicitly_unsupported_nodes_on_failure_handlers() -> None:
    registry = create_default_node_registry()

    assert isinstance(registry.get("parallel"), ParallelNodeHandler)
    assert isinstance(registry.get("human_in_the_loop"), HumanInTheLoopNodeHandler)
    assert isinstance(registry.get("tts"), TtsNodeHandler)


@pytest.mark.asyncio
async def test_knowledge_node_uses_the_current_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str] = {}

    async def fake_retrieve(self, knowledge_base_id, workspace_id, request):
        captured["knowledge_base_id"] = knowledge_base_id
        captured["workspace_id"] = workspace_id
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
    }
