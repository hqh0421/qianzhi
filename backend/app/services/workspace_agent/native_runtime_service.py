"""Native agent backend for the fixed workspace supervisor Profile."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.agent.abort import AbortSignal
from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.constraints import (
    resolve_constraint_profile,
    resolve_execution_strategy,
)
from app.core.agent.db_transaction import release_transaction_before_external_wait
from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.deferred_tools import DeferredToolMiddleware
from app.core.agent.framework.native_subagents import build_native_subagent_specs
from app.core.agent.framework.required_plan import RequiredPlanMiddleware
from app.core.agent.harness import create_native_agent
from app.core.agent.harness.middleware import (
    ContextMiddleware,
    PatchToolCallsMiddleware,
    SummarizationMiddleware,
)
from app.core.agent.harness.stack import build_harness_stack, describe_stack
from app.core.agent.harness.tokens import input_token_budget
from app.core.agent.model_policy import resolve_role_model
from app.core.agent.native_response import map_native_run_response
from app.core.agent.runtime import (
    _attach_bound_workspace_agents,
    _attach_integration_tools_to_workflow_subagent,
    _attach_workflow_tools_to_subagent,
)
from app.core.agent.tool_catalog import is_deferred_for_main_agent
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunResponse
from app.services.agent_event_store import PinnedRunCorrelation, PostgresAgentEventStore
from app.services.agent_native_runtime_resources import agent_native_runtime_resources
from app.services.workspace_agent.step_budget import MAX_WORKSPACE_AGENT_STEPS

logger = get_logger("service.workspace_agent.native")

_DIRECT_SUPERVISOR_TOOLS = ("search_tools", "load_tool_detail")

# HostModelBoundary 的步数护栏触发标识；父级命中时不再以异常炸掉 SSE 流，
# 而是返回带说明的终态回复（子代理级耗尽已由 native_subagents 降级为工具结果）。
_BUDGET_EXHAUSTED_MARK = "Agent model-call budget exhausted"


def _budget_exhausted_response(model: str) -> AgentRuntimeRunResponse:
    return AgentRuntimeRunResponse(
        content=(
            "本轮对话已达到步数上限，任务未能完成。已执行的部分可在上方查看；"
            "你可以缩小问题范围后重新提问，或继续本轮对话让我基于已有进展作答。"
        ),
        status="failed",
        model=model,
        tokens={"prompt": 0, "completion": 0, "total": 0},
        errors=[_BUDGET_EXHAUSTED_MARK],
    )


async def _restore_suspended_execution_mode(
    *,
    workspace_id: str | None,
    conversation_id: str | None,
    actor_user_id: str | None,
) -> str | None:
    """从挂起表读回挂起时的 execution_mode（thread_id 口径与 GraphRuntime._config 一致）。"""
    if not (workspace_id and conversation_id and actor_user_id):
        return None
    from app.core.agent.framework.host_tools import digest

    thread_id = digest(
        [
            "qianzhi-native-runtime-v1",
            "workspace_supervisor",
            workspace_id,
            conversation_id,
            actor_user_id,
        ]
    )
    store = getattr(agent_native_runtime_resources.persistence, "checkpointer", None)
    if store is None:
        return None
    try:
        stored = await store.load_latest(thread_id)
    except Exception:  # noqa: BLE001 —— 快照读失败回落 prompt 推导，不让恢复直接崩
        return None
    # 读快照而非挂起 payload：挂起可能发生在子代理里，payload 携带的是子代理
    # 的 mode；supervisor 自己挂起时的 mode 由 loop 写在本线程快照里。
    mode = ((stored.state if stored else {}) or {}).get("qianzhi_execution_mode")
    return str(mode) if mode else None


async def run_native_workspace_agent(
    *,
    workspace_id: str | None,
    conversation_id: str | None,
    actor_user_id: str | None,
    system_prompt: str,
    history_messages: list[AgentRuntimeMessage],
    user_message: str,
    max_steps: int,
    model_config: Any | None,
    session: AsyncSession | None,
    progress_callback,
    abort_signal: AbortSignal | None,
    approval_mode: str,
    approval_id: str | None,
    approval_decision: str | None,
    approved_tool_call_keys: set[str],
    approval_feedback: str | None,
    execution_strategy: str,
    pinned_run: PinnedRunCorrelation | None = None,
) -> AgentRuntimeRunResponse:
    """Build and execute one request-scoped Native supervisor without widening scope."""
    if not workspace_id or not conversation_id or not actor_user_id:
        raise PermissionError("Native workspace Agent requires workspace, conversation and actor")
    if model_config is None:
        raise ValueError("Native workspace Agent requires an explicit model configuration")
    # 审批恢复：整轮装配必须与挂起时同款（binding 含 execution_mode，恢复消息的
    # prompt 路由可能与挂起时不同——短句路由回 react）。恢复决策必须在
    # planning_tool_names / upfront_names / stack 计算之前落定，否则 definition
    # 的工具清单与 RequiredPlanMiddleware 的挂载会各说各话（工具三源校验 400）。
    # 19/FR-4 约束档位仲裁：autonomous 档（强模型）下计划类脚手架退役——
    # plan_and_execute 降级 react（收尾否决门/计划契约随之不适用）；围栏与地基
    # 任何档位永驻。恢复路径的档位仲裁已在 _restore_suspended_execution_mode
    # 之前由 settings 决定（档位是部署级配置，非 per-run 旋钮）。
    constraint_profile = resolve_constraint_profile(
        getattr(settings, "constraint_profile", "balanced")
    )
    execution_strategy = resolve_execution_strategy(
        execution_strategy,
        model_tier=str(getattr(model_config, "model", "") or ""),
        constraint_profile=constraint_profile,
    )
    if constraint_profile == "autonomous" and execution_strategy == "react":
        logger.info(
            "Constraint profile autonomous active: scaffold retirement applied "
            "(plan_and_execute -> react), fences/foundation unchanged"
        )
    if approval_id:
        restored_mode = await _restore_suspended_execution_mode(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            actor_user_id=actor_user_id,
        )
        if restored_mode is not None:
            logger.info(
                "Approval resume restores suspended execution mode: conversation=%s mode=%s",
                conversation_id, restored_mode,
            )
            execution_strategy = restored_mode
    supported_modes = [
        mode.strip() for mode in settings.agent_native_approval_modes.split(",") if mode.strip()
    ] or ["risk_only"]
    if approval_mode not in supported_modes:
        # 未实现的审批模式一律降级到配置声明的兜底模式（只会收紧权限，不会放大），
        # 避免首页切到「请求批准/完全权限」时整轮对话直接失败。
        logger.warning(
            "Native workspace Agent received approval_mode=%s; supported modes are %s - downgrading to %s",
            approval_mode, supported_modes, supported_modes[0],
        )
        approval_mode = supported_modes[0]
    if execution_strategy not in {"react", "plan_and_execute"}:
        raise ValueError("Native workspace Agent received an unsupported execution strategy")

    registry = await load_agent_tool_registry(
        session=session,
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
    )
    subagents = create_default_subagent_registry()
    if isinstance(session, AsyncSession):
        await _attach_bound_workspace_agents(session, workspace_id, subagents, registry)
    _attach_workflow_tools_to_subagent(registry, subagents)
    _attach_integration_tools_to_workflow_subagent(registry, subagents)

    child_tool_names = {name for definition in subagents.list() for name in definition.tools}
    deferred_main_tools = sorted(
        (
            tool
            for tool in registry.list()
            if tool.name not in child_tool_names
            and tool.name not in _DIRECT_SUPERVISOR_TOOLS
            and tool.exposed
            and is_deferred_for_main_agent(tool)
        ),
        key=lambda tool: tool.name,
    )

    specs = build_native_subagent_specs(subagents.list(), registry)
    direct_tools = []
    for name in _DIRECT_SUPERVISOR_TOOLS:
        tool = registry.get(name)
        if tool is None:
            raise ValueError(f"Native supervisor tool is not registered: {name}")
        direct_tools.append(tool)
    direct_tools.extend(deferred_main_tools)
    planning_tool_names = ("write_todos",) if execution_strategy == "plan_and_execute" else ()
    upfront_names = tuple(
        [spec.definition.name for spec in specs]
        + list(_DIRECT_SUPERVISOR_TOOLS)
        + list(planning_tool_names)
    )
    deferred_names = tuple(tool.name for tool in deferred_main_tools)
    tool_names = (*upfront_names, *deferred_names)
    # checkpoint 身份（binding）以 definition 为原料：预算是 run 级旋钮、随消息
    # 内容逐轮变化（resolve_workspace_agent_max_steps 按 intent 调档），烤进
    # definition 会让同一会话第二轮就撞 "host revision has changed"。因此
    # definition 只留天花板常量，每轮实际预算经 context.step_budget_override
    # 注入（_resolve_step_budget 单点收紧 min(天花板, 本轮值)）。
    definition = AgentDefinition(
        name="workspace_supervisor",
        system_prompt=system_prompt,
        tools=tool_names,
        max_steps=MAX_WORKSPACE_AGENT_STEPS,
        execution_mode=execution_strategy,
    )
    persistence = agent_native_runtime_resources.persistence
    from app.core.agent.environment_quota import RunResourceBudget, resolve_agent_environment_quota

    resource_budget = None
    quota = resolve_agent_environment_quota()
    if quota is not None:
        resource_budget = RunResourceBudget(quota=quota)
    # 唯一装配点：层顺序与内容都在 harness.stack 里定，调用点只声明「要哪些能力」。
    stack = build_harness_stack(
        hooks=(
            PatchToolCallsMiddleware(),
            ContextMiddleware(max_tool_chars=settings.agent_harness_tool_result_max_chars),
            SummarizationMiddleware(
                max_input_tokens=input_token_budget(
                    context_window=int(getattr(model_config, "context_window", 0) or 0),
                    max_output_tokens=int(getattr(model_config, "max_tokens", 0) or 0),
                    ratio=settings.agent_harness_compaction_ratio,
                )
            ),
        ),
        middleware=(
            *((RequiredPlanMiddleware(),) if execution_strategy == "plan_and_execute" else ()),
            DeferredToolMiddleware(upfront_names=upfront_names, deferred_names=deferred_names),
        ),
    )
    logger.info(
        "native harness stack conversation=%s layers=%s",
        conversation_id,
        " -> ".join(describe_stack(stack)),
    )
    # 14/ME-1 角色模型拆分：executor 类子代理用工作区 executor 角色模型
    # （快速模型低推理），supervisor 保持 main 模型——思考用聪明模型、执行用
    # 快速模型。未配置 executor 模型时全部继承 supervisor（零回归）。
    subagent_model_configs: dict[str, Any] = {}
    executor_resolved = await resolve_role_model(
        session, workspace_id, "executor", model_config
    )
    if not executor_resolved.inherited and executor_resolved.config is not None:
        subagent_model_configs = {
            spec.definition.name: executor_resolved.config for spec in specs
        }
        logger.info(
            "Executor role model applied to subagents: models=%s inherited=False",
            sorted(subagent_model_configs),
        )
    runtime = create_native_agent(
        definition,
        model_config=model_config,
        subagent_model_configs=subagent_model_configs or None,
        tools=direct_tools,
        subagents=specs,
        resource_budget=resource_budget,
        middleware=stack.middleware,
        hooks=stack.hooks,
        checkpointer=persistence.checkpointer,
        persistence=persistence,
        revision="workspace-supervisor-native-v5",
    )
    if progress_callback is not None and (subagent_model_configs or executor_resolved.inherited is False):
        result_cb = progress_callback({
            "type": "agent_model_policy_resolved",
            "roles": {
                "main": {"model": getattr(model_config, "model", ""), "inherited": False},
                "executor": {
                    "model": getattr(executor_resolved.config, "model", ""),
                    "inherited": executor_resolved.inherited,
                },
            },
        })
        import inspect as _inspect

        if _inspect.isawaitable(result_cb):
            await result_cb
    await release_transaction_before_external_wait(session)
    context = AgentExecutionContext(
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        actor_user_id=actor_user_id,
        session_factory=session_factory.create_session,
        model_config=model_config,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
        event_store=PostgresAgentEventStore(session_factory.create_session, pinned_run=pinned_run),
        # 本轮实际预算（definition 只持天花板，见上方 definition 处的说明）。
        step_budget_override=max_steps,
    )
    if approval_id:
        if approval_decision is None:
            raise ValueError("Native approval resume requires an explicit decision")
        try:
            result = await runtime.resume_public(
                approval_id=approval_id,
                decision=approval_decision,
                approval_keys=approved_tool_call_keys,
                feedback=approval_feedback,
                context=context,
            )
        except RuntimeError as exc:
            if _BUDGET_EXHAUSTED_MARK not in str(exc):
                raise
            logger.warning(
                "Native workspace agent budget exhausted on approval resume: conversation=%s", conversation_id
            )
            return _budget_exhausted_response(model=model_config.model)
    else:
        try:
            result = await runtime.run(
                [
                    *[message.model_dump(mode="json") for message in history_messages],
                    {"role": "user", "content": user_message},
                ],
                context=context,
            )
        except RuntimeError as exc:
            if _BUDGET_EXHAUSTED_MARK not in str(exc):
                raise
            logger.warning("Native workspace agent budget exhausted: conversation=%s", conversation_id)
            return _budget_exhausted_response(model=model_config.model)
    await _record_plan_from_state(
        result,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        actor_user_id=actor_user_id,
    )
    return map_native_run_response(result, model=model_config.model)


async def _record_plan_from_state(
    result,
    *,
    workspace_id: str | None,
    conversation_id: str | None,
    actor_user_id: str | None,
) -> None:
    """计划一等数据结构接线（AgentOS 阶段一，v3.0）：生成态落行。

    run/resume 收尾把 state.todos（write_todos 契约）持久化为一等计划行
    （draft 版本化全保留）——审计视图与计划最小面因此由真实运行驱动。
    失败只记日志不阻断主链（计划持久化是旁路增强，不是会话正确性依赖）。
    """
    try:
        if not workspace_id:
            return
        values = getattr(result, "values", None) or {}
        todos = values.get("todos") or []
        if not isinstance(todos, list) or not todos:
            return
        from app.services.agent_plan_service import record_plan

        await record_plan(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            thread_id=getattr(result, "thread_id", None),
            source_run_id=getattr(result, "run_id", None),
            steps=todos,
            actor_user_id=actor_user_id,
        )
    except Exception:
        logger.exception("Plan recording failed (non-blocking): conversation=%s", conversation_id)
