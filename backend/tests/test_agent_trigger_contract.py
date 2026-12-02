"""模块 17 FR-1：统一 Trigger 契约——离线契约测试。

§7.2 预算 fail-closed、触发源类型校验、cron next_run 复用计算、
序列化不回传 webhook_secret、automation.* 能力位矩阵。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.agent_trigger_service import (
    AgentTriggerService,
    serialize_trigger,
    validate_budget,
    validate_trigger_payload,
)

VALID_BUDGET = {
    "max_steps": 30,
    "max_tokens": 100_000,
    "max_duration_seconds": 600,
    "max_tool_calls": 20,
}


def _base_payload(**overrides):
    payload = {
        "trigger_type": "cron",
        "name": "每日九点日报",
        "target_type": "agent",
        "target_id": "agent-1",
        "budget": dict(VALID_BUDGET),
        "schedule_type": "daily",
        "time_of_day": "09:00",
        "timezone_name": "Asia/Shanghai",
    }
    payload.update(overrides)
    return payload


# ── §7.2 预算 fail-closed ────────────────────────────────────────────


def test_budget_missing_is_rejected():
    with pytest.raises(ValueError, match="不允许无预算"):
        validate_budget(None)
    with pytest.raises(ValueError, match="不允许无预算"):
        validate_budget({})


@pytest.mark.parametrize("key", ["max_steps", "max_tokens", "max_duration_seconds", "max_tool_calls"])
def test_budget_each_required_key_must_be_positive_int(key):
    budget = dict(VALID_BUDGET)
    budget.pop(key)
    with pytest.raises(ValueError, match=key):
        validate_budget(budget)
    budget = dict(VALID_BUDGET)
    budget[key] = 0
    with pytest.raises(ValueError, match=key):
        validate_budget(budget)
    budget[key] = "30"
    with pytest.raises(ValueError, match=key):
        validate_budget(budget)


def test_budget_optional_monthly_is_validated():
    assert "monthly_budget_runs" in validate_budget({**VALID_BUDGET, "monthly_budget_runs": 50})
    with pytest.raises(ValueError, match="monthly_budget_runs"):
        validate_budget({**VALID_BUDGET, "monthly_budget_runs": 0})


# ── 触发源类型与字段校验 ──────────────────────────────────────────────


def test_cron_payload_computes_next_run_and_normalizes_budget():
    fields = validate_trigger_payload(**_base_payload())
    assert fields["next_run_at"] is not None
    assert fields["budget"]["max_steps"] == 30
    assert fields["trigger_type"] == "cron"


def test_cron_rejects_unknown_schedule_type():
    with pytest.raises(ValueError, match="interval、daily 或 weekly"):
        validate_trigger_payload(**_base_payload(schedule_type="cron_expr"))


def test_event_requires_event_type():
    with pytest.raises(ValueError, match="event_type"):
        validate_trigger_payload(**_base_payload(trigger_type="event", event_type=None))
    fields = validate_trigger_payload(
        **_base_payload(trigger_type="event", event_type="knowledge_base.updated")
    )
    assert fields["event_type"] == "knowledge_base.updated"


def test_webhook_rejects_internal_event_type():
    with pytest.raises(ValueError, match="webhook"):
        validate_trigger_payload(**_base_payload(trigger_type="webhook", event_type="x"))


def test_unknown_trigger_type_and_target_rejected():
    with pytest.raises(ValueError, match="trigger_type"):
        validate_trigger_payload(**_base_payload(trigger_type="email"))
    with pytest.raises(ValueError, match="target_type"):
        validate_trigger_payload(**_base_payload(target_type="computer"))
    with pytest.raises(ValueError, match="目标"):
        validate_trigger_payload(**_base_payload(target_id=""))


# ── 序列化：webhook_secret 绝不回传 ──────────────────────────────────


def test_serialize_excludes_webhook_secret():
    row = SimpleNamespace(
        id="t1",
        workspace_id="ws-1",
        name="n",
        trigger_type="webhook",
        enabled=True,
        status="active",
        paused_reason="",
        schedule_type=None,
        interval_minutes=None,
        time_of_day=None,
        weekdays=[],
        timezone="Asia/Shanghai",
        next_run_at=None,
        last_run_at=None,
        last_run_id=None,
        last_status=None,
        last_error="",
        webhook_secret="super-secret-value",
        event_type=None,
        event_filter={},
        target_type="agent",
        target_id="a1",
        input_mapping={},
        budget=dict(VALID_BUDGET),
        min_interval_seconds=0,
        max_concurrency=1,
        idempotency_window_seconds=3600,
        consecutive_failures=0,
        circuit_paused_at=None,
        circuit_last_error="",
        created_at=None,
        updated_at=None,
    )
    data = serialize_trigger(row)
    assert "webhook_secret" not in data
    assert "super-secret-value" not in str(data)
    assert data["hasWebhookSecret"] is True


# ── 服务层创建：webhook 密钥仅一次 + 目标存在性 ───────────────────────


class _FakeSession:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        return None

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return SimpleNamespace(
            id=pk,
            workspace_id="ws-1",
            tenant_id="ws-1",
            name="target",
            trigger_type="webhook",
        )


@pytest.mark.asyncio
async def test_create_webhook_returns_secret_once_and_persists_it():
    svc = AgentTriggerService(_FakeSession())
    trigger, secret = await svc.create(
        "ws-1",
        actor_id="user-a",
        **_base_payload(trigger_type="webhook"),
    )
    assert secret and trigger.webhook_secret == secret
    again = await svc.rotate_webhook_secret("ws-1", trigger.id)
    assert again is not None
    assert again[1] != secret


@pytest.mark.asyncio
async def test_create_rejects_missing_target_without_leaking_existence():
    class _EmptySession(_FakeSession):
        async def get(self, model, pk):
            return None

    svc = AgentTriggerService(_EmptySession())
    with pytest.raises(ValueError, match="目标不存在"):
        await svc.create("ws-1", actor_id="user-a", **_base_payload())


# ── automation.* 能力位矩阵（12 §4.2b 同口径的授权面） ────────────────


def test_automation_capability_matrix():
    from app.services.identity_service import has_capability

    assert has_capability("owner", "automation.write") is True
    assert has_capability("owner", "automation.delete") is True
    assert has_capability("editor", "automation.write") is True
    assert has_capability("editor", "automation.delete") is False
    assert has_capability("member", "automation.read") is True
    assert has_capability("member", "automation.write") is False
    assert has_capability("viewer", "automation.read") is True
    assert has_capability("viewer", "automation.write") is False
