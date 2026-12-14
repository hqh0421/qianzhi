"""03 持久队列/跨实例 lifecycle/durable approval（v3.0）——离线状态机验收。

run 表即持久队列：投递 queued（重启不丢）、CAS 认领互斥、执行租约（TTL+心跳）、
孤儿收割（interrupted 如实标注可接管）、取消经 DB 标记（queued 直接终态 /
running 由 watcher 协作中止）、审批等待不占进程（waiting_approval 终态+
conversationId 接管）。真 PG 的 SKIP LOCKED/JSONB 语义由 PG 门禁覆盖
（evals/upstream_alignment），本文件聚焦服务状态机与编排逻辑。
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.models.agent_trigger import AgentTrigger, AgentTriggerRun
from app.services import agent_trigger_execution_service as trigger_exec

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


def make_trigger(**over) -> AgentTrigger:
    return AgentTrigger(
        id=over.get("id", "t-1"),
        workspace_id=over.get("workspace_id", "ws-1"),
        name="常驻任务",
        trigger_type=over.get("trigger_type", "cron"),
        enabled=over.get("enabled", True),
        status=over.get("status", "active"),
        paused_reason="",
        schedule_type="daily",
        time_of_day="09:00",
        weekdays=[],
        timezone="Asia/Shanghai",
        last_error="",
        circuit_last_error="",
        event_filter=over.get("event_filter", {}),
        input_mapping=over.get("input_mapping", {"prompt": "出日报"}),
        target_type=over.get("target_type", "workflow"),
        target_id=over.get("target_id", "wf-1"),
        budget=over.get("budget", {"max_steps": 3, "max_duration_seconds": 60}),
        min_interval_seconds=over.get("min_interval_seconds", 0),
        max_concurrency=over.get("max_concurrency", 1),
        idempotency_window_seconds=over.get("idempotency_window_seconds", 3600),
        consecutive_failures=over.get("consecutive_failures", 0),
        next_run_at=over.get("next_run_at"),
        filtered_count=over.get("filtered_count", 0),
        created_by="user-a",
    )


class _FakeResult:
    def __init__(self, rows, count=None, rowcount=0):
        self._rows = rows
        self._count = count
        self.rowcount = rowcount

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one(self):
        if self._count is not None:
            return self._count
        return self._rows[0] if self._rows else None

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def scalar(self):
        return self._rows[0] if self._rows else None


class _FakeSession:
    """按语句特征路由的假会话：支持 get/add/commit + execute 白名单查询。"""

    def __init__(self, store: dict):
        self._store = store
        self.added: list = []
        self.routes: list[tuple[str, object]] = store.setdefault("routes", [])
        self.committed = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        import uuid as _uuid

        for obj in self.added:
            key_id = getattr(obj, "id", None)
            if key_id is None:
                key_id = str(_uuid.uuid4())
                try:
                    obj.id = key_id
                except Exception:
                    pass
            self._store[(type(obj).__name__, key_id)] = obj
        self.added.clear()
        self.committed += 1

    async def refresh(self, obj):
        return None

    async def get(self, model, pk, **kwargs):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        text = str(stmt).lower()
        for marker, handler in self.routes:
            if marker in text:
                return handler(stmt)
        if "count(" in text:
            seq = self._store.get("count_seq", [0, 0])
            value = seq.pop(0) if seq else 0
            return _FakeResult([], count=value)
        # 绑定参数感知路由（str(stmt) 参数化，值不在文本里）
        try:
            params = stmt.compile().params or {}
        except Exception:
            params = {}
        status_param = next((v for k, v in params.items() if "status" in str(k)), None)
        if status_param == "queued":
            rows = [
                v for k, v in self._store.items()
                if k[0] == "AgentTriggerRun" and v.status == "queued"
            ]
            return _FakeResult(rows)
        return _FakeResult(self._store.get("due_rows", []))


class _FakeFactory:
    def __init__(self, store: dict):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


def _put(store: dict, *objs):
    for obj in objs:
        store[(type(obj).__name__, obj.id)] = obj


@pytest.fixture()
def env(monkeypatch):
    store: dict = {}
    monkeypatch.setattr(trigger_exec, "session_factory", _FakeFactory(store))
    monkeypatch.setattr(trigger_exec, "_INSTANCE_ID", "inst-A")
    return store


async def _no_sleep(_seconds):
    return None


class TestEnqueue:
    async def test_fire_delivers_queued_run_without_executing(self, env, monkeypatch):
        """① 持久队列：fire 投递 queued——执行不在投递路径同步发生。"""
        trigger = make_trigger(target_type="agent")
        _put(env, trigger)
        executed = []

        async def _fail_execute(_trigger, _payload):
            executed.append("ran")
            return {"status": "succeeded", "ref_type": "agent_session", "ref_id": "c1", "error": ""}

        monkeypatch.setattr(trigger_exec, "_execute_target", _fail_execute)
        result = await trigger_exec.fire_trigger(
            "t-1", source="manual", event_type="manual", event_summary="手动"
        )
        assert result["status"] == "queued"
        assert result["reason"] == "queued_for_execution"
        run = env[("AgentTriggerRun", result["runId"])]
        assert run.status == "queued", "投递即持久化，执行交给执行器认领"
        assert executed == [], "投递路径不得同步执行（重启不丢在途任务的前提）"

    async def test_cron_claim_and_enqueue_same_transaction(self, env, monkeypatch):
        """① cron claim（推进 next_run_at）与投递 queued 同事务——无丢失窗口。"""
        trigger = make_trigger(next_run_at=NOW - timedelta(minutes=1))
        _put(env, trigger)
        env["due_rows"] = [trigger]
        from app.services.workflow_schedule_service import calculate_next_run

        monkeypatch.setattr(trigger_exec, "calculate_next_run", calculate_next_run)
        enqueued = await trigger_exec.run_due_agent_triggers_once(now=NOW)
        assert enqueued == 1
        runs = [v for k, v in env.items() if k[0] == "AgentTriggerRun"]
        assert len(runs) == 1 and runs[0].status == "queued"
        assert trigger.next_run_at and trigger.next_run_at > NOW, "claim 已推进（同事务防双发）"


class TestClaim:
    async def test_claim_flips_queued_to_running_with_lease(self, env):
        """① CAS 认领：queued→running + 租约（owner+TTL）。"""
        run = AgentTriggerRun(
            id="r-1", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="queued", created_by="user-a",
        )
        _put(env, run)
        claimed = await trigger_exec.claim_queued_runs_once()
        assert [r.id for r in claimed] == ["r-1"]
        assert run.status == "running"
        assert run.execution_lease_owner == "inst-A"
        assert run.execution_lease_expires_at > NOW

    async def test_claim_skips_non_queued_rows(self, env):
        """① 认领互斥：已终态/已 running 的行不可再认领（CAS 只认 queued）。"""
        run = AgentTriggerRun(
            id="r-2", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="cancelled", created_by="user-a",
        )
        _put(env, run)
        claimed = await trigger_exec.claim_queued_runs_once()
        assert claimed == []
        assert run.status == "cancelled"

    async def test_execute_claimed_run_finalizes(self, env, monkeypatch):
        """① 认领后执行收口：目标执行结果经 finalize 落终态（重启用同一入口）。"""
        trigger = make_trigger(target_type="agent")
        run = AgentTriggerRun(
            id="r-3", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="running",
            execution_lease_owner="inst-A",
            execution_lease_expires_at=NOW + timedelta(seconds=90),
            started_at=NOW, created_by="user-a",
        )
        _put(env, trigger, run)

        async def _ok(_trigger, _payload):
            return {"status": "succeeded", "ref_type": "agent_session", "ref_id": "conv-1", "error": ""}

        monkeypatch.setattr(trigger_exec, "_execute_target", _ok)
        await trigger_exec.execute_claimed_run(run)
        assert run.status == "succeeded"
        assert run.run_ref_id == "conv-1"


class TestReap:
    async def test_expired_lease_runs_are_interrupted(self, env):
        """① 失联收割：running+租约过期 → interrupted（如实标注 owner 与接管通道）。"""
        dead = AgentTriggerRun(
            id="r-4", trigger_id="t-1", workspace_id="ws-1", trigger_type="agent",
            event_summary="", input_snapshot={}, status="running",
            execution_lease_owner="inst-dead",
            execution_lease_expires_at=NOW - timedelta(seconds=10),
            run_ref_type="agent_session", run_ref_id="conv-9", started_at=NOW, created_by="user-a",
        )
        alive = AgentTriggerRun(
            id="r-5", trigger_id="t-1", workspace_id="ws-1", trigger_type="agent",
            event_summary="", input_snapshot={}, status="running",
            execution_lease_owner="inst-A",
            execution_lease_expires_at=NOW + timedelta(seconds=60),
            started_at=NOW, created_by="user-a",
        )
        _put(env, dead, alive)
        # 路由模拟 DB 过滤（WHERE expires < now）：只返回已过期的 dead 行
        env["routes"] = [(
            "execution_lease_expires_at",
            lambda stmt: _FakeResult([dead]),
        )]
        reaped = await trigger_exec.reap_lost_runs_once()
        assert reaped == 1
        assert dead.status == "interrupted"
        assert "inst-dead" in dead.terminal_reason and "接管" in dead.terminal_reason
        assert alive.status == "running", "租约未过期的运行不受收割影响"


class TestCancel:
    async def test_cancel_queued_run_is_direct_terminal(self, env):
        """② 跨实例取消：queued 直接终态——执行器认领时自然跳过。"""
        run = AgentTriggerRun(
            id="r-6", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="queued", created_by="user-a",
        )
        _put(env, run)
        result = await trigger_exec.cancel_run("ws-1", "r-6")
        assert result.status == "cancelled" and result.terminal_reason == "user_cancelled"
        claimed = await trigger_exec.claim_queued_runs_once()
        assert claimed == [], "已取消的 queued 不可被认领"

    async def test_running_cancel_marker_stops_execution_via_watch(self, env, monkeypatch):
        """② running 取消：DB 标记 → watcher 协作中止 → cancelled 终态不被 finalize 覆盖。"""
        trigger = make_trigger(target_type="agent")
        run = AgentTriggerRun(
            id="r-7", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="running",
            execution_lease_owner="inst-A",
            execution_lease_expires_at=NOW + timedelta(seconds=90),
            started_at=NOW, created_by="user-a",
        )
        _put(env, trigger, run)

        release = asyncio.Event()

        async def _slow_target(_trigger, _payload):
            await release.wait()
            return {"status": "succeeded", "ref_type": None, "ref_id": None, "error": ""}

        async def _fast_watch(run_id, task, stop):
            await asyncio.sleep(0.01)
            await trigger_exec.cancel_run("ws-1", run_id)
            await asyncio.sleep(0.01)
            assert task.cancelled() or not task.done()
            task.cancel("user_cancelled")

        monkeypatch.setattr(trigger_exec, "_execute_target", _slow_target)
        monkeypatch.setattr(trigger_exec, "CANCEL_WATCH_SECONDS", 0.01)
        monkeypatch.setattr(trigger_exec, "_watch_cancel", _fast_watch)
        monkeypatch.setattr(trigger_exec, "_heartbeat_lease", trigger_exec._heartbeat_lease)
        await trigger_exec.execute_claimed_run(run)
        assert run.status == "cancelled", "取消终态不被 finalize 覆盖（CAS 守卫）"
        release.set()


class TestDurableApproval:
    async def test_waiting_approval_terminal_carries_conversation(self, env, monkeypatch):
        """③ durable approval：审批等待不占进程——waiting_approval 终态 + 会话引用。

        会话挂起表持久化（native runtime 既有），批准经 conversationId 续聊；
        run 层只记录等待态，worker 释放即返回。
        """
        trigger = make_trigger(target_type="agent")
        run = AgentTriggerRun(
            id="r-8", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="running",
            execution_lease_owner="inst-A",
            execution_lease_expires_at=NOW + timedelta(seconds=90),
            started_at=NOW, created_by="user-a",
        )
        _put(env, trigger, run)

        async def _suspend(_trigger, _payload):
            return {
                "status": "waiting_approval", "ref_type": "agent_session",
                "ref_id": "conv-77", "error": "等待人工审批", "cost": {"tool_calls": 1},
            }

        monkeypatch.setattr(trigger_exec, "_execute_target", _suspend)
        await trigger_exec.execute_claimed_run(run)
        assert run.status == "waiting_approval"
        assert run.run_ref_type == "agent_session"
        assert run.run_ref_id == "conv-77", "审批等待即释放 worker，接管入口=会话 ID"
        assert trigger.consecutive_failures == 0, "挂起不计熔断失败（FR-8）"

    async def test_finalize_does_not_overwrite_reaped_terminal(self, env):
        """finalize CAS 守卫：已被收割（interrupted）的运行不再覆盖终态。"""
        trigger = make_trigger()
        run = AgentTriggerRun(
            id="r-9", trigger_id="t-1", workspace_id="ws-1", trigger_type="cron",
            event_summary="", input_snapshot={}, status="interrupted",
            terminal_reason="execution_lease_lost", created_by="user-a",
        )
        _put(env, trigger, run)
        result = await trigger_exec._finalize_run(
            "t-1", run_id="r-9", workspace_id="ws-1",
            execution={"status": "succeeded", "ref_type": None, "ref_id": None, "error": ""},
            now=NOW,
        )
        assert result["reason"] == "already_terminal"
        assert run.status == "interrupted"


class TestPinnedPlanScheduling:
    """被钉住的计划（fixed plan）调度（v3.0）：pinned → 定时确定性复跑。"""

    def _pinned_plan(self, plan_id="p-1", schedule=None):
        from app.models.agent_plan import AgentPlan

        return AgentPlan(
            id=plan_id, workspace_id="ws-1", conversation_id="c-1", thread_id=None,
            source_run_id=None, plan_revision=1, status="pinned",
            title="t", steps=[{"step": 1, "content": "出日报"}],
            pinned_schedule=schedule or {
                "scheduleType": "interval", "intervalMinutes": 60,
                "timezone": "Asia/Shanghai",
                "nextRunAt": (NOW - timedelta(minutes=1)).isoformat(),
                "maxSteps": 5,
            },
            created_by="user-a",
        )

    async def test_due_pinned_plan_enqueued_with_cas_next_run(self, env):
        """到期钉住计划投递 queued + nextRunAt CAS 推进（同事务，双实例不重复投递）。"""
        plan = self._pinned_plan()
        _put(env, plan)
        env["routes"] = [("agent_plans", lambda stmt: _FakeResult([plan]))]
        enqueued = await trigger_exec.run_due_pinned_plans_once(now=NOW)
        assert enqueued == 1
        runs = [v for k, v in env.items() if k[0] == "AgentTriggerRun"]
        assert len(runs) == 1
        run = runs[0]
        assert run.status == "queued"
        assert run.trigger_type == "pinned_plan"
        assert run.trigger_id == "plan:p-1"
        assert run.input_snapshot["steps"][0]["content"] == "出日报", "钉住的是批准的计划编排"
        schedule = plan.pinned_schedule
        assert datetime.fromisoformat(schedule["nextRunAt"]) > NOW, "nextRunAt 已推进（防重复投递）"
        # 再扫一次：未到期不重复投递
        again = await trigger_exec.run_due_pinned_plans_once(now=NOW)
        assert again == 0

    async def test_pinned_plan_without_schedule_never_scheduled(self, env):
        """无调度规格的钉住计划只保存不复跑（手动回放走计划面）。"""
        plan = self._pinned_plan(schedule={"scheduleType": None})
        _put(env, plan)
        assert await trigger_exec.run_due_pinned_plans_once(now=NOW) == 0
        runs = [v for k, v in env.items() if k[0] == "AgentTriggerRun"]
        assert runs == []

    async def test_future_schedule_not_enqueued(self, env):
        plan = self._pinned_plan(
            schedule={
                "scheduleType": "interval", "intervalMinutes": 60,
                "timezone": "Asia/Shanghai",
                "nextRunAt": (NOW + timedelta(hours=2)).isoformat(),
            }
        )
        _put(env, plan)
        assert await trigger_exec.run_due_pinned_plans_once(now=NOW) == 0

    async def test_finalize_pinned_plan_run_without_trigger_row(self, env):
        """钉住 run 的 finalize：无 trigger 行走纯 run 终态（熔断载体随计划治理登记）。"""
        run = AgentTriggerRun(
            id="rp-1", trigger_id="plan:p-1", workspace_id="ws-1", trigger_type="pinned_plan",
            event_summary="", input_snapshot={}, status="running",
            execution_lease_owner="inst-A",
            execution_lease_expires_at=NOW + timedelta(seconds=90),
            started_at=NOW, created_by="user-a",
        )
        _put(env, run)
        result = await trigger_exec._finalize_run(
            "plan:p-1", run_id="rp-1", workspace_id="ws-1",
            execution={"status": "succeeded", "ref_type": "agent_session", "ref_id": "c-5", "error": ""},
            now=NOW,
        )
        assert result["status"] == "succeeded"
        assert run.status == "succeeded" and run.run_ref_id == "c-5"

    @pytest.mark.parametrize("message_id", ["msg-pin", None])
    async def test_claimed_pinned_plan_runs_plan_target(self, env, monkeypatch, message_id):
        """钉住 run 的执行目标 = 计划驱动的 agent 会话（risk_only，钉住不构成免审批）。"""
        run = AgentTriggerRun(
            id="rp-2", trigger_id="plan:p-1", workspace_id="ws-1", trigger_type="pinned_plan",
            event_summary="", input_snapshot={
                "planId": "p-1", "planRevision": 1,
                "steps": [{"step": 1, "content": "出日报"}],
                "schedule": {"maxSteps": 5},
            },
            status="running", execution_lease_owner="inst-A",
            execution_lease_expires_at=NOW + timedelta(seconds=90),
            started_at=NOW, created_by="user-a",
        )
        _put(env, run)
        captured: dict = {}

        class _FakeRequest:
            def __init__(self, **kwargs):
                self.__dict__.update(kwargs)
                captured.update(kwargs)

        async def _fake_chat(session, request, *, model_config=None, trusted_actor_id=None, pinned_run):
            assert (pinned_run.plan_id, pinned_run.plan_revision, pinned_run.pinned_run_id) == (
                "p-1", 1, "rp-2"
            )
            return SimpleNamespace(
                status="succeeded", conversation_id="c-pin", tool_calls=[1], errors=[],
                approval_requests=[], content="日报正文", _terminal_message_id=message_id,
            )

        async def _fake_config(self, workspace_id):
            return None

        monkeypatch.setattr("app.schemas.agent_chat.AgentChatRequest", _FakeRequest)
        monkeypatch.setattr("app.services.agent_chat_service.execute_agent_chat", _fake_chat)
        monkeypatch.setattr(
            "app.services.model_service.ModelConfigService.get_config", _fake_config
        )
        await trigger_exec.execute_claimed_run(run)
        assert run.status == "succeeded" and run.run_ref_id == "c-pin"
        if message_id:
            assert run.delivery_snapshot["content"] == "日报正文"
            assert run.delivery_snapshot["messageId"] == message_id
            assert run.delivery_snapshot["contentHash"].startswith("sha256:")
        else:
            assert run.delivery_snapshot is None
        assert captured["approval_mode"] == "risk_only"
        assert captured["max_steps"] == 5
        assert "已批准的计划" in captured["prompt"] and "出日报" in captured["prompt"]
