"""Disposable subprocess used to prove durable recovery after real process termination."""

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psycopg
from pydantic import BaseModel
from sqlalchemy import text

from app.core.agent.engine import AIMessage
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.postgres_persistence import PostgresAgentPersistence, PostgresRunLease
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class Model:
    """自研协议桩（Phase 5 后内核只吃 bind_tools/ainvoke）。"""

    def __init__(self, tool: str = "persist_effect"):
        self.tool = tool

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, messages, **kwargs):
        if messages[-1].type == "tool":
            return AIMessage(content="durably done")
        return AIMessage(content="", tool_calls=[{
            "id": "fixed-model-call-id", "name": self.tool, "args": {"value": "one"},
        }])


class Input(BaseModel):
    value: str


async def platform_execute(payload, session, conversation):
    """Mimics platform tools: writes through the supplied host session and only flushes."""
    if session is None:
        return AgentToolExecutionResult(ok=False, summary="platform tool requires a host session")
    if os.environ.get("QIANZHI_ALIGNMENT_TOOL_FAIL") == "1":
        await session.execute(
            text("INSERT INTO test_effects (conversation, value) VALUES (:conversation, :value)"),
            {"conversation": conversation, "value": payload["value"]},
        )
        await session.flush()
        return AgentToolExecutionResult(ok=False, summary="deliberate failure after flush")
    await session.execute(
        text("INSERT INTO test_effects (conversation, value) VALUES (:conversation, :value)"),
        {"conversation": conversation, "value": payload["value"]},
    )
    await session.flush()
    return AgentToolExecutionResult(ok=True, summary="platform effect flushed")


async def main(action, schema, conversation):
    dsn = os.environ["QIANZHI_ALIGNMENT_POSTGRES_DSN"]
    platform = action.startswith("platform_")
    max_concurrent_runs = int(os.environ.get("QIANZHI_ALIGNMENT_MAX_CONCURRENT_RUNS", "32"))
    capacity_wait_seconds = float(os.environ.get("QIANZHI_ALIGNMENT_CAPACITY_WAIT_SECONDS", "1"))
    async with PostgresAgentPersistence(
        dsn,
        schema=schema,
        max_concurrent_runs=max_concurrent_runs,
        capacity_wait_seconds=capacity_wait_seconds,
    ).open() as storage:
        engine = None
        factory = None
        if platform and os.environ.get("QIANZHI_ALIGNMENT_NO_FACTORY") != "1":
            from psycopg.conninfo import conninfo_to_dict
            from sqlalchemy.engine import URL
            from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
            from sqlalchemy.pool import NullPool

            parts = conninfo_to_dict(dsn)
            url = URL.create(
                "postgresql+asyncpg", username=parts.get("user"), password=parts.get("password"),
                host=parts.get("hostaddr") or parts.get("host"), port=parts.get("port"),
                database=parts.get("dbname"),
            )
            engine = create_async_engine(
                url, poolclass=NullPool,
                connect_args={"server_settings": {"search_path": f"{schema},pg_catalog"}},
            )
            session_maker = async_sessionmaker(engine, expire_on_commit=False)

            @asynccontextmanager
            async def host_session():
                session = session_maker()
                try:
                    yield session
                finally:
                    await session.close()
                    if os.environ.get("QIANZHI_ALIGNMENT_CRASH_AFTER_COMMIT") == "1":
                        # Die between the business commit and the ledger completion record.
                        os._exit(74)

            factory = host_session

        try:
            if platform:
                async def execute(payload, session):
                    return await platform_execute(payload, session, conversation)

                tool_name = "platform_effect"
            else:
                async def execute(payload, session):
                    if action == "crash_before_effect":
                        os._exit(73)
                    # An independent committed effect: it does not share a transaction with checkpoints or the ledger.
                    with psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema},pg_catalog") as effect:
                        effect.execute("INSERT INTO test_effects (conversation, value) VALUES (%s, %s)",
                                       (conversation, payload["value"]))
                    if action == "crash_after_effect":
                        os._exit(71)
                    return AgentToolExecutionResult(ok=True, summary="effect recorded")

                tool_name = "persist_effect"

            if action == "crash_after_ledger":
                original = PostgresRunLease.execute_tool

                async def crash_after_record(*args, **kwargs):
                    await original(*args, **kwargs)
                    os._exit(72)

                PostgresRunLease.execute_tool = crash_after_record
            if os.environ.get("QIANZHI_ALIGNMENT_CRASH_AFTER_OUTBOX") == "1":
                # 18/FR-7 验收窗口：execute_tool 在「outbox result 回写后、账本
                # completed 前」恰好再调一次 check_owned——在此插桩 os._exit(75)，
                # 进程死后收敛器必须凭 outbox result 自动对账（无人工介入）。
                original_check = PostgresRunLease.check_owned
                calls = {"n": 0}

                async def crash_on_second_check(*args, **kwargs):
                    calls["n"] += 1
                    if calls["n"] >= 2:
                        os._exit(75)
                    return await original_check(*args, **kwargs)

                PostgresRunLease.check_owned = crash_on_second_check
            agent = create_native_agent(
                AgentDefinition(name="postgres-evaluation", tools=(tool_name,), max_steps=10),
                model=Model(tool=tool_name), tools=[AgentToolDefinition(
                    name=tool_name, title="Effect", description="Record a test effect", category="harness",
                    input_model=Input, executor=execute, requires_approval=True,
                )], checkpointer=storage.checkpointer, persistence=storage, revision="postgres-v1",
            )
            ctx = AgentExecutionContext(workspace_id="alignment", conversation_id=conversation,
                                        actor_user_id="owner", session_factory=factory)
            thread_id = agent._config(ctx)["configurable"]["thread_id"]
            if action == "hold_lease":
                async with storage.lease(thread_id):
                    print("LEASE_READY", flush=True)
                    await asyncio.Event().wait()
            elif action == "hold_check_lease":
                async with storage.lease(thread_id) as lease:
                    backend = await (await lease.connection.execute("SELECT pg_backend_pid() AS pid")).fetchone()
                    print(
                        "LEASE_BACKEND "
                        + json.dumps({"pid": backend["pid"], "fencing_token": lease.fencing_token}),
                        flush=True,
                    )
                    await asyncio.sleep(2)
                    await lease.check_owned()
            elif action == "lease_once":
                async with storage.lease(thread_id) as lease:
                    print(json.dumps({
                        "status": "leased",
                        "fencing_token": lease.fencing_token,
                        "capacity_slot": lease.capacity_slot,
                    }), flush=True)
                    return
            elif action == "invalidate_lease":
                async with storage.lease(thread_id) as lease:
                    with psycopg.connect(
                        dsn,
                        autocommit=True,
                        options=f"-c search_path={schema},pg_catalog",
                    ) as fault:
                        fault.execute(
                            "UPDATE agent_run_leases SET fencing_token = fencing_token + 1 WHERE thread_id = %s",
                            (thread_id,),
                        )
                    await lease.check_owned()
            elif action == "fence_during_tool":
                async with storage.lease(thread_id) as lease:
                    async def lose_ownership():
                        with psycopg.connect(
                            dsn,
                            autocommit=True,
                            options=f"-c search_path={schema},pg_catalog",
                        ) as fault:
                            fault.execute(
                                "UPDATE agent_run_leases SET fencing_token = fencing_token + 1 "
                                "WHERE thread_id = %s",
                                (thread_id,),
                            )
                        return json.dumps({"ok": True, "summary": "must not commit"})

                    await lease.execute_tool(
                        "fenced-tool-call",
                        "fenced-fingerprint",
                        "fenced-tool",
                        lose_ownership,
                    )
            elif action in {"start", "shared_session", "platform_start"}:
                if action == "shared_session":
                    ctx = replace(ctx, session=object())
                result = await agent.run([{"role": "user", "content": "perform action"}], context=ctx)
            elif action in {"reconcile", "reconcile_no_effect"}:
                unresolved = await agent.uncertain_tools(context=ctx)
                assert len(unresolved) == 1
                with psycopg.connect(dsn, options=f"-c search_path={schema},pg_catalog") as evidence:
                    count = evidence.execute("SELECT count(*) FROM test_effects WHERE conversation = %s",
                                             (conversation,)).fetchone()[0]
                if action == "reconcile_no_effect":
                    assert count == 0
                    await agent.reconcile_tool(
                        unresolved[0]["execution_key"], context=ctx, confirmed_no_effect=True,
                        evidence="Verified no committed effect row after the worker exited before executing the write",
                    )
                else:
                    assert count == 1
                    await agent.reconcile_tool(
                        unresolved[0]["execution_key"], context=ctx,
                        evidence="Verified exactly one committed row in the independent test_effects table",
                        result={"ok": True, "summary": "effect recorded"},
                    )
                print(json.dumps({"status": "reconciled"}), flush=True)
                return
            elif action == "platform_reconcile":
                unresolved = await agent.uncertain_tools(context=ctx)
                assert len(unresolved) == 1
                with psycopg.connect(dsn, options=f"-c search_path={schema},pg_catalog") as evidence:
                    count = evidence.execute("SELECT count(*) FROM test_effects WHERE conversation = %s",
                                             (conversation,)).fetchone()[0]
                assert count == 1
                await agent.reconcile_tool(
                    unresolved[0]["execution_key"], context=ctx,
                    evidence="Verified exactly one committed test_effects row written through the tool's own session",
                    result={"ok": True, "summary": "platform effect flushed"},
                )
                print(json.dumps({"status": "reconciled"}), flush=True)
                return
            else:
                # Phase 5 后恢复语义：挂起事实源是挂起表（经 current_result 暴露）；
                # 审批决定不跨运行持久——崩溃重放时需要调用方重新供给决定。recover
                # 因此是「重试 → 若因审批挂起则重喂批准」的两步，让审批闸门与幂等
                # 账本按既定顺序把关（账本 uncertain 检查在批准之后、重复副作用之前）。
                pending = await agent.current_result(context=ctx)
                if pending is not None and pending.status == "waiting_approval":
                    result = await agent.resume({item.id: "approve" for item in pending.interrupts}, context=ctx)
                else:
                    result = await agent.retry(context=ctx)
                    if result.status == "waiting_approval":
                        result = await agent.resume(
                            {item.id: "approve" for item in result.interrupts}, context=ctx
                        )
            history = await agent.history(context=ctx)
            output = {"status": result.status, "history_count": len(history),
                      "interrupts": len(result.interrupts), "pid": os.getpid()}
            if platform:
                output["uncertain"] = len(await agent.uncertain_tools(context=ctx))
            print(json.dumps(output), flush=True)
        finally:
            if engine is not None:
                await engine.dispose()


if __name__ == "__main__":
    try:
        # psycopg asynchronous I/O on Windows requires SelectorEventLoop.
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None) as runner:
            runner.run(main(*sys.argv[1:]))
    except Exception as exc:
        # Do not print a connection string, secret-bearing environment or database contents.
        output = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
        if hasattr(exc, "waited_seconds"):
            output["waited_seconds"] = exc.waited_seconds
        if hasattr(exc, "retry_after_seconds"):
            output["retry_after_seconds"] = exc.retry_after_seconds
        print(json.dumps(output), flush=True)
        sys.exit(2)
