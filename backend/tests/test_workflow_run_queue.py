"""工作流运行队列（V30-WP-03-1 / 03-4，v3.0）——状态机/租户隔离/幂等/pause-resume 离线验收。

真 PG 并发语义（SKIP LOCKED 竞抢/fencing 单调/租约回收/paused 行锁 CAS/pg_notify
送达）由 evals/upstream_alignment/test_workflow_queue_pg.py 覆盖；本文件聚焦 repo
状态机、生命周期请求与租户隔离逻辑。
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.models.workflow_run_queue import (
    QUEUE_STATUS_COMPLETED,
    QUEUE_STATUS_LEASED,
    QUEUE_STATUS_PAUSED,
    QUEUE_STATUS_QUEUED,
    can_transition,
)
from app.repositories.workflow_run_queue_repository import (
    NOTIFY_CHANNEL,
    QueueStatusError,
    WorkflowRunQueueRepository,
)

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
RESUME_HINT = {
    "runId": "r-1", "nextIndex": 2,
    "steps": [{"nodeId": "start"}, {"nodeId": "a"}], "stepOutputs": {"a": "x"},
}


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
    """按 run_id get/select 路由的假会话（状态机验收）；记录执行过的语句（pg_notify 锚）。"""

    def __init__(self, store: dict):
        self._store = store
        self.added: list = []
        self.flushed = 0
        self.executed: list[tuple[str, dict]] = []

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
        self.executed.append((text, params))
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


def _notifies(session: _FakeSession) -> list[dict]:
    """假会话执行过的 pg_notify 载荷（已解析）。"""
    payloads = []
    for text, params in session.executed:
        if "pg_notify" in text:
            assert params["channel"] == NOTIFY_CHANNEL, "通知必须发到 worker LISTEN 的通道"
            payloads.append(json.loads(params["payload"]))
    return payloads


def _active_leases(store: dict) -> int:
    return sum(
        1
        for key, row in store.items()
        if isinstance(key, tuple) and key[0] == "WorkflowRunQueue" and row.status == QUEUE_STATUS_LEASED
    )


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

    def test_transition_table_covers_pause_and_resume(self):
        """03-4 状态机：queued→paused（请求即暂停）、leased→paused（安全点收口）、
        paused→queued（恢复）；paused 不是终态但只可恢复，不可跳到完成/取消/过期。"""
        assert can_transition("queued", QUEUE_STATUS_PAUSED)
        assert can_transition("leased", QUEUE_STATUS_PAUSED)
        assert can_transition(QUEUE_STATUS_PAUSED, QUEUE_STATUS_QUEUED)
        for illegal in (QUEUE_STATUS_COMPLETED, "cancelled", "expired", QUEUE_STATUS_LEASED, QUEUE_STATUS_PAUSED):
            assert not can_transition(QUEUE_STATUS_PAUSED, illegal), f"paused 不可直接到 {illegal}"
        for terminal in (QUEUE_STATUS_COMPLETED, "cancelled", "expired"):
            assert not can_transition(terminal, QUEUE_STATUS_PAUSED), "终态不可再暂停"

    async def test_full_lifecycle_happy_path(self, repo_env):
        store, _session, repo = repo_env
        await _enqueue(repo)
        claimed = await repo.claim(lease_owner="w-1", now=NOW)
        assert len(claimed) == 1 and claimed[0].status == QUEUE_STATUS_LEASED
        assert claimed[0].fencing_token == 1, "首次认领令牌 1"
        assert claimed[0].attempt == 1

        done = await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=1)
        assert done.status == QUEUE_STATUS_COMPLETED

    async def test_pause_releases_lease_and_resume_requeues(self, repo_env):
        """AC3：安全点暂停 → 租约释放（活动租约 0）、基准随行；恢复 → 回 queued、
        attempt+1、可被重新认领且 fencing 单调递增。"""
        store, _session, repo = repo_env
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        assert _active_leases(store) == 1

        paused = await repo.pause(
            "r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=1, resume_hint=RESUME_HINT
        )
        assert paused.status == QUEUE_STATUS_PAUSED
        assert paused.lease_owner is None and paused.lease_expires_at is None
        assert _active_leases(store) == 0, "暂停后队列活动租约数为 0"
        assert paused.payload["resume"]["nextIndex"] == 2, "续跑基准随队列行保存"
        assert paused.payload["resume"]["stepOutputs"] == {"a": "x"}

        resumed = await repo.resume("r-1", workspace_id="ws-1")
        assert resumed.status == QUEUE_STATUS_QUEUED
        assert resumed.attempt == 2, "恢复 = 重新入队，attempt+1"
        assert resumed.pause_requested is False
        assert resumed.payload["resume"]["nextIndex"] == 2, "基准保留供 worker 续跑"

        reclaimed = await repo.claim(lease_owner="w-2", now=NOW)
        assert len(reclaimed) == 1 and reclaimed[0].fencing_token == 2, "恢复后可被任一 worker 认领，令牌单调"

    async def test_resume_clears_stale_wake_at(self, repo_env):
        """恢复即立即可认领：清掉暂停前遗留的 wake_at（不改 wake_at 语义）。"""
        store, _session, repo = repo_env
        row = await _enqueue(repo, run_id="r-wake")
        row.status = QUEUE_STATUS_PAUSED
        row.pause_requested = True
        row.wake_at = NOW + timedelta(hours=1)

        resumed = await repo.resume("r-wake", workspace_id="ws-1")
        assert resumed.wake_at is None
        assert len(await repo.claim(lease_owner="w-1", now=NOW)) == 1

    async def test_resume_only_allowed_from_paused(self, repo_env):
        """仅 paused 可恢复：queued/leased 行调用被拒且原样不动。"""
        store, _session, repo = repo_env
        await _enqueue(repo)
        with pytest.raises(QueueStatusError, match="仅 paused"):
            await repo.resume("r-1", workspace_id="ws-1")
        row = store["by_run"]["r-1"]
        assert row.status == QUEUE_STATUS_QUEUED and row.attempt == 0

        await repo.claim(lease_owner="w-1", now=NOW)
        with pytest.raises(QueueStatusError, match="仅 paused"):
            await repo.resume("r-1", workspace_id="ws-1")
        assert row.status == QUEUE_STATUS_LEASED and row.lease_owner == "w-1", "leased 行不得被恢复覆盖成 queued"

    async def test_pause_only_allowed_on_leased(self, repo_env):
        """安全点暂停只对 leased 行成立（worker 持租约收口）。"""
        store, _session, repo = repo_env
        await _enqueue(repo)
        with pytest.raises(QueueStatusError, match="仅 leased"):
            await repo.pause(
                "r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=0, resume_hint=RESUME_HINT
            )
        assert store["by_run"]["r-1"].status == QUEUE_STATUS_QUEUED
        assert "resume" not in store["by_run"]["r-1"].payload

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


class TestLifecycleRequests:
    """取消/暂停请求落库（03-4）：queued 行请求时即生效，leased 行置标志待 worker 消费。"""

    async def test_request_pause_queued_row_goes_straight_to_paused(self, repo_env):
        store, _session, repo = repo_env
        await _enqueue(repo)
        row = await repo.request_pause("r-1", workspace_id="ws-1")
        assert row.status == QUEUE_STATUS_PAUSED, "未认领的 run：请求即暂停，无 worker 消费"
        assert row.pause_requested is True
        assert await repo.claim(lease_owner="w-1", now=NOW) == [], "paused 行不参与认领"

    async def test_request_pause_leased_row_only_sets_flag(self, repo_env):
        store, _session, repo = repo_env
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        row = await repo.request_pause("r-1", workspace_id="ws-1")
        assert row.status == QUEUE_STATUS_LEASED and row.pause_requested is True
        assert row.lease_owner == "w-1", "执行中的 run 不被请求方改状态——由 worker 安全点收口"

    async def test_request_pause_leaves_terminal_rows_untouched(self, repo_env):
        store, _session, repo = repo_env
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=1)
        row = await repo.request_pause("r-1", workspace_id="ws-1")
        assert row.status == QUEUE_STATUS_COMPLETED and row.pause_requested is False

    async def test_request_cancel_leaves_paused_row_untouched(self, repo_env):
        """状态机无 paused→cancelled：暂停态取消须先恢复。"""
        store, _session, repo = repo_env
        row = await _enqueue(repo)
        row.status = QUEUE_STATUS_PAUSED
        row.pause_requested = True
        cancelled = await repo.request_cancel("r-1", workspace_id="ws-1")
        assert cancelled.status == QUEUE_STATUS_PAUSED and cancelled.cancel_requested is False

    @pytest.mark.parametrize("action", ["cancel", "pause"])
    async def test_lifecycle_requests_emit_pg_notify_in_transaction(self, repo_env, action):
        """pg_notify 随写路径在同一事务内发出（commit 后送达由真 PG 门禁证明）。"""
        store, session, repo = repo_env
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        before = len(_notifies(session))
        await getattr(repo, f"request_{action}")("r-1", workspace_id="ws-1")
        notices = _notifies(session)[before:]
        assert [notice["event"] for notice in notices] == [action]
        assert notices[0]["runId"] == "r-1" and notices[0]["workspaceId"] == "ws-1"
        assert notices[0]["status"] == QUEUE_STATUS_LEASED

    async def test_enqueue_and_resume_emit_pg_notify(self, repo_env):
        store, session, repo = repo_env
        await _enqueue(repo)
        assert [notice["event"] for notice in _notifies(session)] == ["enqueue"], "入队即通知（唤醒空闲 worker）"

        await _enqueue(repo)  # 重复入队幂等返回既有行
        assert len(_notifies(session)) == 1, "幂等入队不重复通知"

        await repo.claim(lease_owner="w-1", now=NOW)
        await repo.pause("r-1", workspace_id="ws-1", lease_owner="w-1", fencing_token=1, resume_hint=RESUME_HINT)
        assert len(_notifies(session)) == 1, "worker 安全点收口不发通知（paused 行无需认领）"

        await repo.resume("r-1", workspace_id="ws-1")
        notices = _notifies(session)
        assert [notice["event"] for notice in notices] == ["enqueue", "resume"], "恢复回 queued 即通知"
        assert notices[-1]["status"] == QUEUE_STATUS_QUEUED and notices[-1]["attempt"] == 2


class TestFencingRejection:
    """03-4 AC4：令牌被抢占后的旧 worker 提交被拒（fencing 校验），拒绝事件入日志。"""

    @pytest.fixture()
    async def preempted(self, repo_env):
        """w-1 认领（令牌 1）后租约丢失，w-2 重新认领（令牌 2）。"""
        store, session, repo = repo_env
        await _enqueue(repo)
        await repo.claim(lease_owner="w-1", now=NOW)
        await repo.requeue_on_lease_expiry("r-1", workspace_id="ws-1", reason="lease expired")
        await repo.claim(lease_owner="w-2", now=NOW)
        return store, session, repo

    @pytest.mark.parametrize(
        ("method", "call_kwargs"),
        [
            ("complete", {"lease_owner": "w-1"}),
            ("cancel", {"lease_owner": "w-1"}),
            ("mark_expired", {"reason": "stale"}),
            ("pause", {"lease_owner": "w-1", "resume_hint": RESUME_HINT}),
        ],
    )
    async def test_stale_worker_submit_rejected_and_logged(self, preempted, caplog, method, call_kwargs):
        store, _session, repo = preempted
        row = store["by_run"]["r-1"]
        assert row.fencing_token == 2 and row.lease_owner == "w-2"

        with caplog.at_level(logging.WARNING, logger="repo.workflow_run_queue"):
            with pytest.raises(QueueStatusError, match="fencing"):
                await getattr(repo, method)("r-1", workspace_id="ws-1", fencing_token=1, **call_kwargs)

        rejections = [rec for rec in caplog.records if "Fencing rejected" in rec.getMessage()]
        assert len(rejections) == 1, "拒绝事件可按 run_id 检索"
        message = rejections[0].getMessage()
        assert "run=r-1" in message and "held_token=1" in message and "current_token=2" in message
        # 新 worker 的行原样不动：既未被提交终态，也没被写入续跑基准
        assert row.status == QUEUE_STATUS_LEASED and row.lease_owner == "w-2"
        assert row.fencing_token == 2 and "resume" not in row.payload

    async def test_current_token_still_accepted(self, preempted):
        """令牌持有者（w-2，令牌 2）照常提交——fencing 只拒旧 worker。"""
        store, _session, repo = preempted
        done = await repo.complete("r-1", workspace_id="ws-1", lease_owner="w-2", fencing_token=2)
        assert done.status == QUEUE_STATUS_COMPLETED


class TestTenantIsolation:
    async def test_cross_workspace_access_is_404_equivalent(self, repo_env):
        store, _session, repo = repo_env
        """AC4：租户 B 不能读取/取消/完成租户 A 的队列记录（暂停/恢复同口径）。"""
        await _enqueue(repo, run_id="r-1", workspace_id="ws-A")
        await repo.claim(lease_owner="w-1", now=NOW)
        assert await repo.get("r-1", workspace_id="ws-B") is None
        assert await repo.request_cancel("r-1", workspace_id="ws-B") is None
        assert await repo.complete("r-1", workspace_id="ws-B", lease_owner="w-B", fencing_token=1) is None
        assert await repo.renew_lease("r-1", workspace_id="ws-B", lease_owner="w-B") is None
        assert await repo.request_pause("r-1", workspace_id="ws-B") is None
        assert (
            await repo.pause(
                "r-1", workspace_id="ws-B", lease_owner="w-B", fencing_token=1, resume_hint=RESUME_HINT
            )
            is None
        )
        assert await repo.resume("r-1", workspace_id="ws-B") is None
        row = store["by_run"]["r-1"]
        assert row.status == QUEUE_STATUS_LEASED and row.pause_requested is False, "租户 A 的行未被触碰"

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
