"""No live model, external tool or database calls in this routing slice."""
import asyncio
from types import SimpleNamespace

import pytest

from app.api.v1.agent import AgentChatWrapper
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.schemas.agent_runtime import AgentRuntimeRunResponse
from app.services.agent_branch_resolver import AgentBranch
from app.services.agent_chat_handlers.workspace_agent_handler import handle_workspace_agent_chat
from app.services.workspace_agent.routing_service import route_workspace_agent_request
from app.services.workspace_agent.runtime_service import run_workspace_agent_runtime
from app.services.workspace_agent.workflow_intent import resolve_workspace_workflow_intent


@pytest.mark.parametrize(
    "prompt, mode, target, reason, signals",
    [
        ("不要联网，解释一下网页与网站的区别", "supervisor", None, "explicit_constraint", ["explicit_no_network"]),
        ("不用联网，说明网络搜索原理", "supervisor", None, "explicit_constraint", ["explicit_no_network"]),
        ("Please do not use the internet; explain websites", "supervisor", None, "explicit_constraint", ["explicit_no_network"]),
        ("不要调用任何工具，查询文件", "supervisor", None, "explicit_constraint", ["explicit_no_tools"]),
        ("不要删除文件", "supervisor", None, "explicit_constraint", ["explicit_restriction"]),
        ("只允许读取文件", "supervisor", None, "explicit_constraint", ["explicit_restriction"]),
        ("网页是什么概念？", "supervisor", None, "conceptual_request", []),
        ("解释一下文件目录含义", "supervisor", None, "conceptual_request", []),
        ("查询知识库里的项目验收标准", "specialist", "knowledge", "single_domain_read_only", []),
        ("调研最新全球经济", "specialist", "research", "single_domain_read_only", []),
        ("打开网站点击网页筛选", "specialist", "rpa", "single_domain_controlled_browser", []),
        ("列出工作区文件夹中的文件", "specialist", "file", "single_domain_read_only", []),
        ("查询数据表中的记录", "specialist", "data", "single_domain_read_only", []),
        ("查询知识库然后整理为文件", "supervisor", None, "multiple_domains", []),
        ("删除工作区文件", "supervisor", None, "side_effect_or_write", []),
    ],
)
def test_route_signal_regressions(prompt, mode, target, reason, signals):
    decision = route_workspace_agent_request(prompt)
    assert (decision.execution_mode, decision.target_agent, decision.reason, decision.constraint_signals) == (
        mode, target, reason, signals
    )


def test_context_approval_routes_remain_pinned():
    decision = route_workspace_agent_request("不要联网，搜索新闻", has_history=True)
    assert decision.reason == "conversation_context"
    assert decision.constraint_signals == ["explicit_no_network"]
    assert route_workspace_agent_request("继续", approval_resume=True).reason == "approval_resume"


@pytest.mark.parametrize("prompt,action", [
    ("不要创建一个工作流", "none"),
    ("请勿创建一个工作流", "none"),
    ("如何创建新的工作流？", "none"),
    ("解释一下怎么创建工作流", "none"),
    ("请分析‘创建一个工作流’这个命令", "none"),
    ("创建一个工作流但不要创建任何文件", "none"),
    ("请帮我创建一个新的请假审批工作流", "create"),
    ("please create a new workflow", "create"),
])
def test_automatic_workflow_creation_is_conservative(prompt, action):
    assert resolve_workspace_workflow_intent(prompt, []).action == action


def _mock_response():
    return AgentRuntimeRunResponse(content="mock response", status="succeeded", model="mock-agent", tokens={})


@pytest.mark.parametrize("prompt", [
    "不要联网，解释一下网页与网站的区别",
    "不要创建一个工作流，只解释如何创建",
    "解释一下如何创建工作流",
    "请分析‘创建一个工作流’这个命令",
])
def test_handler_does_not_preexecute_specialist_or_create_workflow(monkeypatch, prompt):
    added_messages = []
    native_calls = []

    class Repository:
        async def add_message(self, _conversation, **kwargs):
            added_messages.append(kwargs)
            return SimpleNamespace(id="message-1")

        async def list_messages(self, *_args, **_kwargs):
            return []

    async def resolve_session(*_args, **_kwargs):
        return SimpleNamespace(
            conversation=SimpleNamespace(id="c1", workspace_id="w1"),
            repository=Repository(),
        )

    async def fail_if_called(*_args, **_kwargs):
        pytest.fail("negative/conceptual request triggered unintended pre-execution")

    async def run_native(**kwargs):
        native_calls.append(kwargs["user_message"])
        return _mock_response()

    async def empty(*_args, **_kwargs):
        return []

    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.resolve_agent_session", resolve_session
    )
    monkeypatch.setattr(
        "app.services.agent_chat_handlers.workspace_agent_handler.workflow_service.save_workflow_db", fail_if_called
    )
    monkeypatch.setattr("app.services.workspace_agent.runtime_service._run_specialist_fast_path", fail_if_called)
    monkeypatch.setattr(
        "app.services.workspace_agent.native_runtime_service.run_native_workspace_agent", run_native
    )
    monkeypatch.setattr("app.services.context_compression_service.compress_if_needed", empty)
    monkeypatch.setattr("app.services.agent_chat_handlers.workspace_agent_handler.auto_title_after_first_turn", empty)
    result = asyncio.run(handle_workspace_agent_chat(
        SimpleNamespace(),
        AgentBranch(
            surface="workspace_agent", scope_type="workspace", scope_id="w1", workflow_id=None, workspace_id="w1",
        ),
        AgentChatRequest(surface="workspace_agent", workspaceId="w1", prompt=prompt),
        model_config=SimpleNamespace(model="mock-agent"),
        trusted_actor_id="u1",
    ))
    assert len(native_calls) == 1 and prompt in native_calls[0]
    assert result.workflow_id is None
    # This is the response model used by POST /agents/chat.
    evidence = AgentChatWrapper(result=result).model_dump(by_alias=True)["result"]["intentDecision"]
    assert evidence["schemaVersion"] == "qianzhi.intent.v1"
    assert evidence["initialExecutionMode"] == evidence["executionMode"] == "supervisor"
    assert evidence["targetAgent"] is None and evidence["fastPath"] is False
    assert evidence["confidenceKind"] == "heuristic"
    assert evidence == added_messages[-1]["metadata"]["contextMeta"]["intentDecision"]
    if prompt.startswith("不要联网"):
        assert "explicit_no_network" in evidence["constraintSignals"]
    else:
        assert evidence["reason"] in {"conceptual_request", "explicit_constraint", "side_effect_or_write"}


@pytest.mark.parametrize("escalate", [False, True])
def test_runtime_reports_first_and_final_route(monkeypatch, escalate):
    async def fast(**kwargs):
        if escalate:
            return None, {"escalationReason": "specialist_result_incomplete"}
        return _mock_response(), {"needsSupervisorReview": False}

    async def native(**kwargs):
        return _mock_response()

    monkeypatch.setattr("app.services.workspace_agent.runtime_service._run_specialist_fast_path", fast)
    monkeypatch.setattr("app.services.workspace_agent.native_runtime_service.run_native_workspace_agent", native)
    response = asyncio.run(run_workspace_agent_runtime(
        workspace_id="w1", conversation_id="c1", trusted_actor_id="u1",
        system_prompt="system", history_messages=[], user_message="列出工作区文件",
        max_steps=5, model_config=SimpleNamespace(model="mock-agent"),
    ))
    evidence = response.structured["intentDecision"]
    assert evidence["initialExecutionMode"] == "specialist"
    assert evidence["targetAgent"] == "file"
    assert evidence["executionMode"] == ("supervisor" if escalate else "specialist")
    assert evidence["fastPath"] is not escalate
    assert evidence["needsReview"] is escalate
    assert evidence["escalatedFrom"] == ("file" if escalate else None)
    assert evidence["escalationReason"] == ("specialist_result_incomplete" if escalate else None)


def test_unrouted_chat_response_does_not_invent_intent():
    response = AgentChatResponse(
        surface="workspace_agent", conversationId="c1", content="mock", status="succeeded"
    )
    assert response.model_dump(by_alias=True)["intentDecision"] is None
