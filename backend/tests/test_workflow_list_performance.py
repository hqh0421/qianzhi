from types import SimpleNamespace

import pytest

from app.services import workflow_service


@pytest.mark.asyncio
async def test_list_workflows_uses_eager_loaded_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    older_node = SimpleNamespace(created_at=1)
    newer_node = SimpleNamespace(created_at=2)
    edge = SimpleNamespace()
    row = SimpleNamespace(
        id="workflow-1",
        nodes=[newer_node, older_node],
        edges=[edge],
    )
    captured: dict[str, object] = {}

    class FakeWorkflowRepository:
        def __init__(self, session: object) -> None:
            captured["session"] = session

        async def list(self, tenant_id: str | None = None) -> list[object]:
            captured["tenant_id"] = tenant_id
            return [row]

    def fake_workflow_to_dict(workflow: object, nodes: list[object], edges: list[object]) -> dict:
        captured["workflow"] = workflow
        captured["nodes"] = nodes
        captured["edges"] = edges
        return {"id": "workflow-1"}

    monkeypatch.setattr(workflow_service, "WorkflowRepository", FakeWorkflowRepository)
    monkeypatch.setattr(workflow_service, "workflow_to_dict", fake_workflow_to_dict)

    session = object()
    result = await workflow_service.list_workflows_db(session, tenant_id="workspace-1")

    assert result == [{"id": "workflow-1"}]
    assert captured["session"] is session
    assert captured["tenant_id"] == "workspace-1"
    assert captured["workflow"] is row
    assert captured["nodes"] == [older_node, newer_node]
    assert captured["edges"] == [edge]
