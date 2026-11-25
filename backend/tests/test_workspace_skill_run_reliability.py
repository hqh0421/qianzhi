"""10 P0-2 Skill 执行可靠性回归矩阵：故障注入 + Run 生命周期持久化。

固定评测口径（PRD 模块 10 §3.2 S5）：成功/非零退出/Runner 不可达/Runner 超时/
HTTP 错误/无效响应/runId 不匹配/未知状态/包哈希不符/参数超限/产物路径不安全/
产物校验和不符/产物持久化失败回滚——每个出口断言稳定原因码
（data.errorCode 与 10/W1 工具契约同构）与 Run 行终态。

Runner 走 httpx.MockTransport 故障注入（离线可回归）；真实 Skill Runner
容器 E2E 属部署后采样（同 10/W3~W4 真实站点口径）。
"""

from __future__ import annotations

import base64
import hashlib
from unittest.mock import AsyncMock

import httpx
import pytest

from app.models.workspace_skill import WorkspaceSkill
from app.models.workspace_skill_run import WorkspaceSkillRun
from app.services.skill_run_errors import SKILL_RUN_REASON_CODES, SkillRunError
from app.services.workspace_skill_run_service import WorkspaceSkillRunService, serialize_skill_run
from app.services.workspace_skill_runner_service import WorkspaceSkillRunnerService


class _FakeFileService:
    def __init__(self, fail_after: int | None = None) -> None:
        self.created: list[dict] = []
        self.deleted: list[tuple[str, str]] = []
        self.fail_after = fail_after

    async def create_file(self, **kwargs) -> dict:
        if self.fail_after is not None and len(self.created) >= self.fail_after:
            raise RuntimeError("storage failed")
        file_id = f"file_{len(self.created) + 1}"
        stored = {"id": file_id, "key": f"workspace/x/files/{file_id}", **kwargs}
        self.created.append(stored)
        return stored

    async def permanent_delete_file(self, file_id: str, workspace_id: str) -> None:
        self.deleted.append((file_id, workspace_id))


class _FakeRunService(WorkspaceSkillRunService):
    """无 DB 的 Run 记录内存版：行存 dict，生命周期语义与真实现同构。"""

    def __init__(self) -> None:  # noqa: D107 - 不调用父类初始化（无 session）
        self.rows: dict[str, WorkspaceSkillRun] = {}

    async def record_started(self, *, skill, runner_run_id: str, package_sha256: str) -> str:
        row = WorkspaceSkillRun(
            id=runner_run_id,
            workspace_id=str(skill.workspace_id),
            skill_id=str(skill.id),
            skill_name=str(skill.name),
            skill_version=str(getattr(skill, "version", "") or ""),
            package_sha256=package_sha256,
            runner_run_id=runner_run_id,
        )
        row.status = "running"
        self.rows[runner_run_id] = row
        return runner_run_id

    async def record_succeeded(self, run_id, *, duration_ms, artifact_count, stdout_chars, stderr_chars) -> None:
        row = self.rows[run_id]
        row.status = "succeeded"
        row.duration_ms = duration_ms
        row.artifact_count = artifact_count
        row.stdout_chars = stdout_chars
        row.stderr_chars = stderr_chars

    async def record_failed(self, run_id, *, error: SkillRunError) -> None:
        row = self.rows[run_id]
        row.status = "timed_out" if error.code == "skill_runner_timeout" else "failed"
        row.error_code = error.code
        row.error_detail = error.summary


def _skill(content_hash: str | None = None) -> WorkspaceSkill:
    return WorkspaceSkill(
        id="skill-1",
        workspace_id="workspace-1",
        name="report-generator",
        content_hash=content_hash or hashlib.sha256(b"package").hexdigest(),
        package_object_key="workspace/workspace-1/skills/skill-1/hash_report.zip",
        package_manifest={
            "metadata": {
                "execution": {"runtime": "python", "entrypoint": "scripts/main.py", "timeoutSeconds": 30}
            }
        },
        enabled=True,
        trust_status="verified",
    )


def _runner_response_handler(status: str = "succeeded", **overrides):
    def handler(request: httpx.Request) -> httpx.Response:
        payload = __import__("json").loads(request.content)
        body = {
            "runId": payload["runId"],
            "status": status,
            "exitCode": 0 if status == "succeeded" else 1,
            "durationMs": 12,
            "stdout": "done",
            "stderr": "",
            "artifacts": [],
            "error": "",
        }
        body.update(overrides)
        return httpx.Response(200, json=body)

    return handler


def _make_service(handler=None, *, file_service=None, package: bytes = b"package"):
    package_storage = AsyncMock()
    package_storage.download_package.return_value = package
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler or _runner_response_handler()),
        base_url="http://runner",
    )
    service = WorkspaceSkillRunnerService(
        package_storage=package_storage,
        file_service=file_service or _FakeFileService(),
        client=client,
        run_service=_FakeRunService(),
    )
    return service, service._run_service


@pytest.mark.asyncio
async def test_successful_run_records_succeeded_terminal_state() -> None:
    service, runs = _make_service()
    result = await service.run(_skill(), {})
    assert result["status"] == "succeeded"
    row = runs.rows[result["runId"]]
    assert row.status == "succeeded"
    assert row.error_code is None
    assert row.stdout_chars == len("done")


@pytest.mark.asyncio
async def test_non_zero_exit_maps_to_skill_execution_failed() -> None:
    service, runs = _make_service(handler=_runner_response_handler("failed", stderr="boom", exitCode=2))
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_execution_failed"
    assert exc_info.value.exit_code == 2
    assert exc_info.value.data()["recoverable"] is False
    row = list(runs.rows.values())[0]
    assert row.status == "failed"
    assert row.error_code == "skill_execution_failed"


@pytest.mark.asyncio
async def test_runner_unreachable_maps_to_retryable_code_and_failed_row() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    service, runs = _make_service(handler=handler)
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_runner_unreachable"
    assert exc_info.value.data()["outcome"] == "retry_later"
    assert list(runs.rows.values())[0].error_code == "skill_runner_unreachable"


@pytest.mark.asyncio
async def test_runner_timeout_maps_to_timed_out_row() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    service, runs = _make_service(handler=handler)
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_runner_timeout"
    assert exc_info.value.data()["recoverable"] is True
    assert list(runs.rows.values())[0].status == "timed_out"


@pytest.mark.asyncio
async def test_runner_http_error_maps_to_code() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="overloaded")

    service, runs = _make_service(handler=handler)
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_runner_http_error"
    assert "503" in exc_info.value.summary


@pytest.mark.asyncio
async def test_invalid_runner_payload_rejected() -> None:
    service, runs = _make_service(handler=lambda request: httpx.Response(200, json={"unexpected": True}))
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code in {"skill_runner_run_id_mismatch", "skill_runner_unknown_status"}
    assert list(runs.rows.values())[0].error_code == exc_info.value.code


@pytest.mark.asyncio
async def test_package_hash_mismatch_fails_before_runner_call() -> None:
    service, runs = _make_service()
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(content_hash=hashlib.sha256(b"other").hexdigest()), {})
    assert exc_info.value.code == "skill_package_hash_mismatch"
    assert exc_info.value.data()["stage"] == "validate"
    row = list(runs.rows.values())[0]
    assert row.status == "failed"
    assert row.error_code == "skill_package_hash_mismatch"


@pytest.mark.asyncio
async def test_params_too_large_rejected(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.workspace_skill_runner_service.settings.skill_runner_max_input_bytes", 8
    )
    service, runs = _make_service()
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {"title": "x" * 100})
    assert exc_info.value.code == "skill_params_too_large"


@pytest.mark.asyncio
async def test_unsafe_artifact_path_rejected() -> None:
    artifact = b"data"
    service, runs = _make_service(
        handler=_runner_response_handler(
            artifacts=[
                {
                    "path": "../escape.txt",
                    "mimeType": "text/plain",
                    "size": len(artifact),
                    "sha256": hashlib.sha256(artifact).hexdigest(),
                    "contentBase64": base64.b64encode(artifact).decode(),
                }
            ]
        )
    )
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_artifact_path_unsafe"
    assert exc_info.value.data()["stage"] == "persist"


@pytest.mark.asyncio
async def test_artifact_checksum_mismatch_rejected() -> None:
    artifact = b"data"
    service, runs = _make_service(
        handler=_runner_response_handler(
            artifacts=[
                {
                    "path": "report.txt",
                    "mimeType": "text/plain",
                    "size": len(artifact),
                    "sha256": hashlib.sha256(b"tampered").hexdigest(),
                    "contentBase64": base64.b64encode(artifact).decode(),
                }
            ]
        )
    )
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_artifact_checksum_mismatch"


@pytest.mark.asyncio
async def test_artifact_persist_failure_rolls_back_and_records() -> None:
    first = b"first"
    second = b"second"
    file_service = _FakeFileService(fail_after=1)
    service, runs = _make_service(
        handler=_runner_response_handler(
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
            ]
        ),
        file_service=file_service,
    )
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(_skill(), {})
    assert exc_info.value.code == "skill_artifact_persist_failed"
    assert file_service.deleted, "已注册产物必须补偿回滚"
    assert list(runs.rows.values())[0].error_code == "skill_artifact_persist_failed"


@pytest.mark.asyncio
async def test_trust_gate_rejects_unverified_before_runner() -> None:
    service, runs = _make_service()
    skill = _skill()
    skill.trust_status = "unverified"
    with pytest.raises(SkillRunError) as exc_info:
        await service.run(skill, {})
    assert exc_info.value.code == "skill_trust_not_verified"
    assert list(runs.rows.values())[0].error_code == "skill_trust_not_verified"


def test_all_reason_codes_are_registered_and_contract_shaped() -> None:
    for code, reason in SKILL_RUN_REASON_CODES.items():
        assert reason.code == code
        assert reason.stage in {"validate", "run", "persist"}
        assert reason.outcome in {"source_skipped", "retry_later"}
        error = SkillRunError(code)
        data = error.data()
        assert data["errorCode"] == code
        assert data["stage"] == reason.stage
        assert data["recoverable"] == reason.recoverable
        assert data["outcome"] == reason.outcome


def test_skill_run_error_rejects_unregistered_code() -> None:
    with pytest.raises(ValueError, match="未登记"):
        SkillRunError("made_up_code")


@pytest.mark.asyncio
async def test_serialize_skill_run_shape() -> None:
    service, runs = _make_service()
    result = await service.run(_skill(), {})
    row = runs.rows[result["runId"]]
    payload = serialize_skill_run(row)
    assert payload["runId"] == result["runId"]
    assert payload["status"] == "succeeded"
    assert payload["skillName"] == "report-generator"
    assert "errorCode" in payload
