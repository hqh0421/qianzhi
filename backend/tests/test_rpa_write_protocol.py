from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.agent.tool_safety import requires_confirmation
from app.core.agent.tools import web_retrieval
from app.core.agent.tools.web_retrieval import BrowserWorkflowStep, _audit_rpa_write, _worker_commands


def test_fill_field_is_reversible_but_external_writes_require_approval() -> None:
    assert (
        requires_confirmation(
            "run_browser_task",
            {"steps": [{"action": "fill_field", "selector": "#title", "value": "草稿标题"}]},
        )
        is False
    )
    for action in ("upload", "save_draft", "submit"):
        assert (
            requires_confirmation(
                "run_browser_task",
                {"steps": [{"action": action, "selector": "#save"}]},
            )
            is True
        )


def test_write_action_contract_requires_idempotency_and_postcondition() -> None:
    with pytest.raises(ValidationError, match="idempotencyKey"):
        BrowserWorkflowStep(action="save_draft", selector="#save", expectedText="已保存")
    with pytest.raises(ValidationError, match="expectedText"):
        BrowserWorkflowStep(action="submit", selector="#submit", idempotencyKey="submit-123")


def test_worker_commands_preserve_snapshot_approval_bound_write_evidence() -> None:
    commands = _worker_commands(
        "https://example.com/editor",
        [
            {
                "action": "fill_field",
                "selector": "@e2",
                "snapshotId": "snap-1",
                "value": "标题",
            },
            {
                "action": "save_draft",
                "selector": "@e7",
                "snapshotId": "snap-2",
                "expectedText": "草稿已保存",
                "idempotencyKey": "save-draft-001",
            },
            {"action": "extract"},
        ],
        new_session=False,
    )
    assert commands[0] == {
        "action": "fill",
        "semanticAction": "fill_field",
        "selector": "@e2",
        "value": "标题",
        "snapshotId": "snap-1",
        "expectedText": "",
    }
    assert commands[1]["semanticAction"] == "save_draft"
    assert commands[1]["snapshotId"] == "snap-2"
    assert commands[1]["expectedText"] == "草稿已保存"
    assert commands[1]["idempotencyKey"] == "save-draft-001"


def test_wait_for_compiles_to_a_condition_not_a_fixed_sleep() -> None:
    commands = _worker_commands(
        "https://example.com",
        [{"action": "wait_for", "selector": "#loaded", "expectedText": "加载完成"}],
        new_session=False,
    )
    assert commands[0] == {"action": "wait_for", "selector": "#loaded", "expectedText": "加载完成"}


def test_wait_for_accepts_visible_text_without_selector() -> None:
    step = BrowserWorkflowStep(action="wait_for", value="用户分析")
    assert step.expected_text == "用户分析"
    commands = _worker_commands(
        "https://example.com",
        [{"action": "wait_for", "value": "用户分析"}],
        new_session=False,
    )
    assert commands == [
        {"action": "wait_for", "selector": "body", "expectedText": "用户分析"},
        {"action": "snapshot"},
        {"action": "screenshot"},
    ]


@pytest.mark.asyncio
async def test_write_audit_is_appended_with_only_redacted_metadata(monkeypatch) -> None:
    captured = {}

    async def fake_append(_session, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(web_retrieval.identity_service, "append_audit_log", fake_append)
    metadata = await _audit_rpa_write(
        object(),
        workspace_id="workspace-1",
        actor_user_id="user-1",
        browser_session_id="steel-secret-session",
        requested_steps=[
            {
                "action": "save_draft",
                "selector": "#save",
                "expectedText": "草稿已保存",
                "idempotencyKey": "save-article-0001",
                "value": "private article body",
            }
        ],
        worker_steps=[
            {
                "action": "click",
                "semanticAction": "save_draft",
                "ok": True,
                "postcondition": {"passed": True, "evidence": "private page contents"},
            }
        ],
    )
    serialized = str(captured)
    assert captured["action"] == "rpa.browser_write_executed"
    assert captured["resource_id"] != "steel-secret-session"
    assert metadata["containsSensitiveValues"] is False
    assert "private article body" not in serialized
    assert "private page contents" not in serialized
    assert "草稿已保存" not in serialized
