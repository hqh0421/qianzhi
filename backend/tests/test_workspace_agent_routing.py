import asyncio
from types import SimpleNamespace

from app.core.agent.subagent import SubAgentResult
from app.core.agent.tools.registry import AgentToolRegistry
from app.schemas.agent_runtime import (
    AgentCitation,
    AgentRuntimeRunResponse,
    AgentRuntimeToolCall,
)
from app.services.workspace_agent.routing_service import route_workspace_agent_request
from app.services.workspace_agent.runtime_service import (
    _run_specialist_fast_path,
    run_workspace_agent_runtime,
)
from app.services.workspace_agent.workflow_intent import resolve_workspace_workflow_intent


def test_workspace_workflow_creation_gets_a_fresh_scope() -> None:
    intent = resolve_workspace_workflow_intent("请帮我创建一个新的请假审批工作流", [])

    assert intent.action == "create"
    assert intent.workflow_id is None


def test_workspace_workflow_reference_is_an_explicit_edit_target() -> None:
    intent = resolve_workspace_workflow_intent(
        "给它加一个审批节点",
        [{"type": "workflow", "id": "wf_existing"}],
    )

    assert intent.action == "edit"
    assert intent.workflow_id == "wf_existing"


def test_explicit_workflow_id_wins_over_resource_reference() -> None:
    intent = resolve_workspace_workflow_intent(
        "创建工作流",
        [{"type": "workflow", "id": "wf_reference"}],
        "wf_requested",
    )

    assert intent.action == "edit"
    assert intent.workflow_id == "wf_requested"


def test_clear_research_request_uses_specialist_fast_path() -> None:
    decision = route_workspace_agent_request("分析一下今天大盘的走势和最新行情")

    assert decision.execution_mode == "specialist"
    assert decision.target_agent == "research"
    assert decision.needs_review is False


def test_browser_interaction_routes_directly_to_rpa_and_not_research() -> None:
    decision = route_workspace_agent_request("打开网站并点击网页筛选条件，再翻页提取结果")

    assert decision.execution_mode == "specialist"
    assert decision.target_agent == "rpa"
    assert decision.reason == "single_domain_controlled_browser"


def test_open_browser_login_request_routes_directly_to_rpa() -> None:
    decision = route_workspace_agent_request("你给我打开浏览器，登录微信公众号平台")

    assert decision.execution_mode == "specialist"
    assert decision.target_agent == "rpa"


def test_clear_knowledge_request_uses_specialist_fast_path() -> None:
    decision = route_workspace_agent_request("在知识库中查询项目验收标准")

    assert decision.execution_mode == "specialist"
    assert decision.target_agent == "knowledge"


def test_clear_file_and_data_reads_use_specialist_fast_path() -> None:
    file_decision = route_workspace_agent_request("列出工作区文件夹中的文件")
    data_decision = route_workspace_agent_request("查询数据表中最近十条记录")

    assert file_decision.execution_mode == "specialist"
    assert file_decision.target_agent == "file"
    assert data_decision.execution_mode == "specialist"
    assert data_decision.target_agent == "data"


def test_file_read_fast_path_does_not_require_citations(monkeypatch) -> None:
    async def load_registry(**_kwargs):
        return AgentToolRegistry()

    async def run_file_agent(*_args, **_kwargs):
        return SubAgentResult(ok=True, content="工作区共有 3 个文件。")

    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.run_subagent",
        run_file_agent,
    )
    decision = route_workspace_agent_request("列出工作区文件")

    response, metadata = asyncio.run(
        _run_specialist_fast_path(
            decision=decision,
            task="列出工作区文件",
            workspace_id="workspace-1",
            model_config=None,
            session=None,
            trusted_actor_id=None,
            progress_callback=None,
            abort_signal=None,
        )
    )

    assert response is not None
    assert response.content == "工作区共有 3 个文件。"
    assert metadata["needsSupervisorReview"] is False


def test_fast_path_clarification_is_escalated_without_direct_delivery(monkeypatch) -> None:
    async def load_registry(**_kwargs):
        return AgentToolRegistry()

    async def run_file_agent(*_args, **_kwargs):
        return SubAgentResult(
            ok=True,
            content=(
                "[需要澄清]\n当前理解：读取一个工作区文件。\n"
                "待用户确认：具体文件。\n确认前状态：未执行任何变更。"
            ),
        )

    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.load_agent_tool_registry",
        load_registry,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.run_subagent",
        run_file_agent,
    )
    decision = route_workspace_agent_request("读取工作区文件")

    response, metadata = asyncio.run(
        _run_specialist_fast_path(
            decision=decision,
            task="读取工作区文件",
            workspace_id="workspace-1",
            model_config=None,
            session=None,
            trusted_actor_id=None,
            progress_callback=None,
            abort_signal=None,
        )
    )

    assert response is None
    assert metadata["clarificationRequired"] is True
    assert metadata["escalationReason"] == "clarification_required"


def test_cross_domain_request_uses_supervisor() -> None:
    decision = route_workspace_agent_request("搜索最新行业资料并创建一个工作流")

    assert decision.execution_mode == "supervisor"
    assert decision.reason in {"side_effect_or_write", "multiple_domains"}


def test_workflow_and_side_effect_requests_use_supervisor() -> None:
    assert route_workspace_agent_request("查看工作流当前节点").execution_mode == "supervisor"
    assert route_workspace_agent_request("删除工作区文件").execution_mode == "supervisor"
    assert route_workspace_agent_request("更新数据表中的记录").execution_mode == "supervisor"


def test_resources_and_approval_resume_disable_fast_path() -> None:
    assert route_workspace_agent_request("搜索最新消息", has_resource_refs=True).execution_mode == "supervisor"
    assert route_workspace_agent_request("搜索最新消息", has_history=True).reason == "conversation_context"
    assert route_workspace_agent_request("继续", approval_resume=True).execution_mode == "supervisor"


def test_ambiguous_general_question_falls_back_to_supervisor() -> None:
    decision = route_workspace_agent_request("帮我分析一下这个问题")

    assert decision.execution_mode == "supervisor"
    assert decision.reason == "no_high_confidence_route"


def test_knowledge_result_always_escalates_to_supervisor(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.settings.agent_runtime_backend",
        "legacy",
    )
    events: list[dict] = []
    captured_user_message: list[str] = []
    specialist_call = AgentRuntimeToolCall(
        name="knowledge",
        arguments={"task": "在知识库中查询项目验收标准"},
        result={"ok": True, "summary": "知识库检索结果"},
    )
    specialist_citation = AgentCitation(title="知识库来源", documentId="doc-1")

    async def run_fast_path(**_kwargs):
        return None, {
            "specialistContent": "知识库检索结果",
            "specialistToolCall": specialist_call,
            "specialistCitations": [specialist_citation],
            "specialistTokens": {"prompt": 2, "completion": 3, "total": 5},
            "escalationReason": "specialist_requires_supervisor_review",
        }

    class FakeRuntime:
        async def run(self, request, **_kwargs):
            captured_user_message.append(request.messages[-1].content)
            return AgentRuntimeRunResponse(
                content="主智能体整理后的知识库答案",
                status="succeeded",
                model="test-model",
                tokens={"prompt": 7, "completion": 11, "total": 18},
            )

    async def progress(event):
        events.append(event)

    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service._run_specialist_fast_path",
        run_fast_path,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.AgentRuntime",
        FakeRuntime,
    )

    result = asyncio.run(
        run_workspace_agent_runtime(
            workspace_id="workspace-1",
            conversation_id="conversation-1",
            system_prompt="system",
            history_messages=[],
            user_message="在知识库中查询项目验收标准",
            routing_prompt="在知识库中查询项目验收标准",
            max_steps=5,
            progress_callback=progress,
        )
    )

    assert result.content == "主智能体整理后的知识库答案"
    assert "[knowledge 子智能体预执行结果]" in captured_user_message[0]
    assert events[0]["type"] == "route_decided"
    assert events[0]["targetAgent"] == "knowledge"
    assert any(event["type"] == "route_escalated" for event in events)
    assert result.structured["routeDecision"]["escalatedFrom"] == "knowledge"
    assert (
        result.structured["routeDecision"]["escalationReason"]
        == "specialist_requires_supervisor_review"
    )


def test_research_result_always_escalates_to_supervisor(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.settings.agent_runtime_backend",
        "legacy",
    )
    events: list[dict] = []
    captured_user_message: list[str] = []
    specialist_call = AgentRuntimeToolCall(
        name="research",
        arguments={"task": "查证最新消息"},
        result={"ok": True, "summary": "只有初步结论"},
    )
    specialist_citation = AgentCitation(title="预执行来源", url="https://example.com/source")

    async def run_fast_path(**_kwargs):
        return None, {
            "specialistContent": "只有初步结论",
            "specialistToolCall": specialist_call,
            "specialistCitations": [specialist_citation],
            "specialistTokens": {"prompt": 2, "completion": 3, "total": 5},
            "escalationReason": "specialist_requires_supervisor_review",
        }

    class FakeRuntime:
        async def run(self, request, **_kwargs):
            captured_user_message.append(request.messages[-1].content)
            return AgentRuntimeRunResponse(
                content="审核后的完整结论",
                status="succeeded",
                model="test-model",
                tokens={"prompt": 7, "completion": 11, "total": 18},
                toolCalls=[
                    AgentRuntimeToolCall(
                        name="research",
                        result={"ok": True, "summary": "补充证据"},
                    )
                ],
                citations=[AgentCitation(title="补充来源", url="https://example.com/other")],
            )

    async def progress(event):
        events.append(event)

    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service._run_specialist_fast_path",
        run_fast_path,
    )
    monkeypatch.setattr(
        "app.services.workspace_agent.runtime_service.AgentRuntime",
        FakeRuntime,
    )

    result = asyncio.run(
        run_workspace_agent_runtime(
            workspace_id="workspace-1",
            conversation_id="conversation-1",
            system_prompt="system",
            history_messages=[],
            user_message="查证最新消息",
            routing_prompt="查证最新消息",
            max_steps=5,
            model_config=SimpleNamespace(model="test-model"),
            progress_callback=progress,
        )
    )

    assert "[research 子智能体预执行结果]" in captured_user_message[0]
    assert result.structured["routeDecision"]["escalatedFrom"] == "research"
    assert (
        result.structured["routeDecision"]["escalationReason"]
        == "specialist_requires_supervisor_review"
    )
    assert result.tool_calls[0] == specialist_call
    assert {citation.url for citation in result.citations} == {
        "https://example.com/source",
        "https://example.com/other",
    }
    assert result.tokens == {"prompt": 9, "completion": 14, "total": 23}
    assert any(event["type"] == "route_escalated" for event in events)
