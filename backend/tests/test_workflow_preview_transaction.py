from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from app.services import workflow_preview_service


def _workflow(name: str) -> dict:
    return {
        "id": "wf_preview_tx",
        "name": name,
        "description": "",
        "nodes": [
            {
                "id": "start",
                "type": "start",
                "title": "开始",
                "config": {},
                "position": {"x": 0, "y": 0},
                "enabled": True,
            },
            {
                "id": "end",
                "type": "end",
                "title": "结束",
                "config": {},
                "position": {"x": 300, "y": 0},
                "enabled": True,
            },
        ],
        "edges": [
            {
                "id": "edge_start_end",
                "source": "start",
                "target": "end",
                "sourceHandle": "source",
                "targetHandle": "target",
            }
        ],
    }


@pytest.fixture(autouse=True)
def clear_preview_store():
    workflow_preview_service._previews.clear()
    yield
    workflow_preview_service._previews.clear()


@pytest.mark.asyncio
async def test_preview_remains_retryable_when_commit_fails(monkeypatch):
    base = _workflow("原工作流")
    candidate = _workflow("修改后的工作流")
    preview = await workflow_preview_service.create_workflow_preview(
        workflow_id=base["id"],
        workspace_id="workspace_1",
        conversation_id=None,
        workflow=candidate,
        workflow_diff={"updatedNodes": ["end"]},
        tool_calls=[],
        base_workflow=base,
    )
    monkeypatch.setattr(
        workflow_preview_service.workflow_service,
        "get_workflow_db",
        AsyncMock(return_value=base),
    )
    monkeypatch.setattr(
        workflow_preview_service.workflow_service,
        "save_workflow_db",
        AsyncMock(return_value=candidate),
    )

    result = await workflow_preview_service.confirm_workflow_preview(
        AsyncMock(),
        workflow_id=base["id"],
        workspace_id="workspace_1",
        preview_id=preview["id"],
    )

    assert result["preview"]["status"] == "confirming"
    assert await workflow_preview_service.get_workflow_preview(preview["id"]) is None

    finalized = await workflow_preview_service.finalize_workflow_preview(
        preview["id"],
        committed=False,
    )

    assert finalized is not None
    assert finalized["status"] == "pending"
    assert await workflow_preview_service.get_workflow_preview(preview["id"]) is not None


@pytest.mark.asyncio
async def test_preview_terminal_state_is_retained_after_commit_succeeds(monkeypatch):
    base = _workflow("原工作流")
    candidate = _workflow("修改后的工作流")
    preview = await workflow_preview_service.create_workflow_preview(
        workflow_id=base["id"],
        workspace_id="workspace_1",
        conversation_id=None,
        workflow=candidate,
        workflow_diff={},
        tool_calls=[],
        base_workflow=base,
    )
    monkeypatch.setattr(
        workflow_preview_service.workflow_service,
        "get_workflow_db",
        AsyncMock(return_value=base),
    )
    monkeypatch.setattr(
        workflow_preview_service.workflow_service,
        "save_workflow_db",
        AsyncMock(return_value=candidate),
    )
    await workflow_preview_service.confirm_workflow_preview(
        AsyncMock(),
        workflow_id=base["id"],
        workspace_id="workspace_1",
        preview_id=preview["id"],
    )

    finalized = await workflow_preview_service.finalize_workflow_preview(
        preview["id"],
        committed=True,
    )

    assert finalized is not None
    assert finalized["status"] == "confirmed"
    assert workflow_preview_service._previews[preview["id"]].status == "confirmed"
    assert await workflow_preview_service.get_workflow_preview(preview["id"]) is None

    with pytest.raises(workflow_preview_service.WorkflowPreviewError, match="已被确认"):
        await workflow_preview_service.confirm_workflow_preview(
            AsyncMock(),
            workflow_id=base["id"],
            workspace_id="workspace_1",
            preview_id=preview["id"],
        )


@pytest.mark.asyncio
async def test_preview_rejects_concurrent_confirmation(monkeypatch):
    base = _workflow("原工作流")
    candidate = _workflow("修改后的工作流")
    preview = await workflow_preview_service.create_workflow_preview(
        workflow_id=base["id"],
        workspace_id="workspace_1",
        conversation_id=None,
        workflow=candidate,
        workflow_diff={},
        tool_calls=[],
        base_workflow=base,
    )
    monkeypatch.setattr(
        workflow_preview_service.workflow_service,
        "get_workflow_db",
        AsyncMock(return_value=base),
    )
    monkeypatch.setattr(
        workflow_preview_service.workflow_service,
        "save_workflow_db",
        AsyncMock(return_value=candidate),
    )
    await workflow_preview_service.confirm_workflow_preview(
        AsyncMock(),
        workflow_id=base["id"],
        workspace_id="workspace_1",
        preview_id=preview["id"],
    )

    with pytest.raises(workflow_preview_service.WorkflowPreviewError, match="正在确认"):
        await workflow_preview_service.confirm_workflow_preview(
            AsyncMock(),
            workflow_id=base["id"],
            workspace_id="workspace_1",
            preview_id=preview["id"],
        )
