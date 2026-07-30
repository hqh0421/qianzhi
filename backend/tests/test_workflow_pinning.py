from datetime import UTC
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.workflow_repository import WorkflowRepository
from app.schemas.workflow import WorkflowListEntryUpdateRequest, WorkflowSaveRequest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_workflow_repository_updates_pin_timestamp_explicitly() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    workflow = SimpleNamespace(id="wf-1", pinned_at=None)

    updated = await WorkflowRepository(session).update_pinned(workflow, True)

    assert updated is workflow
    assert workflow.pinned_at is not None
    assert workflow.pinned_at.tzinfo == UTC
    session.add.assert_called_once_with(workflow)
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(workflow)


@pytest.mark.asyncio
async def test_workflow_repository_updates_name_without_saving_graph() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    workflow = SimpleNamespace(id="wf-1", name="Old", pinned_at=None)

    updated = await WorkflowRepository(session).update_list_entry(
        workflow,
        name="  Renamed  ",
    )

    assert updated is workflow
    assert workflow.name == "Renamed"
    assert workflow.pinned_at is None
    session.add.assert_called_once_with(workflow)
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(workflow)


def test_workflow_pinning_is_migrated_and_exposed_through_patch() -> None:
    migration = (ROOT / "migrations" / "versions" / "20260730_0028_add_workflow_pinning.py").read_text(encoding="utf-8")
    model = (ROOT / "app" / "models" / "workflow.py").read_text(encoding="utf-8")
    repository = (ROOT / "app" / "repositories" / "workflow_repository.py").read_text(encoding="utf-8")
    api = (ROOT / "app" / "api" / "v1" / "workflow.py").read_text(encoding="utf-8")

    assert 'down_revision = "20260730_0027"' in migration
    assert '"pinned_at"' in migration
    assert "pinned_at: Mapped[datetime | None]" in model
    assert "Workflow.pinned_at.desc().nullslast()" in repository
    assert '@router.patch("/{workflow_id}")' in api
    assert 'require_workspace_capability("workflow.edit")' in api
    assert "update_workflow_list_entry_db(" in api
    assert 'action=audit_action' in api


def test_workflow_save_accepts_list_pinning_metadata_for_compatibility() -> None:
    request = WorkflowSaveRequest.model_validate(
        {
            "id": "wf-1",
            "name": "Example",
            "pinned": False,
            "pinnedAt": None,
        }
    )

    assert request.pinned is False
    assert request.pinned_at is None


def test_workflow_list_entry_update_accepts_name_or_pin() -> None:
    rename = WorkflowListEntryUpdateRequest.model_validate({"name": "Renamed"})
    pin = WorkflowListEntryUpdateRequest.model_validate({"pinned": True})

    assert rename.name == "Renamed"
    assert rename.pinned is None
    assert pin.name is None
    assert pin.pinned is True
