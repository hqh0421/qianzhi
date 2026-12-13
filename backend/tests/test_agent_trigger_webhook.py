"""模块 17 FR-2b/FR-5：入站 Webhook 签名防重放 + 幂等去重——离线测试。

验收场景 2：同一 Webhook 事件重复投递 3 次，只产生 1 次执行，其余返回既有结果。
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac as hmac_mod
import time
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import agent_trigger as trigger_api
from app.models.agent_trigger import AgentTrigger, AgentTriggerRun
from app.services import agent_trigger_execution_service as trigger_exec
from app.services.agent_trigger_service import verify_webhook_signature


def asyncio_run(coro):
    return asyncio.run(coro)

SECRET = "whsec-test-123"
NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def _sign(secret: str, body: bytes, ts: int) -> str:
    return hmac_mod.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


def make_webhook_trigger(**over) -> AgentTrigger:
    return AgentTrigger(
        id=over.get("id", "wh-1"),
        workspace_id="ws-1",
        name="工单触发",
        trigger_type="webhook",
        enabled=over.get("enabled", True),
        status=over.get("status", "active"),
        paused_reason="",
        schedule_type=None,
        interval_minutes=None,
        time_of_day=None,
        weekdays=[],
        timezone="Asia/Shanghai",
        last_error="",
        circuit_last_error="",
        recent_runs=[],
        webhook_secret=over.get("webhook_secret", SECRET),
        event_filter={},
        input_mapping={"prompt": "分诊新工单"},
        target_type="workflow",
        target_id="wf-1",
        budget={"max_steps": 5, "max_tokens": 1000, "max_duration_seconds": 60, "max_tool_calls": 5},
        min_interval_seconds=0,
        max_concurrency=1,
        idempotency_window_seconds=over.get("idempotency_window_seconds", 3600),
        consecutive_failures=0,
        created_by="user-a",
    )


class _FakeStore(dict):
    pass


class _FakeResult:
    def __init__(self, rows, count=None):
        self._rows = rows
        self._count = count

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one(self):
        if self._count is not None:
            return self._count
        return self._rows[0] if self._rows else None


class _FakeSession:
    def __init__(self, store: _FakeStore):
        self._store = store
        self.added: list = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        for obj in self.added:
            self._store[(type(obj).__name__, getattr(obj, "id", "?"))] = obj
        self.added.clear()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk, **kwargs):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        # FR-5 去重查询：按语句中的 dedup_key 字面值过滤已落库运行；
        # FR-6 count 查询：按 count_seq 依序出队
        from sqlalchemy.dialects import postgresql

        if "count(" in str(stmt).lower():
            seq = self._store.get("count_seq", [0])
            value = seq.pop(0) if seq else 0
            return _FakeResult([], count=value)
        rows = [v for k, v in self._store.items() if k[0] == AgentTriggerRun.__name__]
        try:
            sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
        except Exception:
            sql = str(stmt)
        if "execution_lease_expires_at <" in sql:
            # 失联收割查询（WHERE 租约列过期比较）：本测试无失联运行，返回空。
            # 注意不可用「列名出现」判定——认领查询的全列 SELECT 也含该列名。
            return _FakeResult([])
        # status 参数感知路由（03 认领的 refreshed 查询：WHERE id=? AND status='queued'——
        # 须按条件过滤，否则已终态行会被误认为可认领）
        try:
            params = stmt.compile(dialect=postgresql.dialect()).params or {}
        except Exception:
            params = {}
        status_param = next((v for k, v in params.items() if "status" in str(k)), None)
        if status_param == "queued":
            rows = [r for r in rows if r.status == "queued"]
        if "dedup_key = " in sql:
            # 值匹配路由（WHERE dedup_key = '...'）；全列 SELECT 的列名含 "dedup_key,"
            # 但无等号——不会误触发（03 认领查询走全列 select）
            rows = [r for r in rows if getattr(r, "dedup_key", None) and r.dedup_key in sql]
        return _FakeResult(rows)


class _FakeFactory:
    def __init__(self, store: _FakeStore):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


def _client_with(store: _FakeStore, monkeypatch) -> TestClient:
    monkeypatch.setattr(trigger_api, "session_factory", _FakeFactory(store))
    monkeypatch.setattr(trigger_exec, "session_factory", _FakeFactory(store))

    async def fake_execute(trigger, event_payload):
        return {"status": "succeeded", "ref_type": "workflow_run", "ref_id": "wr-1", "error": ""}

    monkeypatch.setattr(trigger_exec, "_execute_target", fake_execute)
    app = FastAPI()
    app.include_router(trigger_api.webhook_router)
    return TestClient(app)


def test_verify_webhook_signature_matrix():
    body = '{"title": "新工单"}'.encode("utf-8")
    ts = str(int(time.time()))
    good = _sign(SECRET, body, int(ts))
    assert verify_webhook_signature(secret=SECRET, body=body, timestamp=ts, signature=good) is True
    # 篡改 body
    assert verify_webhook_signature(
        secret=SECRET, body='{"title": "改"}'.encode("utf-8"), timestamp=ts, signature=good
    ) is False
    # 错误密钥
    assert verify_webhook_signature(secret="other", body=body, timestamp=ts, signature=good) is False
    # 非法时间戳 / 空签名
    assert verify_webhook_signature(secret=SECRET, body=body, timestamp="abc", signature=good) is False
    assert verify_webhook_signature(secret=SECRET, body=body, timestamp=ts, signature="") is False
    # 重放：时间戳偏离超 300 秒
    old_ts = int(time.time()) - 400
    old_sig = _sign(SECRET, body, old_ts)
    assert verify_webhook_signature(secret=SECRET, body=body, timestamp=str(old_ts), signature=old_sig) is False


def test_webhook_accept_dedup_replay_and_reject(monkeypatch):
    store = _FakeStore()
    store[(AgentTrigger.__name__, "wh-1")] = make_webhook_trigger()
    client = _client_with(store, monkeypatch)

    body = '{"title": "新工单", "event": "ticket.created"}'.encode("utf-8")
    ts = str(int(datetime.now(UTC).timestamp()))
    headers = {"X-Qianzhi-Timestamp": ts, "X-Qianzhi-Signature": _sign(SECRET, body, int(ts))}

    # 第一次：投递（03 持久队列）+ 执行器 tick 闭环（认领+执行）
    first = client.post("/webhook/wh-1", content=body, headers=headers)
    assert first.status_code == 200
    assert first.json()["status"] == "queued"
    asyncio_run(trigger_exec.run_executor_tick())
    runs = [v for k, v in store.items() if k[0] == AgentTriggerRun.__name__]
    assert len(runs) == 1
    assert runs[0].status == "succeeded"
    dedup = runs[0].dedup_key
    assert dedup == hashlib.sha256(f"wh-1:{body}".encode()).hexdigest()[:64]

    # 第二、三次：同一事件重复投递 → duplicate，返回既有结果，不新增运行
    for _ in range(2):
        replay = client.post("/webhook/wh-1", content=body, headers=headers)
        assert replay.status_code == 200
        assert replay.json()["status"] == "duplicate"
        assert replay.json()["result"] == "succeeded"
    runs_after = [v for k, v in store.items() if k[0] == AgentTriggerRun.__name__]
    assert len(runs_after) == 1

    # 不同事件体 → 新去重键 → 新执行
    body2 = '{"title": "另一单"}'.encode("utf-8")
    headers2 = {"X-Qianzhi-Timestamp": ts, "X-Qianzhi-Signature": _sign(SECRET, body2, int(ts))}
    second = client.post("/webhook/wh-1", content=body2, headers=headers2)
    assert second.json()["status"] == "queued"
    asyncio_run(trigger_exec.run_executor_tick())
    statuses = sorted(v.status for k, v in store.items() if k[0] == AgentTriggerRun.__name__)
    assert statuses == ["succeeded", "succeeded"]


def test_webhook_rejects_bad_signature_without_persisting(monkeypatch):
    store = _FakeStore()
    store[(AgentTrigger.__name__, "wh-1")] = make_webhook_trigger()
    client = _client_with(store, monkeypatch)

    body = b'{"title": "x"}'
    ts = str(int(time.time()))
    headers = {"X-Qianzhi-Timestamp": ts, "X-Qianzhi-Signature": "deadbeef"}
    resp = client.post("/webhook/wh-1", content=body, headers=headers)
    assert resp.status_code == 401
    assert not [k for k in store if k[0] == AgentTriggerRun.__name__]  # 不落业务数据


def test_webhook_rejects_replayed_old_timestamp(monkeypatch):
    store = _FakeStore()
    store[(AgentTrigger.__name__, "wh-1")] = make_webhook_trigger()
    client = _client_with(store, monkeypatch)

    body = b'{"title": "x"}'
    old_ts = int(time.time()) - 400
    headers = {"X-Qianzhi-Timestamp": str(old_ts), "X-Qianzhi-Signature": _sign(SECRET, body, old_ts)}
    resp = client.post("/webhook/wh-1", content=body, headers=headers)
    assert resp.status_code == 401


def test_webhook_unknown_trigger_is_uniform_404(monkeypatch):
    store = _FakeStore()
    client = _client_with(store, monkeypatch)
    body = b"{}"
    ts = str(int(time.time()))
    headers = {"X-Qianzhi-Timestamp": ts, "X-Qianzhi-Signature": _sign(SECRET, body, int(ts))}
    resp = client.post(f"/webhook/{uuid.uuid4()}", content=body, headers=headers)
    assert resp.status_code == 404


def test_webhook_disabled_trigger_returns_skipped(monkeypatch):
    store = _FakeStore()
    store[(AgentTrigger.__name__, "wh-1")] = make_webhook_trigger(enabled=False)
    client = _client_with(store, monkeypatch)
    body = b'{"title": "x"}'
    ts = str(int(time.time()))
    headers = {"X-Qianzhi-Timestamp": ts, "X-Qianzhi-Signature": _sign(SECRET, body, int(ts))}
    resp = client.post("/webhook/wh-1", content=body, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "skipped"
