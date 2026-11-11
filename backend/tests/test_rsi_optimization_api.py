"""一键优化端点的契约单测（FR-18）。

用 TestClient + 依赖覆盖跑真实路由，服务层打桩；验证的是「客户只发一个空请求体也能发起」
以及失败时状态码与 fail-closed 语义，不依赖真实数据库或 Celery。
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import harness_rsi
from app.api.v1.identity import current_workspace_context, require_csrf_token
from app.services import harness_optimization_service as optimization_service
from app.services.harness_optimization_service import (
    OptimizationConflictError,
    OptimizationUnavailableError,
    UnknownScenarioError,
)

PREFIX = "/api/v1/agents/registry/rsi"


def _row(**overrides):
    values = dict(
        id="opt-1",
        workspace_id="ws-1",
        subagent_id="research",
        status="queued",
        phase="baseline",
        focus="",
        budget_tokens=200_000,
        baseline_experiment_id=None,
        candidate_experiment_id=None,
        recommendation="",
        recommendation_label="",
        eligible_candidate_ids=[],
        error_code="",
        error_message="",
        created_at=None,
        updated_at=None,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(harness_rsi.router, prefix="/api/v1/agents/registry")
    context = SimpleNamespace(
        workspace_id="ws-1", user=SimpleNamespace(id="u-1", is_superuser=True)
    )
    app.dependency_overrides[current_workspace_context] = lambda: context
    app.dependency_overrides[require_csrf_token] = lambda: None
    session = SimpleNamespace(close=AsyncMock())
    monkeypatch.setattr(
        harness_rsi,
        "session_factory",
        SimpleNamespace(create_session=lambda: session),
    )
    return TestClient(app)


async def _fake_resolve(session, *, workspace_id, model_config_id=""):
    return "model-1"


async def _fake_start(session, **kwargs):
    return _row()


def _patch_start(monkeypatch, *, start=None, dispatch=True):
    monkeypatch.setattr(optimization_service, "resolve_model_config_id", _fake_resolve)
    monkeypatch.setattr(optimization_service, "start_optimization", start or _fake_start)
    monkeypatch.setattr(harness_rsi, "_dispatch_optimization", lambda _id: dispatch)


def test_start_with_empty_body(client, monkeypatch):
    _patch_start(monkeypatch)
    response = client.post(f"{PREFIX}/optimizations", json={})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["id"] == "opt-1"
    assert body["subagentId"] == "research"
    assert body["dispatched"] is True
    assert body["status"] == "queued"


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (UnknownScenarioError("无任务集"), 404),
        (OptimizationConflictError("已有进行中的优化"), 409),
        (OptimizationUnavailableError("无可用模型"), 503),
    ],
)
def test_start_maps_precondition_failures(client, monkeypatch, error, status_code):
    async def _raise(session, **kwargs):
        raise error

    _patch_start(monkeypatch, start=_raise)
    response = client.post(f"{PREFIX}/optimizations", json={})
    assert response.status_code == status_code, response.text


def test_dispatch_failure_is_recorded(client, monkeypatch):
    update = AsyncMock()
    _patch_start(monkeypatch, dispatch=False)
    monkeypatch.setattr(optimization_service, "update_optimization", update)
    response = client.post(f"{PREFIX}/optimizations", json={})
    assert response.status_code == 201
    body = response.json()
    assert body["dispatched"] is False
    assert body["status"] == "failed"
    assert update.await_args.kwargs["error_code"] == "dispatch_failed"


def test_detail_returns_phase_and_conclusion(client, monkeypatch):
    async def _get(session, workspace_id, optimization_id):
        return _row(status="succeeded", phase="completed")

    async def _detail(session, row):
        return {
            "id": row.id,
            "subagent_id": row.subagent_id,
            "status": row.status,
            "phase": row.phase,
            "focus": "",
            "budget_tokens": 200_000,
            "baseline_experiment_id": None,
            "candidate_experiment_id": "exp-2",
            "progress": {"percent": 100, "stage": "completed", "stageLabel": "已完成"},
            "recommendation": "better",
            "recommendation_label": "建议采纳",
            "eligible_candidate_ids": ["cand-1"],
            "error_code": "",
            "error_message": "",
            "created_at": None,
            "updated_at": None,
        }

    monkeypatch.setattr(optimization_service, "get_optimization", _get)
    monkeypatch.setattr(optimization_service, "build_detail", _detail)
    response = client.get(f"{PREFIX}/optimizations/opt-1")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["progress"]["percent"] == 100
    assert body["eligibleCandidateIds"] == ["cand-1"]
    assert body["recommendation"] == "better"


def test_list_optimizations(client, monkeypatch):
    async def _list(session, workspace_id, *, limit=20):
        return [_row()]

    monkeypatch.setattr(optimization_service, "list_optimizations", _list)
    response = client.get(f"{PREFIX}/optimizations")
    assert response.status_code == 200, response.text
    assert len(response.json()) == 1
