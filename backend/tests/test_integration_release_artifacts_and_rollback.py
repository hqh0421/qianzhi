import json
import shutil
import tempfile
from types import SimpleNamespace

import pytest

from app.services.integration_catalog_service import list_all_catalog_releases
from app.services.integration_installation_service import IntegrationInstallationService
from app.services.integration_release_artifact_service import (
    _ARCHIVE_ROOT,
    IntegrationReleaseArtifactService,
)


def test_all_catalog_releases_have_valid_ed25519_archives():
    verifier = IntegrationReleaseArtifactService()
    reports = [verifier.verify(plugin_id, release.version) for plugin_id, release in list_all_catalog_releases()]
    assert len(reports) >= 18
    assert all(report["status"] == "verified" for report in reports)
    assert all(report["scanStatus"] == "passed" for report in reports)
    assert all(report["keyStatus"] in {"active", "retired"} for report in reports)
    assert all(len(report["manifestSha256"]) == 64 for report in reports)


def test_release_archive_fails_closed_when_manifest_is_tampered():
    with tempfile.TemporaryDirectory(dir=__file__.rsplit("\\", 1)[0]) as temp_dir:
        archive = __import__("pathlib").Path(temp_dir) / "archive"
        shutil.copytree(_ARCHIVE_ROOT, archive)
        manifest_path = archive / "github" / "1.0.0" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["actions"].append("github.delete_repository")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with pytest.raises(ValueError, match="does not match"):
            IntegrationReleaseArtifactService(archive).verify("github", "1.0.0")


class FakeRepository:
    def __init__(self, row):
        self.row = row

    async def get(self, workspace_id, installation_id):
        if workspace_id == self.row.workspace_id and installation_id == self.row.id:
            return self.row
        return None

    async def get_for_update(self, workspace_id, installation_id):
        return await self.get(workspace_id, installation_id)


class FakeScalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return FakeScalars(self.rows)


class FakeSession:
    def __init__(self, bindings):
        self.responses = [["connection-a"], bindings]

    async def execute(self, _statement):
        return FakeResult(self.responses.pop(0))


@pytest.mark.asyncio
async def test_rollback_verifies_archives_and_disables_actions_missing_from_target():
    installation = SimpleNamespace(
        id="install-a",
        workspace_id="workspace-a",
        plugin_id="github",
        version="1.0.0",
    )
    binding = SimpleNamespace(
        action_id="github.get_me",
        enabled=True,
        exposed=True,
    )
    service = IntegrationInstallationService(FakeSession([binding]))
    service._repo = FakeRepository(installation)

    async def impact(**_kwargs):
        return {
            "installation_id": "install-a",
            "plugin_id": "github",
            "connection_count": 1,
            "enabled_action_count": 1,
            "workflow_count": 0,
            "resources": [],
            "impact_hash": "a" * 64,
        }

    service.get_impact = impact
    preview = await service.preview_rollback(
        workspace_id="workspace-a",
        installation_id="install-a",
        target_version="0.3.7",
    )
    assert preview["rollback_available"] is True
    record, disabled_count = await service.rollback(
        workspace_id="workspace-a",
        installation_id="install-a",
        expected_current_version="1.0.0",
        target_version="0.3.7",
        expected_impact_hash="a" * 64,
        confirmed=True,
    )
    assert record.version == "0.3.7"
    assert disabled_count == 1
    assert binding.enabled is False and binding.exposed is False


def test_release_archive_rejects_tampered_scan_evidence():
    with tempfile.TemporaryDirectory(dir=__file__.rsplit("\\", 1)[0]) as temp_dir:
        archive = __import__("pathlib").Path(temp_dir) / "archive"
        shutil.copytree(_ARCHIVE_ROOT, archive)
        scan_path = archive / "github" / "1.0.0" / "scan.json"
        scan = json.loads(scan_path.read_text(encoding="utf-8"))
        scan["status"] = "passed-with-warning"
        scan_path.write_text(json.dumps(scan), encoding="utf-8")
        with pytest.raises(ValueError, match="scan evidence"):
            IntegrationReleaseArtifactService(archive).verify("github", "1.0.0")


def test_release_archive_rejects_revoked_key_and_unexpected_files():
    with tempfile.TemporaryDirectory(dir=__file__.rsplit("\\", 1)[0]) as temp_dir:
        archive = __import__("pathlib").Path(temp_dir) / "archive"
        shutil.copytree(_ARCHIVE_ROOT, archive)
        trusted_path = archive / "trusted_keys.json"
        trusted = json.loads(trusted_path.read_text(encoding="utf-8"))
        key_id = next(iter(trusted["keys"]))
        trusted["keys"][key_id]["status"] = "revoked"
        trusted_path.write_text(json.dumps(trusted), encoding="utf-8")
        with pytest.raises(ValueError, match="revoked or disabled"):
            IntegrationReleaseArtifactService(archive).verify("github", "1.0.0")

        trusted["keys"][key_id]["status"] = "retired"
        trusted_path.write_text(json.dumps(trusted), encoding="utf-8")
        (archive / "github" / "1.0.0" / "payload.exe").write_bytes(b"blocked")
        with pytest.raises(ValueError, match="unexpected files"):
            IntegrationReleaseArtifactService(archive).verify("github", "1.0.0")
