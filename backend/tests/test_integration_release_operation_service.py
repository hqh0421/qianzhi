from types import SimpleNamespace

import pytest

from app.services.integration_release_operation_service import (
    IntegrationReleaseOperationService,
    classify_release_operation_error,
)


class FakeSession:
    def __init__(self, values=None):
        self.values = list(values or [])
        self.added = []
        self.statements = []

    async def scalar(self, statement):
        self.statements.append(statement)
        return self.values.pop(0) if self.values else None

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        return None


def test_release_error_classification_never_returns_raw_error_text():
    assert classify_release_operation_error(ValueError("impact changed")) == "impact_conflict"
    assert classify_release_operation_error(ValueError("version changed")) == "version_conflict"
    assert classify_release_operation_error(ValueError("manifest signature invalid")) == "archive_verification_failed"
    assert classify_release_operation_error(ValueError("插件升级必须经过显式审阅确认")) == "confirmation_required"
    assert classify_release_operation_error(ValueError("受影响资源已变化")) == "impact_conflict"
    assert classify_release_operation_error(ValueError("插件版本已变化")) == "version_conflict"
    assert classify_release_operation_error(ValueError("发布物签名无效")) == "archive_verification_failed"
    assert classify_release_operation_error(ValueError("what?")) == "invalid_target"
    assert classify_release_operation_error(RuntimeError("token=must-not-leak")) == "internal_error"


@pytest.mark.asyncio
async def test_start_release_operation_is_workspace_scoped():
    installation = SimpleNamespace(plugin_id="github")
    session = FakeSession([installation])
    operation = await IntegrationReleaseOperationService(session).start(
        workspace_id="workspace-a",
        installation_id="install-a",
        operation_type="upgrade",
        expected_current_version="0.3.7",
        target_version="1.0.0",
        impact_hash="a" * 64,
        actor_user_id="user-a",
    )
    assert operation.status == "in_progress"
    assert operation.error_code == ""
    assert operation.recovery_action == "wait"
    assert session.added == [operation]


@pytest.mark.asyncio
async def test_start_release_operation_rejects_missing_scoped_installation():
    with pytest.raises(ValueError, match="does not exist"):
        await IntegrationReleaseOperationService(FakeSession()).start(
            workspace_id="workspace-b",
            installation_id="install-a",
            operation_type="rollback",
            expected_current_version="1.0.0",
            target_version="0.3.7",
            impact_hash="b" * 64,
            actor_user_id="user-b",
        )


@pytest.mark.asyncio
async def test_release_operation_transitions_lock_and_sanitize_failure_code():
    operation = SimpleNamespace(status="in_progress", error_code="", recovery_action="wait")
    session = FakeSession([operation])
    await IntegrationReleaseOperationService(session).mark_failed(
        workspace_id="workspace-a",
        operation_id="operation-a",
        error_code="provider returned token=secret",
    )
    assert "FOR UPDATE" in str(session.statements[0])
    assert operation.status == "failed"
    assert operation.error_code == "internal_error"
    assert operation.recovery_action == "review_and_retry"

    succeeded = SimpleNamespace(status="in_progress", error_code="", recovery_action="wait")
    success_session = FakeSession([succeeded])
    await IntegrationReleaseOperationService(success_session).mark_succeeded(
        workspace_id="workspace-a",
        operation_id="operation-b",
    )
    assert succeeded.status == "succeeded"
    assert succeeded.recovery_action == "none"
