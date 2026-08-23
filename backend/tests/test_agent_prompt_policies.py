from app.core.agent.copilot_payload import build_workflow_copilot_system_prompt
from app.core.agent.prompt_policies import (
    CLARIFICATION_PROTOCOL_MARKER,
    append_subagent_clarification_protocol,
    build_main_agent_clarification_protocol,
    build_subagent_clarification_protocol,
    is_subagent_clarification_request,
)
from app.core.agent.tools.registry import AgentToolRegistry


def test_main_clarification_protocol_separates_user_choices_from_read_only_facts():
    prompt = build_main_agent_clarification_protocol()

    assert CLARIFICATION_PROTOCOL_MARKER in prompt
    assert "二次确认" in prompt
    assert "不得先执行后补问" in prompt
    assert "只读查询不能替用户决定偏好" in prompt
    assert "请求本身完整明确时直接执行" in prompt


def test_subagent_clarification_protocol_has_machine_visible_escalation_contract():
    prompt = build_subagent_clarification_protocol()

    assert "`[需要澄清]`" in prompt
    assert "待用户确认" in prompt
    assert "未执行任何变更" in prompt
    assert "不得重复询问已确认事项" in prompt


def test_subagent_protocol_append_is_idempotent():
    once = append_subagent_clarification_protocol("领域指令")
    twice = append_subagent_clarification_protocol(once)

    assert twice == once
    assert twice.count(CLARIFICATION_PROTOCOL_MARKER) == 1


def test_subagent_clarification_request_marker_is_machine_detectable():
    assert is_subagent_clarification_request("[需要澄清]\n待用户确认：目标文件") is True
    assert is_subagent_clarification_request("任务已完成") is False


def test_workflow_copilot_uses_same_clarification_gate():
    prompt, _ = build_workflow_copilot_system_prompt(AgentToolRegistry())

    assert CLARIFICATION_PROTOCOL_MARKER in prompt
    assert "用户意图或取舍不明确时" in prompt
    assert "确认前不得调用执行型工具" in prompt
