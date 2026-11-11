"""一键编排任务的离线集成测试（FR-18）。

不连数据库、不派发 Celery、不调真实模型：注入假 session、假实验服务与假执行，
验证两条最容易出错的编排语义 —— 基线全绿不硬造候选、任一阶段失败必须落可查原因。
"""

from __future__ import annotations

import ast
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.agent.rsi.experiment import CaseSpec
from app.core.agent.rsi.proposal import TraceObservation
from app.db import session_factory
from app.services import harness_experiment_service as experiments
from app.services import harness_optimization_service as optimization
from app.services import harness_rsi_proposer_service as proposer
from app.tasks import harness_rsi_tasks as tasks

CASES = [CaseSpec(case_id="c1", split="train", user_message="问题一")]

# get_logger 返回的是标准 logging.Logger：INFO/WARNING 一旦启用，任意结构化 kwargs
# 都会抛 TypeError。这条回归防线覆盖整条 RSI 链路，避免"日志把实验打断"重现。
RSI_SOURCE_FILES = (
    "app/api/v1/harness_rsi.py",
    "app/tasks/harness_rsi_tasks.py",
    "app/services/harness_experiment_service.py",
    "app/services/harness_experiment_executor.py",
    "app/services/harness_rsi_proposer_service.py",
    "app/services/harness_optimization_service.py",
    "app/services/harness_judge_service.py",
    "app/services/harness_release_service.py",
    "app/services/harness_candidate_binding_service.py",
)
_LOG_METHODS = {"debug", "info", "warning", "error", "critical", "exception", "log"}
_STANDARD_LOG_KWARGS = {"exc_info", "stack_info", "stacklevel", "extra"}


def _orchestration_row():
    return SimpleNamespace(
        id="opt-1",
        workspace_id="ws-1",
        subagent_id="research",
        status="queued",
        phase="baseline",
        focus="",
        budget_tokens=200_000,
        max_candidates=3,
        judge_model_config_id="model-1",
        created_by=None,
    )


def _patch_pipeline(monkeypatch, *, fail_on_create=False):
    session = AsyncMock()
    monkeypatch.setattr(session_factory, "create_session", lambda: session)

    updates: list[dict] = []

    async def fake_update(_session, _optimization_id, **changes):
        updates.append(changes)
        return _orchestration_row()

    async def fake_create(_session, **kwargs):
        if fail_on_create:
            raise RuntimeError("数据库连接中断")
        return SimpleNamespace(id="exp-baseline"), SimpleNamespace(total_runs=2)

    async def fake_run(_experiment_id, _max_runs, _executor_factory=None):
        return {"status": "succeeded"}

    async def fake_observations(_session, _experiment_id):
        return [TraceObservation("c1", "pass")]

    monkeypatch.setattr(optimization, "update_optimization", fake_update)
    monkeypatch.setattr(optimization, "load_default_cases", lambda _subagent: CASES)
    monkeypatch.setattr(optimization, "observations_from_baseline", fake_observations)
    monkeypatch.setattr(proposer, "load_baseline_spec", lambda _subagent: {"instructions": "基线"})
    monkeypatch.setattr(experiments, "create_experiment", fake_create)
    monkeypatch.setattr(tasks, "_run_experiment", fake_run)
    return updates


@pytest.mark.asyncio
async def test_no_failure_baseline_short_circuits_without_candidate_experiment(monkeypatch, caplog):
    # 生产环境 setup_logging(level="INFO") 会启用 INFO；短路分支的日志也必须能真正写出
    caplog.set_level(logging.INFO, logger="tasks.harness_rsi")
    updates = _patch_pipeline(monkeypatch)
    result = await tasks._run_optimization("opt-1")
    assert result["status"] == "succeeded"
    assert result["recommendation"] == "no_change"
    assert result["eligibleCandidates"] == 0
    assert updates[-1]["phase"] == "completed"
    assert updates[-1]["eligible_candidate_ids"] == []
    # 短路后不应产生候选实验
    assert not any("candidate_experiment_id" in item for item in updates)


@pytest.mark.asyncio
async def test_pipeline_failure_records_reason(monkeypatch):
    updates = _patch_pipeline(monkeypatch, fail_on_create=True)
    result = await tasks._run_optimization("opt-1")
    assert result["status"] == "failed"
    assert "数据库连接中断" in result["error"]
    assert updates[-1]["status"] == "failed"
    assert updates[-1]["error_code"] == "RuntimeError"

def test_rsi_log_calls_match_standard_logging_signature():
    """RSI 链路只允许 %s 位置参数，禁止 structlog 风格的任意关键字参数。"""
    app_root = Path(__file__).resolve().parents[1]  # backend/，rel 已包含 app/ 前缀
    offenders: list[str] = []
    for rel in RSI_SOURCE_FILES:
        source = (app_root / rel).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in _LOG_METHODS:
                continue
            if not isinstance(node.func.value, ast.Name) or node.func.value.id != "logger":
                continue
            for keyword in node.keywords:
                if keyword.arg not in _STANDARD_LOG_KWARGS:
                    offenders.append(f"{rel}:{node.lineno} {node.func.attr}(... {keyword.arg}=...)")
    assert offenders == [], f"结构化日志 kwargs 会在运行时抛 TypeError: {offenders}"
