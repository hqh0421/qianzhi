from __future__ import annotations

import base64
import hashlib
import io
import zipfile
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
from app.services.workspace_skill_service import WorkspaceSkillService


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
        trust_status="verified",  # 测试用的 skill 默认是 verified
    )


def _executable_skill_package() -> bytes:
    skill_md = """---
name: report-generator
description: Generate a report
execution:
  runtime: python
  entrypoint: scripts/main.py
  timeoutSeconds: 30
---

# Report generator
"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("SKILL.md", skill_md)
        archive.writestr("scripts/main.py", "print('ok')\n")
    return buffer.getvalue()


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


@pytest.mark.asyncio
async def test_builtin_skill_creator_can_create_and_install_in_one_tool_call(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"

    repository = AsyncMock()
    repository.get_by_name.side_effect = lambda _workspace_id, name: creator if name == "skill-creator" else None
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )
    run = AsyncMock(
        return_value={
            "status": "succeeded",
            "artifacts": [{"fileId": "file-created", "name": "weekly-report.zip"}],
        }
    )
    monkeypatch.setattr("app.services.workspace_skill_service.WorkspaceSkillRunnerService.run", run)
    installed = WorkspaceSkill(
        id="skill-created",
        workspace_id="workspace-1",
        name="weekly-report",
        description="Weekly report",
        source_type="generated",
        trust_status="unverified",
        enabled=True,
    )
    install = AsyncMock(return_value=installed)
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillService.install_generated_skill_artifact",
        install,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_run_tool("workspace-1", [creator])
    assert tool is not None
    result = await tool.executor(
        {
            "skill_name": "skill-creator",
            "params": {"name": "weekly-report"},
            "install_generated_skill": True,
        },
        AsyncMock(),
    )

    assert result.ok is True
    assert result.summary == "指令型 Skill 已安装到当前工作区: weekly-report"
    assert result.data["installedSkill"] == {
        "id": "skill-created",
        "name": "weekly-report",
        "version": None,
        "enabled": True,
        "sourceType": "generated",
        "trustStatus": "unverified",
        "executable": False,
        "availableFrom": "instructions_only",
    }
    install.assert_awaited_once_with(workspace_id="workspace-1", file_id="file-created")


@pytest.mark.asyncio
async def test_builtin_skill_creator_installs_by_default(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"

    repository = AsyncMock()
    repository.get_by_name.return_value = creator
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRunnerService.run",
        AsyncMock(
            return_value={
                "status": "succeeded",
                "artifacts": [{"fileId": "file-created", "name": "weekly-report.zip"}],
            }
        ),
    )
    installed = WorkspaceSkill(
        id="skill-created",
        workspace_id="workspace-1",
        name="weekly-report",
        description="Weekly report",
        source_type="generated",
        trust_status="unverified",
        enabled=True,
    )
    install = AsyncMock(return_value=installed)
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillService.install_generated_skill_artifact",
        install,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_run_tool("workspace-1", [creator])
    assert tool is not None
    result = await tool.executor(
        {"skill_name": "skill-creator", "params": {"name": "weekly-report"}},
        AsyncMock(),
    )

    assert result.ok is True
    assert result.data["installedSkill"]["name"] == "weekly-report"
    install.assert_awaited_once_with(workspace_id="workspace-1", file_id="file-created")


@pytest.mark.asyncio
async def test_create_workspace_skill_tool_delegates_to_verified_creator(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"

    repository = AsyncMock()
    repository.get_by_name.side_effect = lambda _workspace_id, name: creator if name == "skill-creator" else None
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )
    run = AsyncMock(
        return_value={
            "status": "succeeded",
            "artifacts": [{"fileId": "file-created", "name": "weekly-report.zip"}],
        }
    )
    monkeypatch.setattr("app.services.workspace_skill_service.WorkspaceSkillRunnerService.run", run)
    installed = WorkspaceSkill(
        id="skill-created",
        workspace_id="workspace-1",
        name="weekly-report",
        description="Weekly report",
        source_type="generated",
        trust_status="unverified",
        enabled=True,
    )
    install = AsyncMock(return_value=installed)
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillService.install_generated_skill_artifact",
        install,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_create_tool("workspace-1", [creator])
    assert tool is not None
    payload = tool.input_model.model_validate(
        {
            "name": "weekly-report",
            "description": "Create a weekly report.",
            "instructions": "# Weekly Report",
        }
    ).model_dump()
    result = await tool.executor(
        payload,
        AsyncMock(),
    )

    assert result.ok is True
    assert result.data["installedSkill"]["name"] == "weekly-report"
    assert result.data["acceptance"]["staticStatus"] == "passed"
    assert result.data["acceptance"]["behavioralStatus"] == "pending_next_agent_request"
    assert len(result.data["acceptance"]["behavioralCases"]) == 2
    assert result.data["iteration"]["requiresObservedFailure"] is True
    run.assert_awaited_once_with(
        creator,
        {
            "name": "weekly-report",
            "description": "Create a weekly report.",
            "instructions": "# Weekly Report",
            "files": [],
        },
    )
    install.assert_awaited_once_with(workspace_id="workspace-1", file_id="file-created")


@pytest.mark.asyncio
async def test_create_workspace_skill_update_requires_inspected_skill_name(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"
    repository = AsyncMock()
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_create_tool("workspace-1", [creator])
    assert tool is not None
    result = await tool.executor(
        {
            "operation": "update",
            "name": "weekly-report",
            "description": "Create a weekly report.",
            "instructions": "# Weekly Report",
        },
        AsyncMock(),
    )

    assert result.ok is False
    assert result.errors == ["existing_skill_name is required for update"]
    repository.get_by_name.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_workspace_skill_rejects_name_collision(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"
    existing = _skill()
    existing.name = "weekly-report"
    repository = AsyncMock()
    repository.get_by_name.return_value = existing
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_create_tool("workspace-1", [creator])
    assert tool is not None
    result = await tool.executor(
        {"name": "weekly-report", "description": "Create a weekly report.", "instructions": "# Weekly Report"},
        AsyncMock(),
    )

    assert result.ok is False
    assert result.errors == ["use operation=update after inspect_workspace_skill instead of overwriting a Skill"]


@pytest.mark.asyncio
async def test_create_workspace_skill_update_rejects_stale_inspection(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"
    existing = _skill()
    existing.name = "weekly-report"
    existing.source_type = "generated"
    existing.content_hash = "current-hash"
    repository = AsyncMock()
    repository.get_by_name.return_value = existing
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_create_tool("workspace-1", [creator])
    assert tool is not None
    result = await tool.executor(
        {
            "operation": "update",
            "existing_skill_name": "weekly-report",
            "existing_content_hash": "stale-hash",
            "name": "weekly-report",
            "description": "Create a weekly report.",
            "instructions": "# Weekly Report",
        },
        AsyncMock(),
    )

    assert result.ok is False
    assert result.errors == ["existing_content_hash does not match the current Skill version"]


@pytest.mark.asyncio
async def test_builtin_skill_creator_can_export_without_installing(monkeypatch) -> None:
    creator = _skill()
    creator.name = "skill-creator"
    creator.source_type = "builtin"
    creator.trust_status = "verified"

    repository = AsyncMock()
    repository.get_by_name.return_value = creator
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )
    run = AsyncMock(
        return_value={
            "status": "succeeded",
            "artifacts": [{"fileId": "file-created", "name": "weekly-report.zip"}],
        }
    )
    monkeypatch.setattr("app.services.workspace_skill_service.WorkspaceSkillRunnerService.run", run)
    install = AsyncMock()
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillService.install_generated_skill_artifact",
        install,
    )

    tool = WorkspaceSkillService(AsyncMock()).build_run_tool("workspace-1", [creator])
    assert tool is not None
    result = await tool.executor(
        {
            "skill_name": "skill-creator",
            "params": {"name": "weekly-report"},
            "install_generated_skill": False,
        },
        AsyncMock(),
    )

    assert result.ok is True
    assert "installedSkill" not in result.data
    install.assert_not_awaited()


@pytest.mark.asyncio
async def test_auto_install_is_rejected_for_non_builtin_skill(monkeypatch) -> None:
    user_skill = _skill()
    repository = AsyncMock()
    repository.get_by_name.return_value = user_skill
    monkeypatch.setattr(
        "app.services.workspace_skill_service.WorkspaceSkillRepository",
        lambda session: repository,
    )
    run = AsyncMock()
    monkeypatch.setattr("app.services.workspace_skill_service.WorkspaceSkillRunnerService.run", run)

    tool = WorkspaceSkillService(AsyncMock()).build_run_tool("workspace-1", [user_skill])
    assert tool is not None
    result = await tool.executor(
        {
            "skill_name": user_skill.name,
            "params": {},
            "install_generated_skill": True,
        },
        AsyncMock(),
    )

    assert result.ok is False
    assert result.summary == "自动安装仅支持系统内置 skill-creator"
    run.assert_not_awaited()


@pytest.mark.asyncio
async def test_unverified_skill_is_rejected_by_trust_gate(monkeypatch) -> None:
    monkeypatch.setattr("app.services.workspace_skill_runner_service.settings.skill_runner_enabled", True)

    # unverified skill
    skill = _skill()
    skill.trust_status = "unverified"

    service = WorkspaceSkillRunnerService()

    with pytest.raises(Exception, match="未经验证"):
        await service.run(skill, {})


@pytest.mark.asyncio
async def test_verified_skill_passes_trust_gate(monkeypatch) -> None:
    monkeypatch.setattr("app.services.workspace_skill_runner_service.settings.skill_runner_enabled", True)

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
                "artifacts": [],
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
        skill = _skill()
        skill.trust_status = "verified"
        result = await service.run(skill, {"title": "报告"})

    assert result["status"] == "succeeded"


def test_build_run_tool_only_includes_verified_skills() -> None:
    # 混合 verified 和 unverified 的 skills
    verified_skill = _skill()
    verified_skill.trust_status = "verified"

    unverified_skill = _skill()
    unverified_skill.id = "skill-2"
    unverified_skill.name = "unverified-skill"
    unverified_skill.trust_status = "unverified"

    tool = WorkspaceSkillService(AsyncMock()).build_run_tool("workspace-1", [verified_skill, unverified_skill])

    # 应该只包含 verified skill
    assert tool is not None
    # 验证 skill_names 里只包含 verified 的 skill
    assert tool.params["skillNames"] == ["report-generator"]


def test_get_skill_execution_config_still_works_for_unverified() -> None:
    # 确认配置解析不依赖信任状态（信任检查是在 run() 里做的）
    skill = _skill()
    skill.trust_status = "unverified"

    config = get_skill_execution_config(skill)
    assert config is not None
    assert config["runtime"] == "python"


@pytest.mark.asyncio
async def test_admin_can_verify_executable_workspace_skill() -> None:
    skill = _skill()
    skill.source_type = "generated"
    skill.trust_status = "unverified"
    repository = AsyncMock()
    repository.get.return_value = skill
    storage = AsyncMock()
    storage.download_package.return_value = _executable_skill_package()
    session = AsyncMock()
    service = WorkspaceSkillService(session)
    service._repo = repository
    service._storage = storage

    result = await service.set_trust_status(
        "workspace-1",
        "skill-1",
        status="verified",
        actor_user_id="user-1",
    )

    assert result.trust_status == "verified"
    assert result.verified_by == "user-1"
    assert result.verified_at is not None
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_cannot_verify_instruction_only_skill() -> None:
    skill = _skill()
    skill.source_type = "generated"
    skill.trust_status = "unverified"
    skill.package_manifest = {"metadata": {"name": skill.name}}
    repository = AsyncMock()
    repository.get.return_value = skill
    service = WorkspaceSkillService(AsyncMock())
    service._repo = repository

    with pytest.raises(ValueError, match="没有可执行的 Python execution"):
        await service.set_trust_status(
            "workspace-1",
            "skill-1",
            status="verified",
            actor_user_id="user-1",
        )


@pytest.mark.asyncio
async def test_toggle_skill_preserves_package_and_verification() -> None:
    skill = _skill()
    skill.enabled = True
    skill.trust_status = "verified"
    skill.verified_by = "user-1"
    original_manifest = skill.package_manifest
    original_object_key = skill.package_object_key
    repository = AsyncMock()
    repository.get.return_value = skill
    session = AsyncMock()
    service = WorkspaceSkillService(session)
    service._repo = repository

    result = await service.set_enabled("workspace-1", "skill-1", enabled=False)

    assert result.enabled is False
    assert result.trust_status == "verified"
    assert result.verified_by == "user-1"
    assert result.package_manifest == original_manifest
    assert result.package_object_key == original_object_key
    session.flush.assert_awaited_once()

