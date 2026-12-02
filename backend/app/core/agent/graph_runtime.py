"""Native agent graph execution with tenant-bound checkpoint and tool entry points."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass, replace
from typing import Any
from uuid import uuid4
from weakref import WeakValueDictionary

from app.core.agent.abort import AbortError
from app.core.agent.engine import (
    AIMessage,
    LoopRequest,
    Middleware,
    ModelOutcome,
    SuspendApproval,
    SystemMessage,
    build_agent_loop,
)
from app.core.agent.framework.contracts import AgentExecutionContext
from app.core.agent.framework.host_tools import HostInvocation, digest, get_host, host_invocation
from app.core.agent.harness.budget import (
    budget_exhausted_notice,
    classify_task,
    plan_step_budget,
    wrap_up_nudge,
)
from app.core.agent.prompts.quality import prompt_attribution
from app.core.agent.usage import cache_hit_rate, sum_usage

# Same-process exclusion also covers separately constructed Harness objects sharing a saver.
_thread_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class HostModelBoundary(Middleware):
    """模型调用的唯一入口：预算判定、软限提示、硬限优雅收尾。

    三条纪律：
    - 预算按单次运行计（`run_model_calls`），不按 checkpoint 累计值——否则长会话
      在第 N 轮被永久卡死；
    - 软限只在消息末尾追加一条提示，绝不改写 system 开头：前缀缓存按字节匹配，
      动开头会让整个会话的缓存全部失效；
    - 硬限不抛异常。抛异常会带走整个 run 的消息历史与已完成的工具结果，调用方
      拿到的是一个异常而不是「做了一半的答案」。这里返回一条无 tool_calls 的
      AIMessage，循环按「模型主动结束」收尾，state 完整保留。
    """

    name = "host_model_boundary"

    async def awrap_model_call(self, request: LoopRequest, handler):
        host = get_host()
        if host.persistence_lease is not None:
            await host.persistence_lease.check_owned()
        budget = _resolve_step_budget(host)
        progress = budget.at(host.run_model_calls)
        if progress.exhausted:
            host.stop_reason = "budget_exhausted"
            await host.emit(
                "model",
                "completed",
                "succeeded",
                detail={
                    "attempt": host.run_model_calls,
                    "stop_reason": "budget_exhausted",
                    "budget": budget.total,
                },
            )
            return ModelOutcome(message=AIMessage(content=budget_exhausted_notice(progress)))
        if progress.should_wrap_up and not host.budget_nudged:
            host.budget_nudged = True
            request = request.override(
                messages=[*request.messages, SystemMessage(wrap_up_nudge(progress))]
            )
            await host.emit(
                "model",
                "started",
                "running",
                detail={"soft_limit": True, "remaining": progress.remaining},
            )
        host.model_calls += 1
        host.run_model_calls += 1
        await host.emit("model", "started", "running", detail={"attempt": host.run_model_calls})
        try:
            result = await handler(request)
        except BaseException as exc:
            status = "aborted" if isinstance(exc, (asyncio.CancelledError, AbortError)) else "failed"
            await host.emit("model", "completed", status, detail={"attempt": host.run_model_calls})
            raise
        message = result.message if isinstance(result, ModelOutcome) else result
        # 轮次定性随完成事件出站：本回合是否带工具调用，决定 SSE 桥接是否把
        # 该轮流式文本从回复正文降级进思考区（工具轮的叙述不是给用户的答案）。
        await host.emit(
            "model",
            "completed",
            "succeeded",
            detail={
                "attempt": host.run_model_calls,
                "tool_calls": [
                    str(call.get("name") or "")
                    for call in (getattr(message, "tool_calls", None) or ())
                    if isinstance(call, dict)
                ],
            },
        )
        return ModelOutcome(message=message, state={"qianzhi_model_calls": host.model_calls})


def _cache_detail(state: dict) -> dict:
    """本次运行的缓存命中情况，随 run 完成事件上报。

    三种状态必须可区分，任意两种混在一起都会让成本排查走进歧路：

    - **没有输入 token**：返回空 dict。真的没调用模型，与「命中率低」无关；
    - **有输入但供应商没回缓存字段**：``cache_usage_reported=False`` 且
      ``cache_hit_rate=None``。这是「算不出」，不是「0 命中」；
    - **有输入且有上报**：给真实比值，0.0 就是真的全没命中，需要排查前缀污染。

    此前第二种情况被压成 0.0，与第三种无法区分；而小米 mimo 这类不回缓存字段的
    供应商恰恰属于第二种（灰度 2026-11-12 实测）。
    """
    totals = sum_usage(state.get("messages") or [])
    if totals["prompt"] <= 0:
        return {}
    reported = totals["cached_reported"] > 0
    return {
        "cache_read_tokens": totals["cached"],
        "cache_hit_rate": cache_hit_rate(totals) if reported else None,
        "cache_usage_reported": reported,
    }


def _resolve_step_budget(host):
    """按定义的工具集推导任务形状与预算，同一运行内只算一次。

    委派方可经 ``context.step_budget_override`` 传入预测步数，但只能收紧：
    先钳到 ≥1，再与 definition.max_steps 取 min——预算放大永远不在这里发生。
    """
    if host.step_budget is None:
        max_steps = host.definition.max_steps
        override = host.context.step_budget_override
        if override is not None:
            max_steps = min(max_steps, max(1, int(override)))
        host.step_budget = plan_step_budget(
            task_class=classify_task(host.definition.tools, has_tools=bool(host.definition.tools)),
            max_steps=max_steps,
        )
    return host.step_budget


@dataclass(frozen=True)
class GraphRunResult:
    status: str
    state: dict
    interrupts: tuple
    events: tuple = ()
    run_id: str = ""
    thread_id: str = ""
    # 机读结束原因。status 仍是 succeeded（做过的活有效），但调用方据此知道
    # 任务没跑完——子代理要靠它决定是否让父代理续传。
    stop_reason: str = ""

    @property
    def content(self):
        messages = self.state.get("messages", [])
        return messages[-1].content if messages else ""


class GraphRuntime:
    def __init__(
        self,
        definition,
        model,
        tools,
        *,
        checkpointer,
        middleware,
        revision,
        tool_fingerprint,
        hooks=(),
        persistence=None,
        resource_budget=None,
        delegates: dict[str, "GraphRuntime"] | None = None,
    ):
        self.definition = definition
        self.persistence = persistence
        self.resource_budget = resource_budget
        # 19/FR-5 子代理级时间旅行：name → child GraphRuntime（Actor 监督树引用）。
        self.delegates = dict(delegates or {})
        self.binding = digest({"definition": definition.model_dump(), "revision": revision, "tools": tool_fingerprint})
        self._store = checkpointer
        self._loop = build_agent_loop(
            model=model,
            tools=tools,
            system_prompt=definition.system_prompt or None,
            middleware=[*middleware, HostModelBoundary()],
            hooks=hooks,
            checkpointer=checkpointer,
            execution_mode=definition.execution_mode,
        )

    def _usage_detail(self) -> dict:
        # Consumption counts and limits only; no tool payloads or credentials.
        if self.resource_budget is None:
            return {}
        return {"environment": self.resource_budget.usage()}

    def _config(self, context):
        if not isinstance(context, AgentExecutionContext) or not all(
            (
                context.workspace_id,
                context.conversation_id,
                context.actor_user_id,
            )
        ):
            raise PermissionError("Authenticated workspace, conversation and actor are required")
        thread_id = digest(
            [
                "qianzhi-native-runtime-v1",
                self.definition.name,
                context.workspace_id,
                context.thread_scope_id or context.conversation_id,
                context.actor_user_id,
            ]
        )
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": self.definition.max_steps * 8 + 20}

    def _validate_snapshot(self, snapshot):
        if snapshot.values and snapshot.values.get("qianzhi_binding") != self.binding:
            # 排障签名：execution_mode + 系统提示长度 + 工具清单，足够定位三源漂移项
            # （曾由 18/FR-3 审批恢复实测暴露：恢复路由回 react 而挂起在 plan）。
            import logging as _logging

            _logging.getLogger(__name__).warning(
                "binding mismatch: stored=%s current=%s | mode=%s sys_len=%d tools=%s",
                str(snapshot.values.get("qianzhi_binding"))[:16],
                str(self.binding)[:16],
                self.definition.execution_mode,
                len(self.definition.system_prompt or ""),
                list(self.definition.tools),
            )
            raise PermissionError("Checkpoint Agent definition or host revision has changed")

    async def _load_state_view(self, thread_id: str):
        """读取会话状态视图：values + 待执行节点 + 未决定审批。

        ``__interrupt__`` 键只存在于返回视图（供 ``state.get("__interrupt__")``
        的消费方），不持久化——挂起状态的事实源是挂起表。
        """
        from types import SimpleNamespace

        stored = await self._store.load_latest(thread_id)
        pending_payloads = await self._store.load_pending_approvals(thread_id)
        suspended = tuple(SuspendApproval(payload) for payload in pending_payloads.values())
        values = dict(stored.state) if stored else {}
        if suspended:
            values = {**values, "__interrupt__": suspended}
        nexts = (stored.next_step,) if stored and stored.next_step else ()
        return SimpleNamespace(values=values, next=nexts, interrupts=suspended)

    async def run(self, messages, *, context: AgentExecutionContext):
        return await self._invoke(messages, context=context, decisions=None)

    async def resume(self, decisions: dict[str, str | dict], *, context: AgentExecutionContext):
        """Authenticated host chooses approve/reject per pending interrupt ID."""
        return await self._invoke(None, context=context, decisions=decisions)

    async def resume_public(
        self,
        *,
        approval_id: str,
        decision: str,
        context: AgentExecutionContext,
        approval_keys: set[str] | None = None,
        feedback: str | None = None,
    ):
        """Translate the existing public approval contract to Native interrupts."""
        config = self._config(context)
        expected_id = f"native:{config['configurable']['thread_id']}"
        if approval_id != expected_id:
            raise PermissionError("Approval does not belong to this authenticated Agent thread")
        if decision not in {"approve", "reject"}:
            raise ValueError("Native approval decision must be approve or reject")
        snapshot = await self._load_state_view(config["configurable"]["thread_id"])
        self._validate_snapshot(snapshot)
        pending = {item.id: item for item in snapshot.interrupts}
        if not pending:
            raise ValueError("Native Agent has no pending approvals")
        current_keys = {
            str(item.value.get("approval_key") or "")
            for item in pending.values()
            if isinstance(item.value, dict) and item.value.get("kind") == "qianzhi_tool_approval"
        }
        if len(current_keys) != len(pending) or "" in current_keys:
            raise ValueError("Native Agent contains unsupported pending interrupts")
        if decision == "approve" and set(approval_keys or ()) != current_keys:
            raise PermissionError("Approved tool keys no longer match pending Native calls")
        decisions = {
            interrupt_id: {"decision": decision, "feedback": feedback or ""} for interrupt_id in pending
        }
        return await self.resume(decisions, context=context)

    async def retry(self, *, context: AgentExecutionContext):
        """Resume a failed graph task; completed tool nodes use the saved state."""
        return await self._invoke(None, context=context, decisions=None, retry=True)

    def _delegate_thread_id(self, *, name: str, call_id: str, task: str, context: AgentExecutionContext) -> str:
        """重建子代理委派线程 id（口径与 adapt_native_subagent 的 child_context 同构）。"""
        from app.core.agent.framework.host_tools import digest

        return digest(
            [
                "qianzhi-native-subagent-v1",
                self._config(context)["configurable"]["thread_id"],
                call_id,
                name,
                task,
            ]
        )

    async def list_delegates(self, *, context: AgentExecutionContext) -> list[dict]:
        """枚举本线程的历史委派（19/FR-5 子代理级时间旅行的定位入口）。

        扫 supervisor 消息历史里的委派 tool_calls（子代理名在 definition.tools
        且是 delegates 成员），反推 child thread_id 与任务文本——审计/复诊场景
        由此选择要回放的委派。
        """
        config = self._config(context)
        thread_id = config["configurable"]["thread_id"]
        stored = await self._store.load_latest(thread_id)
        if stored is None:
            return []
        out: list[dict] = []
        for message in (stored.state or {}).get("messages") or []:
            for call in getattr(message, "tool_calls", None) or []:
                name = str(call.get("name") or "")
                child = self.delegates.get(name)
                if child is None:
                    continue
                task = str((call.get("args") or {}).get("task") or "")
                out.append({
                    "call_id": str(call.get("id") or ""),
                    "subagent": name,
                    "task": task,
                    "thread_scope_id": self._delegate_thread_id(
                        name=name, call_id=str(call.get("id") or ""), task=task, context=context
                    ),
                })
        return out

    async def replay_delegate(
        self, *, name: str, call_id: str, task: str, context: AgentExecutionContext
    ) -> Any:
        """子代理级时间旅行：从指定委派 child 线程的最新时点重跑执行。

        副作用由幂等账本把守（子代理与主代理共用 durable 语义）；
        checkpoint 不存在时显式报错带指引。
        """
        child = self.delegates.get(name)
        if child is None:
            raise ValueError(f"Unknown delegate subagent: {name!r}")
        scope_thread_id = self._delegate_thread_id(
            name=name, call_id=call_id, task=task, context=context
        )
        return await self._replay_child_latest(child, scope_thread_id, context)

    async def _replay_child_latest(
        self, child, scope_thread_id: str, context: AgentExecutionContext
    ) -> Any:
        """子代理回放：按 scope 线程 id 定位 child runtime 的最新快照并重跑。

        ``scope_thread_id`` 是 adapt_native_subagent 派生的 thread_scope_id；
        child runtime 的最终 thread_id 由其自身 ``_config`` 再 digest 一层。
        """

        child_context = replace(
            context,
            thread_scope_id=scope_thread_id,
            conversation_id=scope_thread_id,
        )
        child_config = child._config(child_context)
        child_thread_id = child_config["configurable"]["thread_id"]
        # builder 构造时 child 与 supervisor 共用同一 checkpointer——委派快照在
        # supervisor 的 store 里（child._store 在测试注入独立 store 的场景下为空）。
        stored = await self._store.load_latest(child_thread_id)
        if stored is None:
            raise ValueError(
                f"Delegate snapshot not found: subagent thread={child_thread_id[:16]}… "
                "该委派可能发生在当前 store 之外或快照已被清理。"
            )
        # 子代理回放的执行环境：child 自己的 HostInvocation（委派工具执行需要
        # 认证上下文，与 adapt_native_subagent 的 child_context 同构）。
        from app.core.agent.framework.host_tools import HostInvocation, host_invocation

        host = HostInvocation(
            child_context,
            child.definition,
            child.binding,
            child_thread_id,
            model_calls=0,
            run_id=uuid4().hex,
        )
        token = host_invocation.set(host)
        try:
            return await child._loop.ainvoke(
                {"qianzhi_replay_from": stored.checkpoint_id}, child_config, abort_signal=None
            )
        finally:
            host_invocation.reset(token)

    async def replay_from(self, checkpoint_id: str, *, context: AgentExecutionContext):
        """时间旅行回放（19/FR-5）：从指定快照重跑，副作用由幂等账本把守。

        LangGraph time-travel 的自研对齐形态：审计/复诊场景下从任意历史
        checkpoint 重放后续执行；已执行的调用命中账本既有结果，不重复产生
        外部效果。
        """
        if not checkpoint_id:
            raise ValueError("Replay requires a checkpoint_id (see GraphRuntime.history())")
        return await self._invoke(
            None, context=context, decisions=None, replay_from=checkpoint_id
        )

    async def current_result(self, *, context: AgentExecutionContext) -> GraphRunResult | None:
        """Read an authenticated child result so a parent tool replay stays idempotent."""
        config = self._config(context)
        snapshot = await self._load_state_view(config["configurable"]["thread_id"])
        self._validate_snapshot(snapshot)
        if not snapshot.values:
            return None
        interruptions = tuple(snapshot.interrupts)
        status = "waiting_approval" if interruptions else ("failed" if snapshot.next else "succeeded")
        return GraphRunResult(status, snapshot.values, interruptions, thread_id=config["configurable"]["thread_id"])

    async def _clear_dead_execution(self, thread_id: str) -> None:
        """清空中途死亡运行遗留的半程状态（快照与待审批行）。

        信任值注入与防伪造护栏不受影响；等待审批的线程不得调用本方法。
        """
        await self._store.delete_thread(thread_id)

    async def _invoke(self, messages, *, context, decisions, retry=False, replay_from: str | None = None):
        config = self._config(context)
        if self.persistence is not None and context.session is not None:
            raise ValueError("Durable tool executors must own their commit boundary; a shared session is unsupported")
        thread_id = config["configurable"]["thread_id"]
        lock = _thread_locks.setdefault(thread_id, asyncio.Lock())
        async with lock, AsyncExitStack() as resources:
            lease = (
                await resources.enter_async_context(
                    self.persistence.admitted_lease(
                        thread_id,
                        tenant_id=context.workspace_id,
                        abort_signal=context.abort_signal,
                    )
                )
                if self.persistence
                else None
            )
            state_view = await self._load_state_view(thread_id)
            pending = {item.id: item for item in state_view.interrupts}
            if replay_from:
                # 时间旅行回放（19/FR-5）：不做死亡清理（回放对象是历史时点而非
                # 当前状态），binding 照常校验；value 进循环由其按 checkpoint_id 取快照。
                self._validate_snapshot(state_view)
                value = {"qianzhi_replay_from": replay_from}
            elif retry:
                self._validate_snapshot(state_view)
                if pending or not state_view.next:
                    raise ValueError("Retry requires a failed task without pending approvals")
                value = None
            elif decisions is None:
                if state_view.next and not pending:
                    # 上一次运行中途死亡（异常/取消/断连）会留下半程执行状态；对新消息
                    # 自动清理陈旧图状态并按新消息全新开始，而不是让会话永久卡死。等待
                    # 审批的线程（有 pending interrupt）不在此列，仍要求先走审批恢复。
                    # 能走到这里说明没有其他活跃运行（租约已在本方法入口排队获取）。
                    # binding 校验必须在清理**之后**：死亡快照的旧 binding 不应挡住
                    # 新消息的全新开始（definition 逐轮合法变化会让旧校验先炸）。
                    await self._clear_dead_execution(thread_id)
                    state_view = await self._load_state_view(thread_id)
                    pending = {item.id: item for item in state_view.interrupts}
                self._validate_snapshot(state_view)
                if state_view.next:
                    raise ValueError("该会话存在等待审批的未完成执行：请先处理上方审批卡片，或新建会话")
                value = {"messages": messages, "qianzhi_binding": self.binding}
                if self.definition.execution_mode == "plan_and_execute":
                    value.update(
                        {
                            "todos": [],
                            "qianzhi_plan_replans": 0,
                            "qianzhi_plan_start_message_index": len(
                                state_view.values.get("messages", [])
                            ),
                        }
                    )
            else:
                self._validate_snapshot(state_view)
                if not pending or set(decisions) != set(pending):
                    raise ValueError("Decisions must match all current pending interrupt IDs")
                payload = {}
                for key, raw_decision in decisions.items():
                    item = pending[key].value
                    if isinstance(raw_decision, dict):
                        decision = str(raw_decision.get("decision") or "")
                        feedback = str(raw_decision.get("feedback") or "")
                    else:
                        decision = raw_decision
                        feedback = ""
                    if decision not in ("approve", "reject") or item.get("kind") != "qianzhi_tool_approval":
                        raise ValueError("Only approve/reject of Harness tool approvals is supported")
                    payload[key] = {
                        "decision": decision,
                        "approval_key": item["approval_key"],
                        "feedback": feedback,
                    }
                value = {"qianzhi_resume_decisions": payload}
            host = HostInvocation(
                context,
                self.definition,
                self.binding,
                thread_id,
                model_calls=state_view.values.get("qianzhi_model_calls", 0),
                persistence_lease=lease,
                run_id=uuid4().hex,
            )
            token = host_invocation.set(host)
            # 19/FR-6：token 流式 sink——把 progress_callback 作为文本增量出口
            #（不经事件落库，delta 不进 agent_events；SSE 端点按事件通道消费）。
            # 作用域限本轮 run/resume；astream 只在无工具绑定轮启用（loop 判定）。
            stream_token = None
            reasoning_token = None
            progress_callback = context.progress_callback
            if progress_callback is not None:
                from app.core.agent.engine.streaming import set_reasoning_sink, set_stream_sink

                def _stream_sink(text: str):
                    return progress_callback({
                        "type": "model",
                        "phase": "streaming",
                        "status": "running",
                        "run_id": host.run_id,
                        "name": self.definition.name,
                        "detail": {"delta": text},
                    })

                def _reasoning_sink(text: str):
                    # 模型思考（reasoning_content）走独立通道进思考区，
                    # 与正文 sink 分流——合并会让推理原话流进答案。
                    return progress_callback({
                        "type": "model",
                        "phase": "reasoning",
                        "status": "running",
                        "run_id": host.run_id,
                        "name": self.definition.name,
                        "detail": {"delta": text},
                    })

                stream_token = set_stream_sink(_stream_sink)
                reasoning_token = set_reasoning_sink(_reasoning_sink)
            try:
                remaining_seconds = getattr(context.abort_signal, "remaining_seconds", None)
                await host.emit(
                    "run",
                    "started",
                    "running",
                    name=self.definition.name,
                    detail={
                        "prompt": prompt_attribution(self.definition.system_prompt),
                        "deadline_ms": (
                            max(0, int(remaining_seconds * 1000))
                            if remaining_seconds is not None
                            else None
                        ),
                    },
                )
                try:
                    host.check_cancelled()
                    state = await self._execute(value, config, context.abort_signal)
                    if lease is not None:
                        await lease.check_owned()
                except AbortError:
                    await host.emit(
                        "run",
                        "completed",
                        "aborted",
                        name=self.definition.name,
                        detail={"reason": getattr(context.abort_signal, "reason", "") or "cancelled"},
                    )
                    aborted_view = await self._load_state_view(thread_id)
                    return GraphRunResult(
                        "aborted",
                        aborted_view.values or {},
                        tuple(aborted_view.interrupts),
                        tuple(host.events),
                        run_id=host.run_id,
                        thread_id=thread_id,
                    )
                except BaseException as exc:
                    status = "aborted" if isinstance(exc, asyncio.CancelledError) else "failed"
                    # 细分错误码出站（18/FR-5 软肋①收口）：SnapshotWriteUnavailableError
                    # 等带 kind 属性的失败在 failed 事件 detail 里标注，运维可
                    # 区分「DB 暂时不可用（重试/接管可续）」与「数据错误」。
                    detail = self._usage_detail()
                    error_kind = getattr(exc, "kind", None)
                    if isinstance(error_kind, str) and error_kind:
                        detail = {**detail, "error_kind": error_kind}
                    await host.emit(
                        "run", "completed", status, name=self.definition.name, detail=detail
                    )
                    raise
                interruptions = tuple(state.get("__interrupt__", ()))
                status = "waiting_approval" if interruptions else "succeeded"
                await host.emit(
                    "run",
                    "completed",
                    status,
                    name=self.definition.name,
                    detail={**self._usage_detail(), **_cache_detail(state)},
                )
            finally:
                if stream_token is not None or reasoning_token is not None:
                    from app.core.agent.engine.streaming import reset_reasoning_sink, reset_stream_sink

                    if stream_token is not None:
                        reset_stream_sink(stream_token)
                    if reasoning_token is not None:
                        reset_reasoning_sink(reasoning_token)
                host_invocation.reset(token)
            return GraphRunResult(
                status,
                state,
                interruptions,
                tuple(host.events),
                run_id=host.run_id,
                thread_id=thread_id,
                stop_reason=host.stop_reason,
            )

    async def _execute(self, value, config, abort_signal):
        # ``qianzhi_resume_decisions`` 必须原样进循环：``ainvoke`` 以 value 里这个键
        # 区分「全新运行」与「审批恢复重放」。曾在这里把键剥掉，无取消信号的恢复
        # 会被当成全新运行重新规划、二次挂起（2026-11-17 deferred_tools 守卫实测
        # 暴露）；下方带取消信号的分支本来就会把键带上，两条路径行为一致。
        if abort_signal is None:
            return await self._loop.ainvoke(value, config, abort_signal=None)
        replay_value = dict(value or {})
        invocation = asyncio.create_task(
            self._loop.ainvoke(replay_value, config, abort_signal=abort_signal)
        )
        cancellation = asyncio.create_task(abort_signal.wait())
        try:
            await asyncio.wait((invocation, cancellation), return_when=asyncio.FIRST_COMPLETED)
            if cancellation.done() and abort_signal.is_aborted:
                raise AbortError(
                    reason=getattr(abort_signal, "reason", "") or "cancelled",
                    context="native_graph",
                )
            return await invocation
        finally:
            invocation.cancel()
            cancellation.cancel()
            await asyncio.gather(invocation, cancellation, return_exceptions=True)

    async def history(self, *, context: AgentExecutionContext):
        from types import SimpleNamespace

        config = self._config(context)
        thread_id = config["configurable"]["thread_id"]
        view = await self._load_state_view(thread_id)
        self._validate_snapshot(view)
        snapshots = await self._store.list_snapshots(thread_id)
        return [
            SimpleNamespace(
                values=stored.state,
                next=(stored.next_step,) if stored.next_step else (),
                # 自有快照的可寻址 id 与步号（对齐上游历史视图的 checkpoint_id 消费面）。
                checkpoint_id=stored.checkpoint_id,
                step=stored.step,
            )
            for stored in snapshots
        ]

    async def uncertain_tools(self, *, context: AgentExecutionContext):
        return await self._ledger_action(context, None)

    async def reconcile_tool(self, execution_key, *, context, evidence, result=None, confirmed_no_effect=False):
        """Trusted host supplies external evidence; this is never an automatic retry policy."""
        return await self._ledger_action(
            context, execution_key, evidence=evidence, result=result, confirmed_no_effect=confirmed_no_effect
        )

    async def _ledger_action(self, context, execution_key, **resolution):
        if self.persistence is None:
            raise ValueError("This Agent has no durable execution ledger")
        config = self._config(context)
        async with self.persistence.lease(config["configurable"]["thread_id"]) as lease:
            # Phase 5 后快照事实源是自有 store；这里曾残留上游 aget_state 调用，
            # 使整个对账入口（uncertain_tools/reconcile）直接 AttributeError。
            view = await self._load_state_view(config["configurable"]["thread_id"])
            if not view.values:
                raise ValueError("Reconciliation requires an existing bound Agent checkpoint")
            self._validate_snapshot(view)
            if execution_key is None:
                return await lease.uncertain_tools()
            return await lease.reconcile(execution_key, actor=context.actor_user_id, **resolution)
