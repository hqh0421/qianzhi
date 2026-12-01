import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1 import file as file_api
from app.api.v1.identity import WorkspaceContext
from app.core.file_system import service as file_service


class FakeSessionContext:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeFileService:
    def __init__(self, _session):
        pass

    async def get_file(self, _file_id: str, _workspace_id: str, *, actor_user_id=None, actor_is_owner_admin=False):
        return SimpleNamespace(resource_scope="team")

    async def permanent_delete_file(self, _file_id: str, _workspace_id: str):
        raise AssertionError("team file deletion must stop before the service call")


def test_team_file_permission_error_remains_403(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(file_api.session_factory, "create_session", lambda: FakeSessionContext())
    monkeypatch.setattr(file_service, "FileService", FakeFileService)
    context = WorkspaceContext("workspace-test", None, "member")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(file_api.workspace_delete_file("file-test", context))

    assert exc_info.value.status_code == 403


def test_file_scope_rejects_unknown_values() -> None:
    with pytest.raises(ValidationError):
        file_api.FileCreateBody(name="notes.txt", content="", resource_scope="unknown")
