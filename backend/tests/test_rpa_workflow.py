from __future__ import annotations

import pytest

from app.core.agent.rpa_workflow import compile_rpa_workflow, replay_rpa_workflow
from app.core.agent.tool_safety import requires_confirmation


def test_compile_workflow_removes_runtime_values_and_is_stable() -> None:
    source = [
        {"action": "fill_field", "selector": "#title", "value": "机密标题"},
        {"action": "save_draft", "selector": "#save", "expectedText": "草稿已保存", "idempotencyKey": "save-00001"},
        {"action": "extract"},
    ]
    first = compile_rpa_workflow(objective="保存草稿", url="https://example.com/editor", steps=source)
    second = compile_rpa_workflow(objective="保存草稿", url="https://example.com/editor", steps=source)
    assert first["workflowId"] == second["workflowId"]
    assert first["steps"][0]["value"] == "%step_1_value%"
    assert "机密标题" not in str(first)
    assert first["executionMode"] == "deterministic_replay"


def test_replay_binds_inputs_and_rejects_origin_change() -> None:
    definition = compile_rpa_workflow(
        objective="填写标题",
        url="https://example.com/editor",
        steps=[{"action": "fill_field", "selector": "#title", "value": "标题"}],
    )
    steps = replay_rpa_workflow(definition, url="https://example.com/other", inputs={"step_1_value": "新标题"})
    assert steps[0]["value"] == "新标题"
    with pytest.raises(ValueError, match="origin_mismatch"):
        replay_rpa_workflow(definition, url="https://evil.example/editor", inputs={"step_1_value": "新标题"})


def test_replayed_write_workflow_still_requires_exact_approval() -> None:
    definition = compile_rpa_workflow(
        objective="保存草稿",
        url="https://example.com/editor",
        steps=[{"action": "save_draft", "selector": "#save", "expectedText": "已保存", "idempotencyKey": "save-00001"}],
    )
    assert (
        requires_confirmation(
            "run_browser_task",
            {"workflowDefinition": definition, "workflowInputs": {}},
        )
        is True
    )
