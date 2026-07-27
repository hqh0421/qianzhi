from __future__ import annotations

import base64
import hashlib
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import BaseModel

from app.core.agent.tool_catalog import is_deferred_for_main_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.models.workspace_skill import WorkspaceSkill
from app.services.workspace_skill_runner_service import (
    WorkspaceSkillRunnerService,
    get_skill_execution_config,
)


class _FakeFileService:
    def __init__(self, fail_after: int | None = None) -> None:
        self.created: list[dict] = []
        self.deleted: list[tuple[str, str]] = []
        self.fail_after = fail_after

    async def create_file(self, **kwargs) -> dict:
        if self.fail_after is not None and len(self.created) >= self.fail_after:
            raise RuntimeError("storage failed")
        file_id = f"file_{len(self.created) + 1}"
        stored = {
            "id": file_id,
            "key": f"workspace/{kwargs['workspace_id']}/files/{file_id}_{kwargs['name']}",
            **kwargs,
        }
        self.created.append(stored)
        return stored

    async def permanent_delete_file(self, file_id: str, workspace_id: str) -> None:
        self.deleted.append((file_id, workspace_id))


def _skill() -> WorkspaceSkill:
    return WorkspaceSkill(
        id="skill-1",
        workspace_id="workspace-1",
        name="report-generator",
        description="Generate a report",
        content_hash=hashlib.sha256(b"package").hexdigest(),
        package_object_key="workspace/workspace-1/skills/skill-1/hash_report.zip",
        package_manifest={
            "metadata": {
                "execution": {
                    "runtime": "python",
                    "entrypoint": "scripts/main.py",
                    "timeoutSeconds": 30,
                }
            }
        },
        enabled=True,
    )


def test_get_skill_execution_config_rejects_non_executable_skill() -> None:
    skill = _skill()
    skill.package_manifest = {"metadata": {"name": "plain-skill"}}

    assert get_skill_execution_config(skill) is None


def test_run_user_skill_is_deferred_from_main_agent() -> None:
    class InputModel(BaseModel):
        skill_name: str

    async def executor(payload, session):
        return AgentToolExecutionResult(ok=True, summary="ok")

    tool = AgentToolDefinition(
        name="run_user_skill",
        title="Run User Skill",
        description="Run a workspace skill",
        category="skill",
        service="skill-runner",
        input_model=InputModel,
        executor=executor,
    )

    assert is_deferred_for_main_agent(tool) is True


@pytest.mark.asyncio
async def test_runner_result_is_verified_and_uploaded(monkeypatch) -> None:
    monkeypatch.setattr("app.services.workspace_skill_runner_service.settings.skill_runner_enabled", True)
    artifact = "报告完成".encode()

    def handler(request: httpx.Request) -> httpx.Response:
        payload = __import__("json").loads(request.content)
        return httpx.Response(
            200,
            json={
                "runId": payload["runId"],
                "status": "succeeded",
                "exitCode": 0,
                "durationMs": 12,
                "stdout": "done",
                "stderr": "",
                "artifacts": [
                    {
                        "path": "report.txt",
                        "mimeType": "text/plain",
                        "size": len(artifact),
                        "sha256": hashlib.sha256(artifact).hexdigest(),
                        "contentBase64": base64.b64encode(artifact).decode(),
                    }
                ],
                "error": "",
            },
        )

    package_storage = AsyncMock()
    package_storage.download_package.return_value = b"package"
    file_service = _FakeFileService()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://runner") as client:
        service = WorkspaceSkillRunnerService(
            package_storage=package_storage,
            file_service=file_service,
            client=client,
        )
        monkeypatch.setattr(
            "app.services.workspace_skill_runner_service.settings.skill_runner_endpoint",
            "http://runner",
        )
        result = await service.run(_skill(), {"title": "报告"})

    assert result["status"] == "succeeded"
    artifact_result = result["artifacts"][0]
    assert artifact_result["fileId"] == "file_1"
    assert artifact_result["downloadUrl"] == "/api/v1/files/workspace/file_1/download"
    assert artifact_result["objectKey"] == "workspace/workspace-1/files/file_1_report.txt"
    assert file_service.created[0]["context"] == "skill_run"
    assert file_service.created[0]["metadata"] == {
        "source": "skill_run",
        "runId": result["runId"],
        "skillId": "skill-1",
        "skillName": "report-generator",
        "artifactPath": "report.txt",
        "sha256": hashlib.sha256(artifact).hexdigest(),
    }


@pytest.mark.asyncio
async def test_artifact_registration_rolls_back_previously_created_files() -> None:
    first = b"first"
    second = b"second"
    file_service = _FakeFileService(fail_after=1)
    service = WorkspaceSkillRunnerService(
        package_storage=AsyncMock(),
        file_service=file_service,
    )

    with pytest.raises(RuntimeError, match="storage failed"):
        await service._persist_artifacts(
            workspace_id="workspace-1",
            skill_id="skill-1",
            skill_name="report-generator",
            run_id="run-1",
            artifacts=[
                {
                    "path": "first.txt",
                    "mimeType": "text/plain",
                    "size": len(first),
                    "sha256": hashlib.sha256(first).hexdigest(),
                    "contentBase64": base64.b64encode(first).decode(),
                },
                {
                    "path": "second.txt",
                    "mimeType": "text/plain",
                    "size": len(second),
                    "sha256": hashlib.sha256(second).hexdigest(),
                    "contentBase64": base64.b64encode(second).decode(),
                },
            ],
        )

    assert file_service.deleted == [("file_1", "workspace-1")]
