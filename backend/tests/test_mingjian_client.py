"""明鉴客户端契约测试：全部走 httpx.MockTransport，不联网、不依赖明鉴栈。"""

from __future__ import annotations

import json

import httpx
import pytest

from app.integrations.mingjian.client import MingjianClient
from app.integrations.mingjian.errors import (
    MingjianContractError,
    MingjianDisabledError,
    MingjianRejectedError,
    MingjianUnavailableError,
)

BASE = "http://mingjian.test/api"


def _client(handler, **kwargs) -> MingjianClient:
    return MingjianClient(
        BASE,
        workspace="default",
        project_name="qianzhi-rsi",
        transport=httpx.MockTransport(handler),
        allow_private_network=True,
        **kwargs,
    )


def test_settings_disabled_raises():
    from app.config import settings

    original = settings.mingjian_eval_enabled
    settings.mingjian_eval_enabled = False
    try:
        with pytest.raises(MingjianDisabledError):
            MingjianClient.from_settings()
    finally:
        settings.mingjian_eval_enabled = original


@pytest.mark.asyncio
async def test_find_dataset_ignores_fuzzy_name_matches():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/v1/private/datasets")
        return httpx.Response(
            200,
            json={
                "content": [
                    {"id": "other", "name": "rsi-research-golden-aaaaaaaa"},
                    {"id": "hit", "name": "rsi-research-golden-bbbbbbbb"},
                ],
                "total": 2,
            },
        )

    client = _client(handler)
    found = await client.find_dataset("rsi-research-golden-bbbbbbbb")
    assert found is not None
    assert found.dataset_id == "hit"


@pytest.mark.asyncio
async def test_find_dataset_returns_none_when_absent():
    client = _client(lambda request: httpx.Response(200, json={"content": [], "total": 0}))
    assert await client.find_dataset("missing") is None


@pytest.mark.asyncio
async def test_ensure_dataset_creates_then_inserts_items():
    calls: list[tuple[str, str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        calls.append((request.method, request.url.path, body))
        if request.method == "GET":
            return httpx.Response(200, json={"content": [], "total": 0})
        if request.method == "POST":
            return httpx.Response(
                201, headers={"Location": f"{BASE}/v1/private/datasets/ds-1"}
            )
        return httpx.Response(204)

    client = _client(handler)
    ref = await client.ensure_dataset(
        "rsi-research-golden-cccccccc",
        items=[{"caseId": "c1", "userMessage": "hi", "tags": ["golden", "train"]}],
    )

    assert ref.created is True
    assert ref.dataset_id == "ds-1"
    methods = [call[0] for call in calls]
    assert methods == ["GET", "POST", "PUT"]

    insert_body = calls[-1][2]
    assert insert_body["dataset_name"] == "rsi-research-golden-cccccccc"
    assert insert_body["project_name"] == "qianzhi-rsi"
    item = insert_body["items"][0]
    assert item["source"] == "sdk"
    assert item["tags"] == ["golden", "train"]
    assert item["data"]["caseId"] == "c1"


@pytest.mark.asyncio
async def test_ensure_dataset_on_existing_writes_nothing():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(200, json={"content": [{"id": "ds-1", "name": "same"}], "total": 1})

    client = _client(handler)
    ref = await client.ensure_dataset("same", items=[{"caseId": "c1"}])
    assert ref.created is False
    assert calls == ["GET"]


@pytest.mark.asyncio
async def test_create_dataset_conflict_falls_back_to_existing():
    state = {"posts": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            state["posts"] += 1
            return httpx.Response(409, json={"detail": "Dataset name exists"})
        return httpx.Response(200, json={"content": [{"id": "ds-9", "name": "dup"}], "total": 1})

    client = _client(handler)
    # 直接走 create_dataset：并发场景下先查后建之间可能有别人建过，409 必须按"已存在"处理。
    ref = await client.create_dataset("dup")
    assert ref.dataset_id == "ds-9"
    assert state["posts"] == 1


@pytest.mark.asyncio
async def test_rejection_surfaces_detail():
    client = _client(
        lambda request: httpx.Response(422, json={"detail": "mapping.input is required"})
    )
    with pytest.raises(MingjianRejectedError) as excinfo:
        await client.find_dataset("x")
    assert excinfo.value.status_code == 422
    assert "mapping.input" in excinfo.value.detail


@pytest.mark.asyncio
async def test_server_error_is_unavailable():
    client = _client(lambda request: httpx.Response(503, text="down"))
    with pytest.raises(MingjianUnavailableError) as excinfo:
        await client.probe()
    assert excinfo.value.status_code == 503


@pytest.mark.asyncio
async def test_timeout_is_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("boom", request=request)

    client = _client(handler)
    with pytest.raises(MingjianUnavailableError):
        await client.probe()


@pytest.mark.asyncio
async def test_non_json_is_contract_error():
    client = _client(lambda request: httpx.Response(200, text="<html>proxy</html>"))
    with pytest.raises(MingjianContractError):
        await client.probe()


@pytest.mark.asyncio
async def test_probe_requires_content_field():
    client = _client(lambda request: httpx.Response(200, json={"items": []}))
    with pytest.raises(MingjianContractError):
        await client.probe()


@pytest.mark.asyncio
async def test_sends_workspace_and_api_key_headers():
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.headers))
        return httpx.Response(200, json={"content": [], "total": 0})

    client = _client(handler, api_key="secret-key")
    await client.probe()
    assert seen["comet-workspace"] == "default"
    assert seen["authorization"] == "secret-key"


@pytest.mark.asyncio
async def test_create_evaluation_job_payload_and_parsing():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            201,
            json={
                "id": "job-1",
                "experiment_id": "exp-1",
                "status": "queued",
                "total": 18,
                "completed": 0,
                "failed": 0,
            },
        )

    client = _client(handler)
    job = await client.create_evaluation_job(
        connection_id="conn-1", agent_id="research", dataset_id="ds-1"
    )

    assert job.job_id == "job-1"
    assert job.experiment_id == "exp-1"
    assert job.is_terminal is False
    assert captured["provider"] == "qianzhi"
    assert captured["agent"] == {"id": "research"}
    assert captured["dataset_id"] == "ds-1"
    assert captured["mapping"] == {"input": "$.userMessage"}
    assert captured["execution"]["timeout_seconds"] == 120
    assert "pass_threshold" not in captured


@pytest.mark.asyncio
async def test_preflight_uses_preflight_path(caplog):
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, json={"valid": True})

    client = _client(handler)
    job = await client.create_evaluation_job(
        connection_id="conn-1", agent_id="research", dataset_id="ds-1", preflight=True
    )
    assert paths[-1].endswith("/evaluation-jobs/preflight")
    assert job.status == "preflight"


@pytest.mark.asyncio
async def test_terminal_status_detected():
    client = _client(
        lambda request: httpx.Response(200, json={"id": "job-2", "status": "cancelled"})
    )
    job = await client.get_evaluation_job("job-2")
    assert job.is_terminal is True


@pytest.mark.asyncio
async def test_job_without_status_is_contract_error():
    client = _client(lambda request: httpx.Response(200, json={"id": "job-3"}))
    with pytest.raises(MingjianContractError):
        await client.get_evaluation_job("job-3")


@pytest.mark.asyncio
async def test_completed_items_parsing():
    client = _client(
        lambda request: httpx.Response(
            200, json={"job_id": "job-1", "dataset_item_ids": ["a", "b"]}
        )
    )
    assert await client.completed_items("job-1") == ["a", "b"]


@pytest.mark.asyncio
async def test_private_url_blocked_when_not_allowed():
    client = MingjianClient(
        "http://localhost:8080/api",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
        allow_private_network=False,
    )
    with pytest.raises(MingjianRejectedError) as excinfo:
        await client.probe()
    assert excinfo.value.status_code == 0
