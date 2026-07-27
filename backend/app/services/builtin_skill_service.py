from __future__ import annotations

import copy
import hashlib
import io
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.libs.logging import get_logger
from app.models.workspace_skill import WorkspaceSkill
from app.repositories.workspace_skill_repository import WorkspaceSkillRepository
from app.services.workspace_skill_import_service import ImportedSkillPackage, parse_skill_package
from app.services.workspace_skill_storage_service import WorkspaceSkillStorageService

logger = get_logger("services.builtin_skill")


@dataclass(frozen=True)
class BuiltinSkillDefinition:
    key: str
    path: str
    version: str
    enabled_by_default: bool
    execution: dict[str, Any] | None


class BuiltinSkillService:
    """Load the platform catalog and materialize trusted packages per workspace."""

    def __init__(self, session, *, catalog_root: Path | None = None, storage=None):
        self._session = session
        self._repo = WorkspaceSkillRepository(session)
        self._storage = storage or WorkspaceSkillStorageService()
        self._catalog_root = catalog_root or Path(__file__).resolve().parents[2] / "builtin_skills"

    def list_definitions(self) -> list[BuiltinSkillDefinition]:
        catalog_path = self._catalog_root / "catalog.yaml"
        try:
            loaded = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ValueError(f"无法读取系统内置 Skill 目录: {catalog_path}") from exc
        if not isinstance(loaded, dict) or loaded.get("schemaVersion") != 1:
            raise ValueError("系统内置 Skill 目录 schemaVersion 无效")
        raw_skills = loaded.get("skills")
        if not isinstance(raw_skills, list):
            raise ValueError("系统内置 Skill 目录缺少 skills")

        definitions: list[BuiltinSkillDefinition] = []
        seen: set[str] = set()
        for raw in raw_skills:
            if not isinstance(raw, dict):
                raise ValueError("系统内置 Skill 条目必须是对象")
            key = str(raw.get("key") or "").strip()
            path = str(raw.get("path") or "").strip()
            version = str(raw.get("version") or "").strip()
            if not key or not path or not version or key in seen:
                raise ValueError("系统内置 Skill 的 key/path/version 必须唯一且非空")
            if "/" in path or "\\" in path or path in {".", ".."}:
                raise ValueError(f"系统内置 Skill 路径无效: {path}")
            execution = raw.get("execution")
            if execution is not None and not isinstance(execution, dict):
                raise ValueError(f"系统内置 Skill execution 无效: {key}")
            definitions.append(
                BuiltinSkillDefinition(
                    key=key,
                    path=path,
                    version=version,
                    enabled_by_default=bool(raw.get("enabledByDefault", True)),
                    execution=copy.deepcopy(execution),
                )
            )
            seen.add(key)
        return definitions

    async def ensure_workspace(self, workspace_id: str) -> int:
        installed = 0
        for definition in self.list_definitions():
            package = self._build_package(definition)
            existing = await self._repo.get_by_name(workspace_id, package.name)
            if existing is not None:
                if existing.source_type != "builtin":
                    logger.warning(
                        "Builtin Skill name conflict; preserving workspace Skill: workspace=%s name=%s",
                        workspace_id,
                        package.name,
                    )
                continue
            await self._install_package(workspace_id, definition, package, existing=None)
            installed += 1
        return installed

    async def install(self, workspace_id: str, key: str, *, force: bool = False) -> WorkspaceSkill:
        definition = next((item for item in self.list_definitions() if item.key == key), None)
        if definition is None:
            raise ValueError(f"系统内置 Skill 不存在: {key}")
        package = self._build_package(definition)
        existing = await self._repo.get_by_name(workspace_id, package.name)
        if existing is not None and existing.source_type != "builtin":
            raise ValueError(f"工作区已有同名非内置 Skill，不能覆盖: {package.name}")
        if existing is not None and not force:
            return existing
        return await self._install_package(workspace_id, definition, package, existing=existing)

    def _build_package(self, definition: BuiltinSkillDefinition) -> ImportedSkillPackage:
        skill_dir = (self._catalog_root / definition.path).resolve()
        catalog_root = self._catalog_root.resolve()
        if catalog_root not in skill_dir.parents or not skill_dir.is_dir():
            raise ValueError(f"系统内置 Skill 目录不存在: {definition.path}")

        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(item for item in skill_dir.rglob("*") if item.is_file()):
                if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
                    continue
                if path.is_symlink():
                    raise ValueError(f"系统内置 Skill 不允许符号链接: {path}")
                relative = path.relative_to(skill_dir).as_posix()
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, path.read_bytes())

        package = parse_skill_package(output.getvalue(), filename=f"{definition.key}-{definition.version}.zip")
        if package.name != definition.key:
            raise ValueError(
                f"系统内置 Skill key 与 SKILL.md name 不一致: {definition.key} != {package.name}"
            )
        manifest = copy.deepcopy(package.manifest)
        metadata = manifest.setdefault("metadata", {})
        if definition.execution:
            metadata["execution"] = copy.deepcopy(definition.execution)
        manifest["source"] = {
            "type": "builtin",
            "builtinKey": definition.key,
            "sourceRef": definition.version,
            "packageSha256": package.content_hash,
        }
        package.version = definition.version
        package.manifest = manifest
        package.package_filename = f"{definition.key}-{definition.version}.zip"
        return package

    async def _install_package(
        self,
        workspace_id: str,
        definition: BuiltinSkillDefinition,
        package: ImportedSkillPackage,
        *,
        existing: WorkspaceSkill | None,
    ) -> WorkspaceSkill:
        skill_id = existing.id if existing else self._stable_skill_id(workspace_id, definition.key)
        object_key = await self._storage.upload_package(
            workspace_id=workspace_id,
            skill_id=skill_id,
            skill_name=package.name,
            content_hash=package.content_hash,
            package_bytes=package.package_bytes,
            package_filename=package.package_filename,
        )
        return await self._repo.upsert(
            {
                "id": skill_id,
                "workspace_id": workspace_id,
                "name": package.name,
                "description": package.description,
                "content": package.content,
                "source_type": "builtin",
                "source_url": "",
                "source_ref": definition.version,
                "source_path": package.source_path,
                "version": definition.version,
                "content_hash": package.content_hash,
                "package_manifest": package.manifest,
                "package_files": {},
                "package_object_key": object_key,
                "package_filename": package.package_filename,
                "package_size": len(package.package_bytes),
                "package_mime_type": "application/zip",
                "trust_status": "verified",
                "enabled": existing.enabled if existing is not None else definition.enabled_by_default,
            }
        )

    @staticmethod
    def _stable_skill_id(workspace_id: str, key: str) -> str:
        digest = hashlib.sha256(f"builtin:{workspace_id}:{key}".encode("utf-8")).hexdigest()
        return f"builtin_{digest[:24]}"
