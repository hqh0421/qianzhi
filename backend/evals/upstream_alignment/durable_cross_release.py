"""Real PostgreSQL two-release native approval/reconciliation gate.

Run from a disposable database, with the old and new backend source directories.
The business authority is a synthetic DB table; no live procurement service/model.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from pydantic import BaseModel

DSN = os.environ["QIANZHI_DURABLE_TEST_DSN"]
SCHEMA = os.environ["QIANZHI_DURABLE_TEST_SCHEMA"] if sys.argv[1:2] == ["--worker"] else "durable_" + uuid4().hex
if not re.fullmatch(r"durable_[0-9a-f]{32}", SCHEMA):
    raise ValueError("Dedicated random test schema required")
DIGEST = "sha256:" + "a" * 64


def db():
    return psycopg.connect(DSN, autocommit=True, options=f"-c search_path={SCHEMA},pg_catalog")


def operation_id(case):
    return f"ups-quote-{case}"


async def worker(action, case):
    from app.core.agent import graph_runtime
    from app.core.agent.engine import AIMessage
    from app.core.agent.framework import AgentDefinition, AgentExecutionContext
    from app.core.agent.harness import create_native_agent
    from app.core.agent.postgres_persistence import PostgresAgentPersistence
    from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult

    # Prove Python actually uses the mounted build, never the image's bundled app.
    assert Path(graph_runtime.__file__).resolve().is_relative_to(Path.cwd().resolve())
    op = operation_id(case)

    class Input(BaseModel):
        operation_id: str
        evidence_digest: str

    class Model:
        def bind_tools(self, tools, **kwargs):
            return self

        async def ainvoke(self, messages, **kwargs):
            final = messages[-1].type == "tool"
            with db() as conn:
                conn.execute(
                    "INSERT INTO synthetic_model_calls VALUES (%s,%s)",
                    (case, "final" if final else "initial"),
                )
            if final:
                return AIMessage(content="done; see tool receipt")
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "award-call",
                        "name": "award_quote",
                        "args": {"operation_id": op, "evidence_digest": DIGEST},
                    }
                ],
            )

    async def execute(payload, _session):
        # Business-owned evidence/authority are rechecked in the same transaction
        # as the simulated downstream write, not trusted from the old checkpoint.
        with db() as conn, conn.transaction():
            conn.execute("INSERT INTO synthetic_write_attempts VALUES (%s)", (case,))
            evidence, permitted = conn.execute(
                "SELECT digest, permitted FROM synthetic_quotes WHERE operation_id=%s FOR UPDATE",
                (payload["operation_id"],),
            ).fetchone()
            if not permitted or evidence != payload["evidence_digest"]:
                return AgentToolExecutionResult(
                    ok=False, summary="authority revoked" if not permitted else "quote changed"
                )
            conn.execute(
                "INSERT INTO synthetic_receipts VALUES (%s,%s)",
                (payload["operation_id"], "receipt-" + case),
            )
        if action == "commit_and_lose":
            # The independent authority transaction committed; no host result/outbox.
            os._exit(74)
        return AgentToolExecutionResult(ok=True, summary="receipt-" + case)

    async with PostgresAgentPersistence(DSN, schema=SCHEMA).open(setup=action == "setup") as storage:
        if action == "setup":
            return {"status": "setup"}
        ctx = AgentExecutionContext(workspace_id="synthetic-workspace", conversation_id=case, actor_user_id="buyer")
        agent = create_native_agent(
            AgentDefinition(name="durable-ups", tools=("award_quote",), max_steps=5),
            model=Model(),
            tools=[
                AgentToolDefinition(
                    name="award_quote",
                    title="Award quote",
                    description="Synthetic quote award",
                    category="harness",
                    input_model=Input,
                    executor=execute,
                    requires_approval=True,
                )
            ],
            checkpointer=storage.checkpointer,
            persistence=storage,
            revision="incompatible-v2" if action == "changed_binding" else "pinned-compatible-v1",
        )

        async def approve(pending):
            return await agent.resume_public(
                approval_id=f"native:{pending.thread_id}",
                decision="approve",
                approval_keys={i.value["approval_key"] for i in pending.interrupts},
                context=ctx,
            )

        if action == "start":
            result = await agent.run([{"role": "user", "content": "Award synthetic UPS quote"}], context=ctx)
        elif action == "reconcile":
            uncertain = await agent.uncertain_tools(context=ctx)
            assert len(uncertain) == 1, uncertain
            with db() as conn:
                # Only query existing receipt by the original operation_id.
                receipt = conn.execute(
                    "SELECT r.receipt_id FROM synthetic_receipts r JOIN synthetic_quotes q "
                    "USING(operation_id) WHERE r.operation_id=%s AND q.receipt_visible",
                    (op,),
                ).fetchone()
            if receipt is None:
                return {"status": "manual_review"}
            await agent.reconcile_tool(
                uncertain[0]["execution_key"],
                context=ctx,
                evidence=f"Independent authority lookup of {op} returned {receipt[0]}",
                result={"ok": True, "summary": receipt[0]},
            )
            return {"status": "reconciled"}
        elif action == "uncertain":
            return {"status": "uncertain", "count": len(await agent.uncertain_tools(context=ctx))}
        elif action == "recover":
            result = await agent.current_result(context=ctx)
            if result.status != "waiting_approval":
                result = await agent.retry(context=ctx)
            if result.status == "waiting_approval":
                result = await approve(result)
        else:
            result = await approve(await agent.current_result(context=ctx))
        return {
            "status": result.status,
            "thread": result.thread_id,
            "approval_count": len(result.interrupts),
            "tool_outcomes": [json.loads(m.content) for m in result.state["messages"] if m.type == "tool"],
        }


def run():
    old, new = [str(Path(p).resolve()) for p in sys.argv[1:3]]
    assert old != new

    def call(root, action, case, expected=0):
        completed = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", action, case],
            cwd=root,
            env={
                **os.environ,
                "PYTHONPATH": root,
                "QIANZHI_DURABLE_TEST_SCHEMA": SCHEMA,
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            capture_output=True,
            text=True,
            timeout=45,
        )
        assert completed.returncode == expected, (
            action,
            case,
            completed.returncode,
            completed.stdout[-2500:],
            completed.stderr[-2500:],
        )
        if expected == 74:
            return None
        return json.loads(completed.stdout.strip().splitlines()[-1])

    def count(case, model=None):
        with db() as conn:
            n = conn.execute(
                "SELECT count(*) FROM synthetic_receipts WHERE operation_id=%s", (operation_id(case),)
            ).fetchone()[0]
            attempts = conn.execute(
                "SELECT count(*) FROM synthetic_write_attempts WHERE case_id=%s", (case,)
            ).fetchone()[0]
            calls = conn.execute(
                "SELECT stage FROM synthetic_model_calls WHERE case_id=%s ORDER BY id", (case,)
            ).fetchall()
            if model is not None:
                assert [row[0] for row in calls] == model, (case, calls)
            return n, attempts

    def start(case):
        with db() as conn:
            conn.execute("INSERT INTO synthetic_quotes VALUES (%s,%s,true,true)", (operation_id(case), DIGEST))
        pending = call(old, "start", case)
        assert pending["status"] == "waiting_approval" and pending["approval_count"] == 1
        assert count(case, ["initial"]) == (0, 0)
        return pending["thread"]

    assert call(new, "setup", "setup")["status"] == "setup"
    with db() as conn:
        conn.execute(
            "CREATE TABLE synthetic_quotes(operation_id text PRIMARY KEY,"
            "digest text,permitted boolean,receipt_visible boolean)"
        )
        conn.execute("CREATE TABLE synthetic_receipts(operation_id text PRIMARY KEY,receipt_id text UNIQUE)")
        conn.execute(
            "CREATE TABLE synthetic_model_calls(case_id text,stage text,id bigint GENERATED ALWAYS AS IDENTITY)"
        )
        conn.execute("CREATE TABLE synthetic_write_attempts(case_id text)")
    try:
        start("unchanged")
        outcome = call(new, "approve", "unchanged")
        assert outcome["status"] == "succeeded" and outcome["tool_outcomes"][-1]["ok"] is True
        assert count("unchanged", ["initial", "final"]) == (1, 1)
        duplicate = call(new, "approve", "unchanged", 2)
        assert duplicate["error"] in ("ValueError", "PermissionError")
        assert count("unchanged", ["initial", "final"]) == (1, 1)
        print("PASS compatible release: one receipt, one write, completed model step reused", flush=True)

        for case, field, value in (("changed", "digest", "sha256:" + "b" * 64), ("revoked", "permitted", False)):
            start(case)
            with db() as conn:
                conn.execute(
                    f"UPDATE synthetic_quotes SET {field}=%s WHERE operation_id=%s", (value, operation_id(case))
                )
            outcome = call(new, "approve", case)
            assert outcome["tool_outcomes"][-1]["ok"] is False
            assert count(case, ["initial", "final"]) == (0, 1)
            print(f"PASS {case}: business gate denied, no committed receipt", flush=True)

        start("lost")
        call(new, "commit_and_lose", "lost", 74)
        assert count("lost", ["initial"]) == (1, 1)
        assert call(new, "uncertain", "lost")["count"] == 1
        uncertain = call(new, "recover", "lost", 2)
        assert uncertain["error"] == "UncertainToolExecutionError", uncertain
        assert count("lost", ["initial"]) == (1, 1)
        assert call(new, "reconcile", "lost")["status"] == "reconciled"
        outcome = call(new, "recover", "lost")
        assert outcome["status"] == "succeeded"
        assert outcome["tool_outcomes"][-1]["summary"] == "receipt-lost"
        assert count("lost", ["initial", "final"]) == (1, 1)
        print(
            "PASS committed response lost: original operation receipt reconciled; no repeated write/model", flush=True
        )

        start("unknown")
        call(new, "commit_and_lose", "unknown", 74)
        # A scoped authority read returns no visible receipt, but the real
        # committed record is unchanged; no absence-of-effect inference.
        with db() as conn:
            conn.execute(
                "UPDATE synthetic_quotes SET receipt_visible=false WHERE operation_id=%s", (operation_id("unknown"),)
            )
        assert call(new, "reconcile", "unknown")["status"] == "manual_review"
        assert call(new, "uncertain", "unknown")["count"] == 1
        uncertain = call(new, "recover", "unknown", 2)
        assert uncertain["error"] == "UncertainToolExecutionError", uncertain
        assert count("unknown", ["initial"]) == (1, 1)
        print("PASS unavailable receipt: manual review, no repeated write", flush=True)

        start("binding")
        blocked = call(new, "changed_binding", "binding", 2)
        assert blocked["error"] == "PermissionError" and "revision" in blocked["message"]
        assert count("binding", ["initial"]) == (0, 0)
        print("PASS incompatible host revision blocks approval", flush=True)

        thread = start("schema")
        with db() as conn:
            conn.execute(
                "UPDATE agent_graph_snapshots SET state_json=jsonb_set(state_json,'{schema_version}','999'::jsonb), "
                "schema_version=999 WHERE thread_id=%s",
                (thread,),
            )
        blocked = call(new, "approve", "schema", 2)
        assert blocked["error"] == "ValueError" and "newer than this build" in blocked["message"]
        assert count("schema", ["initial"]) == (0, 0)
        print("PASS incompatible schema blocks before model or tool", flush=True)
        print("7 cross-release durable cases passed", flush=True)
    finally:
        assert re.fullmatch(r"durable_[0-9a-f]{32}", SCHEMA)
        with db() as conn:
            conn.execute(psycopg.sql.SQL("DROP SCHEMA {} CASCADE").format(psycopg.sql.Identifier(SCHEMA)))


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        try:
            print(json.dumps(asyncio.run(worker(*sys.argv[2:]))), flush=True)
        except Exception as exc:
            print(json.dumps({"error": type(exc).__name__, "message": str(exc)}), flush=True)
            sys.exit(2)
    else:
        run()
