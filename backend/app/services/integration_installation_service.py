from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from sqlalchemy import select

from app.models.integration_action_binding import IntegrationActionBinding
from app.models.integration_connection import IntegrationConnection
from app.models.integration_installation import IntegrationInstallation
from app.models.workflow import Workflow, WorkflowNode
from app.repositories.integration_installation_repository import IntegrationInstallationRepository
from app.services.integration_catalog_service import (
    get_catalog_item,
    get_catalog_release,
    get_current_catalog_release,
    list_catalog_releases,
)
from app.services.integration_release_artifact_service import IntegrationReleaseArtifactService


def _semver_tuple(version: str) -> tuple[int, int, int]:
    try:
        parts = tuple(int(part) for part in version.split("."))
    except ValueError as exc:
        raise ValueError("插件版本不是有效的 SemVer") from exc
    if len(parts) != 3 or any(part < 0 for part in parts):
        raise ValueError("插件版本不是有效的 SemVer")
    return parts


class IntegrationInstallationService:
    """Manage workspace installation state without holding connection secrets."""

    def __init__(self, session):
        self._session = session
        self._repo = IntegrationInstallationRepository(session)

    async def list_installations(self, workspace_id: str) -> list[IntegrationInstallation]:
        return await self._repo.list_all(workspace_id)

    async def get_installation(
        self,
        *,
        workspace_id: str,
        installation_id: str,
    ) -> IntegrationInstallation | None:
        return await self._repo.get(workspace_id, installation_id)

    async def install(
        self,
        *,
        workspace_id: str,
        plugin_id: str,
        installed_by: str | None,
    ) -> tuple[IntegrationInstallation, bool]:
        catalog_item = get_catalog_item(plugin_id)
        if catalog_item is None:
            raise ValueError("不支持安装该插件")
        IntegrationReleaseArtifactService().verify(catalog_item.id, catalog_item.version)
        existing = await self._repo.get_by_plugin(workspace_id, plugin_id)
        if existing is not None:
            return existing, False
        record = await self._repo.create(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "plugin_id": plugin_id,
                "version": catalog_item.version,
                "status": "configuration_required",
                "enabled": True,
                "config": {},
                "installed_by": installed_by,
            }
        )
        return record, True

    async def set_enabled(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        enabled: bool,
    ) -> IntegrationInstallation:
        record = await self._repo.get(workspace_id, installation_id)
        if record is None:
            raise ValueError("插件安装记录不存在")
        record.enabled = enabled
        record.status = "configuration_required" if enabled else "disabled"
        return record

    async def get_impact(
        self,
        *,
        workspace_id: str,
        installation_id: str,
    ) -> dict[str, object]:
        record = await self._repo.get(workspace_id, installation_id)
        if record is None:
            raise ValueError("插件安装记录不存在")
        connections_result = await self._session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.workspace_id == workspace_id,
                IntegrationConnection.installation_id == installation_id,
            )
        )
        connections = list(connections_result.scalars().all())
        connection_ids = {connection.id for connection in connections}

        bindings: list[IntegrationActionBinding] = []
        if connection_ids:
            bindings_result = await self._session.execute(
                select(IntegrationActionBinding).where(
                    IntegrationActionBinding.workspace_id == workspace_id,
                    IntegrationActionBinding.connection_id.in_(connection_ids),
                )
            )
            bindings = list(bindings_result.scalars().all())

        target_release = get_current_catalog_release(record.plugin_id)
        installed_release = get_catalog_release(record.plugin_id, record.version)
        release_actions = set(target_release.actions if target_release is not None else ())
        if installed_release is not None:
            release_actions.update(installed_release.actions)
        action_prefixes = tuple(f"{action.replace('.', '_')}_" for action in sorted(release_actions))
        connection_suffixes = tuple(
            f"_{connection_id.replace('-', '')[:16]}" for connection_id in sorted(connection_ids)
        )
        workflow_rows: list[tuple[WorkflowNode, Workflow]] = []
        if action_prefixes or connection_suffixes:
            workflow_result = await self._session.execute(
                select(WorkflowNode, Workflow)
                .join(Workflow, Workflow.id == WorkflowNode.workflow_id)
                .where(
                    Workflow.tenant_id == workspace_id,
                    WorkflowNode.node_type == "tool",
                )
            )
            for node, workflow in workflow_result.all():
                config = node.config if isinstance(node.config, dict) else {}
                tool_name = str(config.get("tool") or config.get("toolName") or "")
                matches_action = bool(action_prefixes) and tool_name.startswith(action_prefixes)
                matches_connection = bool(connection_suffixes) and tool_name.endswith(connection_suffixes)
                if matches_action or matches_connection:
                    workflow_rows.append((node, workflow))

        resources: list[dict[str, str]] = []
        resources.extend(
            {
                "resource_type": "connection",
                "resource_id": connection.id,
                "name": connection.display_name or connection.provider,
                "detail": connection.status,
            }
            for connection in connections
        )
        enabled_bindings = [binding for binding in bindings if binding.enabled and binding.exposed]
        resources.extend(
            {
                "resource_type": "action_binding",
                "resource_id": binding.id,
                "name": binding.action_id,
                "detail": binding.approval_mode,
            }
            for binding in enabled_bindings
        )
        workflow_resources: dict[str, tuple[str, list[str]]] = {}
        for node, workflow in workflow_rows:
            workflow_name, node_details = workflow_resources.setdefault(workflow.id, (workflow.name, []))
            node_details.append(f"{node.title} ({node.id})")
            workflow_resources[workflow.id] = (workflow_name, node_details)
        resources.extend(
            {
                "resource_type": "workflow",
                "resource_id": workflow_id,
                "name": workflow_name,
                "detail": "、".join(sorted(node_details)),
            }
            for workflow_id, (workflow_name, node_details) in workflow_resources.items()
        )
        resources.sort(key=lambda item: (item["resource_type"], item["resource_id"], item["detail"]))
        impact_payload = {
            "installation_id": record.id,
            "plugin_id": record.plugin_id,
            "connection_count": len(connections),
            "enabled_action_count": len(enabled_bindings),
            "workflow_count": len(workflow_resources),
            "resources": resources,
        }
        impact_hash = hashlib.sha256(
            json.dumps(
                {
                    "version": record.version,
                    **impact_payload,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        return {**impact_payload, "impact_hash": impact_hash}

    async def preview_upgrade(
        self,
        *,
        workspace_id: str,
        installation_id: str,
    ) -> dict[str, object]:
        record = await self._repo.get(workspace_id, installation_id)
        if record is None:
            raise ValueError("插件安装记录不存在")
        target = get_current_catalog_release(record.plugin_id)
        if target is None:
            raise ValueError("插件已不在当前目录中")
        current = get_catalog_release(record.plugin_id, record.version)
        update_available = _semver_tuple(target.version) > _semver_tuple(record.version)
        baseline_available = current is not None
        current_actions = current.actions if current is not None else frozenset()
        current_permissions = current.permissions if current is not None else frozenset()
        current_data = current.data_classifications if current is not None else frozenset()
        added_actions = sorted(target.actions - current_actions)
        removed_actions = sorted(current_actions - target.actions)
        added_permissions = sorted(target.permissions - current_permissions)
        removed_permissions = sorted(current_permissions - target.permissions)
        added_data = sorted(target.data_classifications - current_data)
        removed_data = sorted(current_data - target.data_classifications)
        security_or_compatibility_change = bool(
            added_actions or removed_actions or added_permissions or removed_permissions or added_data or removed_data
        )
        risk_level = "none"
        if update_available:
            risk_level = "high" if security_or_compatibility_change or not baseline_available else "low"
        return {
            "installation_id": record.id,
            "plugin_id": record.plugin_id,
            "current_version": record.version,
            "target_version": target.version,
            "update_available": update_available,
            "diff": {
                "baseline_available": baseline_available,
                "added_actions": added_actions,
                "removed_actions": removed_actions,
                "added_permissions": added_permissions,
                "removed_permissions": removed_permissions,
                "added_data_classifications": added_data,
                "removed_data_classifications": removed_data,
                "release_notes": list(target.release_notes),
                "risk_level": risk_level,
                "review_required": update_available,
            },
            "impact": await self.get_impact(
                workspace_id=workspace_id,
                installation_id=installation_id,
            ),
        }

    async def upgrade(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        expected_current_version: str,
        target_version: str,
        expected_impact_hash: str,
        confirmed: bool,
    ) -> IntegrationInstallation:
        if not confirmed:
            raise ValueError("插件升级必须经过显式审阅确认")
        record = await self._repo.get_for_update(workspace_id, installation_id)
        if record is None:
            raise ValueError("插件安装记录不存在")
        if record.version != expected_current_version:
            raise ValueError("插件版本已变化，请重新获取升级预览")
        catalog_item = get_catalog_item(record.plugin_id)
        if catalog_item is None or target_version != catalog_item.version:
            raise ValueError("目标版本不是当前目录发布版本")
        if _semver_tuple(target_version) <= _semver_tuple(record.version):
            raise ValueError("当前没有可用的插件更新")
        impact = await self.get_impact(workspace_id=workspace_id, installation_id=installation_id)
        if impact["impact_hash"] != expected_impact_hash:
            raise ValueError("受影响资源已变化，请重新审阅升级影响")
        IntegrationReleaseArtifactService().verify(record.plugin_id, target_version)
        record.version = target_version
        return record

    async def preview_rollback(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        target_version: str = "",
    ) -> dict[str, object]:
        record = await self._repo.get(workspace_id, installation_id)
        if record is None:
            raise ValueError("Integration installation does not exist.")
        current = get_catalog_release(record.plugin_id, record.version)
        if not target_version:
            target_version = next(
                (
                    release.version
                    for release in list_catalog_releases(record.plugin_id)
                    if _semver_tuple(release.version) < _semver_tuple(record.version)
                ),
                "",
            )
        target = get_catalog_release(record.plugin_id, target_version)
        if current is None or target is None:
            raise ValueError("Current or target release is not present in the immutable archive.")
        if _semver_tuple(target.version) >= _semver_tuple(record.version):
            raise ValueError("Rollback target must be older than the installed version.")
        verifier = IntegrationReleaseArtifactService()
        verifier.verify(record.plugin_id, record.version)
        verifier.verify(record.plugin_id, target.version)
        return {
            "installation_id": record.id,
            "plugin_id": record.plugin_id,
            "current_version": record.version,
            "target_version": target.version,
            "rollback_available": True,
            "diff": {
                "baseline_available": True,
                "added_actions": sorted(target.actions - current.actions),
                "removed_actions": sorted(current.actions - target.actions),
                "added_permissions": sorted(target.permissions - current.permissions),
                "removed_permissions": sorted(current.permissions - target.permissions),
                "added_data_classifications": sorted(target.data_classifications - current.data_classifications),
                "removed_data_classifications": sorted(current.data_classifications - target.data_classifications),
                "release_notes": list(target.release_notes),
                "risk_level": "high",
                "review_required": True,
            },
            "impact": await self.get_impact(
                workspace_id=workspace_id,
                installation_id=installation_id,
            ),
        }

    async def rollback(
        self,
        *,
        workspace_id: str,
        installation_id: str,
        expected_current_version: str,
        target_version: str,
        expected_impact_hash: str,
        confirmed: bool,
    ) -> tuple[IntegrationInstallation, int]:
        if not confirmed:
            raise ValueError("Integration rollback requires explicit confirmation.")
        record = await self._repo.get_for_update(workspace_id, installation_id)
        if record is None:
            raise ValueError("Integration installation does not exist.")
        if record.version != expected_current_version:
            raise ValueError("Integration version changed; review the rollback again.")
        preview = await self.preview_rollback(
            workspace_id=workspace_id,
            installation_id=installation_id,
            target_version=target_version,
        )
        if preview["impact"]["impact_hash"] != expected_impact_hash:
            raise ValueError("Affected resources changed; review the rollback again.")
        target = get_catalog_release(record.plugin_id, target_version)
        if target is None:
            raise ValueError("Rollback target is not archived.")
        connections_result = await self._session.execute(
            select(IntegrationConnection.id).where(
                IntegrationConnection.workspace_id == workspace_id,
                IntegrationConnection.installation_id == installation_id,
            )
        )
        connection_ids = set(connections_result.scalars().all())
        disabled_count = 0
        if connection_ids:
            bindings_result = await self._session.execute(
                select(IntegrationActionBinding).where(
                    IntegrationActionBinding.workspace_id == workspace_id,
                    IntegrationActionBinding.connection_id.in_(connection_ids),
                )
            )
            for binding in bindings_result.scalars().all():
                if binding.action_id not in target.actions and (binding.enabled or binding.exposed):
                    binding.enabled = False
                    binding.exposed = False
                    disabled_count += 1
        record.version = target_version
        return record, disabled_count

    async def uninstall(self, *, workspace_id: str, installation_id: str) -> bool:
        return await self._repo.delete(workspace_id, installation_id)
