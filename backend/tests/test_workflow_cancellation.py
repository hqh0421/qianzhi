import asyncio
from types import SimpleNamespace

import pytest

from app.services import workflow_service


@pytest.mark.asyncio
async def test_cancelled_stream_run_is_persisted_with_announced_execution_id(monkeypatch):
    captured: dict = {}

    class FakeRepository:
        def __init__(self, session):
            self.session = session

        async def get(self, run_id, tenant_id=None):
            return None

        async def create_with_steps(self, payload, tenant_id=None):
            captured.update(payload)
            captured["tenantId"] = tenant_id
            return SimpleNamespace(id=payload["id"])

    async def fake_get_workflow_db(session, workflow_id, tenant_id=None):
        return {
            "id": workflow_id,
            "name": "Cancellation contract",
            "description": "",
            "prompt": "",
            "nodes": [],
            "edges": [],
        }

    monkeypatch.setattr(workflow_service, "WorkflowRunRepository", FakeRepository)
    monkeypatch.setattr(workflow_service, "get_workflow_db", fake_get_workflow_db)
    workflow_service._store_active_run_snapshot(
        "exec_visible_to_client",
        steps=[{
            "nodeId": "done",
            "title": "Done",
            "type": "template",
            "status": "succeeded",
            "output": "ready",
            "durationMs": 20,
        }],
        current_step={
            "nodeId": "waiting",
            "title": "Waiting",
            "type": "wait",
            "status": "running",
            "output": "",
            "durationMs": 0,
        },
        total_tokens=17,
    )

    result = await workflow_service.record_cancelled_workflow_run(
        session=object(),
        run_id="exec_visible_to_client",
        workflow_id="wf_cancel",
        workspace_id="workspace_a",
        input_text="long-running input",
        actor_user_id="user_a",
        duration_ms=321,
        reason="client_disconnected",
    )

    assert result["id"] == "exec_visible_to_client"
    assert result["status"] == "cancelled"
    assert captured["id"] == "exec_visible_to_client"
    assert captured["status"] == "cancelled"
    assert captured["durationMs"] == 321
    assert captured["checkpoint"]["cancelReason"] == "client_disconnected"
    assert captured["tenantId"] == "workspace_a"
    assert captured["tokens"] == 17
    assert [step["status"] for step in captured["steps"]] == ["succeeded", "cancelled"]
    assert captured["steps"][1]["nodeId"] == "waiting"
    assert captured["steps"][1]["error"] == "用户已停止运行"


def test_stream_execution_uses_the_same_id_for_runtime_and_persistence():
    source = (
        __import__("pathlib").Path(__file__).resolve().parents[1]
        / "app"
        / "api"
        / "v1"
        / "workflow_stream.py"
    ).read_text(encoding="utf-8")

    assert "run_id=execution_id" in source
    assert "record_cancelled_workflow_run" in source


@pytest.mark.asyncio
async def test_explicit_cancel_is_scoped_to_workspace():
    started = asyncio.Event()

    async def worker():
        started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(worker())
    await started.wait()
    workflow_service._ACTIVE_RUN_TASKS["run_demo"] = ("workspace_a", task)
    try:
        assert workflow_service.cancel_active_workflow_run("run_demo", "workspace_b") is False
        assert workflow_service.cancel_active_workflow_run("run_demo", "workspace_a") is True
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        workflow_service._ACTIVE_RUN_TASKS.pop("run_demo", None)
