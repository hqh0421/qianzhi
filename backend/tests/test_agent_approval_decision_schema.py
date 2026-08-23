import pytest
from pydantic import ValidationError

from app.schemas.agent_chat import AgentChatRequest


def test_rejection_requires_execution_feedback():
    with pytest.raises(ValidationError, match="必须填写执行建议"):
        AgentChatRequest(
            prompt="不批准",
            approvalId="approval-1",
            approvalDecision="reject",
        )


def test_approval_requires_tool_call_credentials():
    with pytest.raises(ValidationError, match="必须提供完整的工具调用凭证"):
        AgentChatRequest(
            prompt="批准",
            approvalId="approval-1",
            approvalDecision="approve",
        )


def test_rejection_accepts_bounded_feedback_without_approval_keys():
    request = AgentChatRequest(
        prompt="不批准该操作。执行建议：只归档，不删除。",
        approvalId="approval-1",
        approvalDecision="reject",
        approvalFeedback="只归档，不删除。",
    )

    assert request.approval_decision == "reject"
    assert request.approved_tool_call_keys == set()
