from __future__ import annotations

import io
import zipfile

import pytest

from app.models.workspace_skill import WorkspaceSkill
from app.services.builtin_skill_service import BuiltinSkillService
from app.services.workspace_skill_service import WorkspaceSkillService


class _FakeStorage:
    def __init__(self) -> None:
        self.uploads: list[dict] = []

    async def upload_package(self, **kwargs) -> str:
        self.uploads.append(kwargs)
        return (
            f"workspace/{kwargs['workspace_id']}/skills/{kwargs['skill_id']}/"
            f"{kwargs['content_hash']}_{kwargs['package_filename']}"
        )


class _FakeRepository:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], WorkspaceSkill] = {}

    async def get_by_name(self, workspace_id: str, name: str) -> WorkspaceSkill | None:
        return self.rows.get((workspace_id, name))

    async def upsert(self, payload: dict) -> WorkspaceSkill:
        row = WorkspaceSkill(**payload)
        self.rows[(row.workspace_id, row.name)] = row
        return row


def test_catalog_package_is_deterministic_and_injects_platform_execution() -> None:
    service = BuiltinSkillService(None)
    definition = service.list_definitions()[0]

    first = service._build_package(definition)
    second = service._build_package(definition)

    assert definition.key == "skill-creator"
    assert first.content_hash == second.content_hash
    assert first.manifest["metadata"]["execution"] == {
        "runtime": "python",
        "entrypoint": "scripts/main.py",
        "timeoutSeconds": 30,
    }
    assert first.manifest["source"]["type"] == "builtin"
    assert first.manifest["source"]["packageSha256"] == first.content_hash
    with zipfile.ZipFile(io.BytesIO(first.package_bytes)) as archive:
        names = set(archive.namelist())
    assert {"SKILL.md", "agents/openai.yaml", "scripts/main.py", "assets/skill-creator.png"} <= names


@pytest.mark.asyncio
async def test_workspace_materialization_is_verified_scoped_and_idempotent() -> None:
    storage = _FakeStorage()
    repository = _FakeRepository()
    service = BuiltinSkillService(None, storage=storage)
    service._repo = repository

    # catalog 现有 3 个内置 skill（skill-creator / rpa-browser / ppt-master）
    assert await service.ensure_workspace("workspace-a") == 3
    assert await service.ensure_workspace("workspace-a") == 0

    row = await repository.get_by_name("workspace-a", "skill-creator")
    assert row is not None
    assert row.source_type == "builtin"
    assert row.source_ref == "1.3.0"
    assert row.trust_status == "verified"
    assert row.enabled is True
    assert row.package_object_key.startswith("workspace/workspace-a/skills/builtin_")
    assert len(storage.uploads) == 3


def test_builtin_skill_cannot_be_edited() -> None:
    skill = WorkspaceSkill(
        id="builtin-1",
        workspace_id="workspace-a",
        name="skill-creator",
        source_type="builtin",
    )

    with pytest.raises(ValueError, match="不能直接修改"):
        WorkspaceSkillService._assert_mutable(skill)
