from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.v1.workflow_app import router
from app.services.workflow_tool_service import WorkflowToolService


def test_workflow_assistant_has_a_fixed_flow_route() -> None:
    paths = {route.path for route in router.routes}
    assert "/{workflow_app_id}/run" in paths


@pytest.mark.asyncio
async def test_running_workflow_app_rejects_surface_changes() -> None:
    session = AsyncMock()
    service = WorkflowToolService(session)
    tool = SimpleNamespace(enabled=True)

    with pytest.raises(ValueError, match="请先停用流程应用"):
        await service.update_surfaces(
            tool,
            tool_enabled=False,
            assistant_enabled=None,
            api_enabled=None,
            assistant_welcome_message=None,
            actor_user_id="user-1",
        )

    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_stopped_workflow_app_allows_surface_changes() -> None:
    session = AsyncMock()
    service = WorkflowToolService(session)
    tool = SimpleNamespace(
        enabled=False,
        tool_enabled=True,
        assistant_enabled=False,
        api_enabled=False,
        assistant_welcome_message="",
        updated_by=None,
    )

    await service.update_surfaces(
        tool,
        tool_enabled=False,
        assistant_enabled=True,
        api_enabled=True,
        assistant_welcome_message=None,
        actor_user_id="user-1",
    )

    assert tool.tool_enabled is False
    assert tool.assistant_enabled is True
    assert tool.api_enabled is True
    assert tool.updated_by == "user-1"
    session.flush.assert_awaited_once()
