"""工作流运行队列（V30-WP-03-1，v3.0）——状态机/租户隔离/幂等离线验收。

真 PG 并发语义（SKIP LOCKED 竞抢/fencing 单调/租约回收）由
evals/upstream_alignment/test_workflow_queue_pg.py 覆盖；本文件聚焦 repo
状态机与租户隔离逻辑。
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.models.workflow_run_queue import (
    QUEUE_STATUS_COMPLETED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_QUEUED,
    can_transition,
)
from app.repositories.workflow_run_queue_repository import (
    QueueStatusError,
    WorkflowRunQueueRepository,
)

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


class _FakeResult:
    def __init__(self, rows=None, scalar=None, count=None):
        self._rows = rows or []
        self._scalar = scalar
        self._count = count

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one(self):
        if self._count is not None:
            return self._count
        if self._scalar is not None:
            return self._scalar
        return self._rows[0] if self._rows else None

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _FakeSession:
    """按 run_id get/select 路由的假会话（状态机验收）。"""

    def __init__(self, store: dict):
        self._store = store
        self.added: list = []
        self.flushed = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        for obj in self.added:
            self._store[(type(obj).__name__, obj.id)] = obj
            if type(obj).__name__ == "WorkflowRunQueue":
                self._store.setdefault("by_run", {})[obj.run_id] = obj
        self.added.clear()
        self.flushed += 1

    async def execute(self, stmt):
        text = str(stmt).lower()
        try:
            params = stmt.compile().params or {}
        except Exception:
            params = {}
        rows = [v for k, v in self._store.items() if k[0] == "WorkflowRunQueue"]
        # max(fencing) 查询：按 run_id 参数取当前令牌
        run_id_param = next((v for k, v in params.items() if "run_id" in str(k)), None)
        if "max(" in text and run_id_param:
            row = self._store.get("by_run", {}).get(run_id_param)
            return _FakeResult(scalar=row.fencing_token if row else 0)
        if "count(" in text:
            ws = next((v for k, v in params.items() if "workspace" in str(k)), None)
            if ws:
                rows = [r for r in rows if r.workspace_id == ws]
            return _FakeResult(count=len(rows))
        # status 参数感知（claim 候选/refreshed 查询）：按 status 过滤
        status_param = next((v for k, v in params.items() if "status" in str(k)), None)
        if status_param == "queued":
            rows = [r for r in rows if r.status == "queued"]
            # workspace 条件（若有）
            ws = next((v for k, v in params.items() if "workspace" in str(k)), None)
            if ws:
                rows = [r for r in rows if r.workspace_id == ws]
            return _FakeResult(rows)
        # 租户条件过滤（get/cancel/complete 等 where workspace_id=? AND run_id=?）
        ws = next((v for k, v in params.items() if "workspace" in str(k)), None)
        rid = next((v for k, v in params.items() if "run_id" in str(k)), None)
        if ws:
            rows = [r for r in rows if r.workspace_id == ws]
        if rid:
            rows = [r for r in rows if r.run_id == rid]
        return _FakeResult(rows)


@pytest.fixture()
def repo_env():
    store: dict = {}
    session = _FakeSession(store)
    repo = WorkflowRunQueueRepository(session)
    return store, session, repo


async def _enqueue(repo, run_id="r-1", workspace_id="ws-1", **kw):
    row = await repo.enqueue(
        run_id=run_id, workspace_id=workspace_id, workflow_id="wf-1", **kw
    )
    # 假会话 flush 不触发 ORM 列 default——显式补齐数值/布尔默认
    if row.fencing_token is None:
        row.fencing_token = 0
    if row.attempt is None:
        row.attempt = 0
    if row.cancel_requested is None:
        row.cancel_requested = False
    if row.pause_requested is None:
        row.pause_requested = False
    if row.last_error is None:
        row.last_error = ""
    return row


class TestStateMachine:
    def test_transition_table_covers_lifecycle(self):
        """状态机表即规范：合法迁移齐全、终态无出边。"""
        assert can_transition("queued", "leased")
        assert can_transition("leased", "completed")
        assert can_transition("leased", "queued"), "租约过期回收/暂停重入"
        assert can_transition("leased", "expired")
        assert not can_transition("completed", "leased"), "终态无出边"
        assert not can_transition("cancelled", "queued")
        assert not can_transition("queued", "completed"), "未认领不得直接完成"

    async def test_full_lifecycle_happy_path(self, repo_env):
        store, _session, repo = repo_env
        await _enqueue(repo)
        claimed = await repo.claim(lease_owner="w-1", now=NOW)
        assert len(claimed) == 1 and claimed[0].status == QUEUE_STATUS_LEASED
        assert claimed[0].fencing_token == 1, "首次认领令牌 1"
        assert claimed[0].attempt == 1

        done = await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=1)
        assert done.status == QUEUE_STATUS_COMPLETED

    async def test_wrong_fencing_rejected(self, repo_env):
        store, _session, repo = repo_env
        """fencing 校验：令牌不匹配的旧 worker 提交被拒（03-4 AC4 依据）。"""
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        with pytest.raises(QueueStatusError, match="fencing"):
            await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=99)
        # 正确令牌放行
        done = await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=1)
        assert done.status == QUEUE_STATUS_COMPLETED

    async def test_lease_expiry_requeue_increments_attempt(self, repo_env):
        store, _session, repo = repo_env
        """租约过期回收：leased → queued 且 attempt+1（03-3 续跑依据）。"""
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        row = await repo.requeue_on_lease_expiry("r-1", workspace_id="ws-1", reason="worker lost")
        assert row.status == QUEUE_STATUS_QUEUED
        assert row.attempt == 2
        assert "worker lost" in row.last_error
        # 重新认领令牌单调：2
        claimed = await repo.claim(lease_owner="w-2", now=NOW)
        assert claimed[0].fencing_token == 2

    async def test_wake_at_gates_claim_and_cancel_flag(self, repo_env):
        """durable wait/取消标志在 claim 候选条件中（03-5/03-4 语义锚）。"""
        import inspect

        from app.repositories import workflow_run_queue_repository as repo_mod

        claim_src = inspect.getsource(repo_mod.WorkflowRunQueueRepository.claim)
        assert "wake_at <= now" in claim_src, "claim 候选条件必须含 wake_at 到期过滤"
        assert "cancel_requested.is_(False)" in claim_src, "取消标志不得被认领"

    async def test_illegal_transition_rejected(self, repo_env):
        store, _session, repo = repo_env
        await _enqueue(repo)
        with pytest.raises(QueueStatusError, match="迁移非法"):
            await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=0)


class TestTenantIsolation:
    async def test_cross_workspace_access_is_404_equivalent(self, repo_env):
        store, _session, repo = repo_env
        """AC4：租户 B 不能读取/取消/完成租户 A 的队列记录。"""
        await _enqueue(repo, run_id="r-1", workspace_id="ws-A")
        assert await repo.get("r-1", workspace_id="ws-B") is None
        assert await repo.request_cancel("r-1", workspace_id="ws-B") is None
        assert await repo.complete("r-1", workspace_id="ws-B", lease_owner="w-B", fencing_token=1) is None
        assert await repo.renew_lease("r-1", workspace_id="ws-B", lease_owner="w-B") is None

    async def test_renew_requires_lease_owner(self, repo_env):
        store, _session, repo = repo_env
        """心跳续租仅 lease 持有者可续。"""
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        assert await repo.renew_lease("r-1", workspace_id="ws-1", lease_owner="w-other") is None
        renewed = await repo.renew_lease("r-1", workspace_id="ws-1", lease_owner="w-1")
        assert renewed is not None
        assert renewed.lease_expires_at > datetime.now(UTC), "续租后租约到期点在当前时间之后"


class TestEnqueueIdempotency:
    async def test_duplicate_enqueue_returns_existing_row(self, repo_env):
        store, _session, repo = repo_env
        """幂等入队：同 run 重复入队返回既有行（不建第二条）。"""
        first = await _enqueue(repo, run_id="r-9")
        again = await _enqueue(repo, run_id="r-9")
        assert again.id == first.id
        rows = [v for k, v in repo._session._store.items() if k[0] == "WorkflowRunQueue"]
        assert len(rows) == 1
