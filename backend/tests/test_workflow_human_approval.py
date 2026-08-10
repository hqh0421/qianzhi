from types import SimpleNamespace

import pytest

from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._human_approval import HumanApprovalNodeHandler
from app.core.nodes.registry import create_default_node_registry
from app.services.workflow_service import _workflow_action_approval


def _context(*, granted: bool = False) -> NodeExecutionContext:
    return NodeExecutionContext(
        node={
            "id": "review",
            "type": "human_approval",
            "title": "发布确认",
            "config": {"title": "确认发布", "message": "确认后将生成正式结果。"},
        },
        workflow={"edges": [{"source": "prepare", "target": "review"}]},
        user_input="",
        step_outputs={"prepare": "draft result"},
        variables={},
        workspace_id="workspace_a",
        workflow_approval_granted=granted,
        inputs={"upstreamOutput": "draft result", "resolvedConfig": {"title": "确认发布", "message": "确认后将生成正式结果。"}},
        session=SimpleNamespace(),
    )


@pytest.mark.asyncio
async def test_human_approval_node_pauses_with_stable_approval_contract():
    handler = HumanApprovalNodeHandler()
    approval = await _workflow_action_approval(_context(), handler)

    assert approval is not None
    assert approval["nodeId"] == "review"
    assert approval["tool"] == "human_approval"
    assert approval["title"] == "确认发布"
    assert approval["description"] == "确认后将生成正式结果。"
    assert len(approval["approvalKey"]) == 64


@pytest.mark.asyncio
async def test_human_approval_node_passes_input_only_after_approval():
    handler = HumanApprovalNodeHandler()

    blocked = await handler.execute(_context())
    approved = await handler.execute(_context(granted=True))

    assert blocked.status == "failed"
    assert approved.status == "succeeded"
    assert approved.output == "draft result"
    assert approved.outputs["approved"] is True


def test_human_approval_node_is_exposed_as_executable():
    definition = create_default_node_registry().definition("human_approval")

    assert definition is not None
    assert definition["handlerAvailable"] is True
    assert definition["priority"] == "P0"
