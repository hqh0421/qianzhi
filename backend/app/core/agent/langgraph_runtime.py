"""Native LangGraph execution with tenant-bound checkpoint and tool entry points."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
from uuid import uuid4
from weakref import WeakValueDictionary

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ExtendedModelResponse
from langgraph.types import Command

from app.core.agent.abort import AbortError
from app.core.agent.framework.contracts import AgentExecutionContext
from app.core.agent.framework.langchain_tools import HostInvocation, digest, get_host, host_invocation
from app.core.agent.prompts.quality import prompt_attribution

# Same-process exclusion also covers separately constructed Harness objects sharing a saver.
_thread_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class BoundAgentState(AgentState):
    qianzhi_binding: str
    qianzhi_model_calls: int


class HostModelBoundary(AgentMiddleware):
    async def awrap_model_call(self, request, handler):
        host = get_host()
        if host.persistence_lease is not None:
            await host.persistence_lease.check_owned()
        if host.model_calls >= host.definition.max_steps:
            raise RuntimeError("Agent model-call budget exhausted")
        host.model_calls += 1
        await host.emit("model", "started", "running", detail={"attempt": host.model_calls})
        try:
            result = await handler(request)
        except BaseException as exc:
            status = "aborted" if isinstance(exc, (asyncio.CancelledError, AbortError)) else "failed"
            await host.emit("model", "completed", status, detail={"attempt": host.model_calls})
            raise
        await host.emit("model", "completed", "succeeded", detail={"attempt": host.model_calls})
        return ExtendedModelResponse(
            model_response=result,
            command=Command(update={"qianzhi_model_calls": host.model_calls}),
        )


@dataclass(frozen=True)
class GraphRunResult:
    status: str
    state: dict
    interrupts: tuple
    events: tuple = ()
    run_id: str = ""
    thread_id: str = ""

    @property
    def content(self):
        messages = self.state.get("messages", [])
        return messages[-1].content if messages else ""


class LangGraphRuntime:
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
        persistence=None,
        resource_budget=None,
    ):
        self.definition = definition
        self.persistence = persistence
        self.resource_budget = resource_budget
        self.binding = digest({"definition": definition.model_dump(), "revision": revision, "tools": tool_fingerprint})
        self._graph = create_agent(
            model=model,
            tools=tools,
            system_prompt=definition.system_prompt or None,
            middleware=[*middleware, HostModelBoundary()],
            state_schema=BoundAgentState,
            checkpointer=checkpointer,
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
                "qianzhi-langgraph-v1",
                self.definition.name,
                context.workspace_id,
                context.thread_scope_id or context.conversation_id,
                context.actor_user_id,
            ]
        )
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": self.definition.max_steps * 8 + 20}

    def _validate_snapshot(self, snapshot):
        if snapshot.values and snapshot.values.get("qianzhi_binding") != self.binding:
            raise PermissionError("Checkpoint Agent definition or host revision has changed")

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
        snapshot = await self._graph.aget_state(config)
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

    async def current_result(self, *, context: AgentExecutionContext) -> GraphRunResult | None:
        """Read an authenticated child result so a parent tool replay stays idempotent."""
        config = self._config(context)
        snapshot = await self._graph.aget_state(config)
        self._validate_snapshot(snapshot)
        if not snapshot.values:
            return None
        interruptions = tuple(snapshot.interrupts)
        status = "waiting_approval" if interruptions else ("failed" if snapshot.next else "succeeded")
        return GraphRunResult(status, snapshot.values, interruptions, thread_id=config["configurable"]["thread_id"])

    async def _clear_dead_execution(self, thread_id: str) -> None:
        """清空中途死亡运行遗留的半程图状态（checkpoint/writes/blobs）。

        信任值注入与防伪造护栏不受影响；等待审批的线程不得调用本方法。
        """
        await self.persistence.checkpointer.adelete_thread(thread_id)

    async def _invoke(self, messages, *, context, decisions, retry=False):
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
            snapshot = await self._graph.aget_state(config)
            self._validate_snapshot(snapshot)
            pending = {item.id: item for item in snapshot.interrupts}
            if retry:
                if pending or not snapshot.next:
                    raise ValueError("Retry requires a failed task without pending approvals")
                value = None
            elif decisions is None:
                if snapshot.next and not pending:
                    # 上一次运行中途死亡（异常/取消/断连）会留下半程执行状态；对新消息
                    # 自动清理陈旧图状态并按新消息全新开始，而不是让会话永久卡死。等待
                    # 审批的线程（有 pending interrupt）不在此列，仍要求先走审批恢复。
                    # 能走到这里说明没有其他活跃运行（租约已在本方法入口排队获取）。
                    await self._clear_dead_execution(thread_id)
                    snapshot = await self._graph.aget_state(config)
                if snapshot.next:
                    raise ValueError("该会话存在等待审批的未完成执行：请先处理上方审批卡片，或新建会话")
                value = {"messages": messages, "qianzhi_binding": self.binding}
                if self.definition.execution_mode == "plan_and_execute":
                    value.update(
                        {
                            "todos": [],
                            "qianzhi_plan_replans": 0,
                            "qianzhi_plan_start_message_index": len(
                                snapshot.values.get("messages", [])
                            ),
                        }
                    )
            else:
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
                value = Command(resume=payload)
            host = HostInvocation(
                context,
                self.definition,
                self.binding,
                thread_id,
                model_calls=snapshot.values.get("qianzhi_model_calls", 0),
                persistence_lease=lease,
                run_id=uuid4().hex,
            )
            token = host_invocation.set(host)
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
                    aborted_snapshot = await self._graph.aget_state(config)
                    return GraphRunResult(
                        "aborted",
                        aborted_snapshot.values or {},
                        tuple(aborted_snapshot.interrupts),
                        tuple(host.events),
                        run_id=host.run_id,
                        thread_id=thread_id,
                    )
                except BaseException as exc:
                    status = "aborted" if isinstance(exc, asyncio.CancelledError) else "failed"
                    await host.emit(
                        "run", "completed", status, name=self.definition.name, detail=self._usage_detail()
                    )
                    raise
                interruptions = tuple(state.get("__interrupt__", ()))
                status = "waiting_approval" if interruptions else "succeeded"
                await host.emit(
                    "run", "completed", status, name=self.definition.name, detail=self._usage_detail()
                )
            finally:
                host_invocation.reset(token)
            return GraphRunResult(
                status,
                state,
                interruptions,
                tuple(host.events),
                run_id=host.run_id,
                thread_id=thread_id,
            )

    async def _execute(self, value, config, abort_signal):
        if abort_signal is None:
            return await self._graph.ainvoke(value, config, durability="sync")
        invocation = asyncio.create_task(self._graph.ainvoke(value, config, durability="sync"))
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
        config = self._config(context)
        snapshot = await self._graph.aget_state(config)
        self._validate_snapshot(snapshot)
        return [item async for item in self._graph.aget_state_history(config)]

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
            snapshot = await self._graph.aget_state(config)
            if not snapshot.values:
                raise ValueError("Reconciliation requires an existing bound Agent checkpoint")
            self._validate_snapshot(snapshot)
            if execution_key is None:
                return await lease.uncertain_tools()
            return await lease.reconcile(execution_key, actor=context.actor_user_id, **resolution)
