"""Opt-in real PostgreSQL validation. Never substitute a fake database or silently skip."""

import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.core.agent.postgres_admission_queue import AdmissionClaimLostError, AdmissionTicketConflictError
from app.core.agent.postgres_persistence import PostgresAgentPersistence


def _optional_version(name: str) -> str | None:
    """已摘除的上游包返回 None（缺席本身是要记录的事实），不抛错。"""
    try:
        return version(name)
    except PackageNotFoundError:
        return None


ROOT = Path(__file__).resolve().parent


ALIGNMENT_DATABASE = "qianzhi_alignment"


def _connection_options(dsn):
    options = conninfo_to_dict(dsn)
    # This local development server listens on IPv4; IPv6 localhost silently stalls without a timeout.
    if options.get("host") == "localhost":
        options["hostaddr"] = "127.0.0.1"
    options["connect_timeout"] = "5"
    return options


def ensure_alignment_database(options):
    """Isolate the gate from development traffic on the same server.

    The upstream saver setup runs CREATE INDEX CONCURRENTLY, which waits for every
    transaction in the same database. Development agent runs hold their shared
    session open for the whole run, so the gate must not share that database.
    """
    maintenance = dict(options, dbname="postgres")
    with psycopg.connect(make_conninfo(**maintenance), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (ALIGNMENT_DATABASE,)).fetchone()
        if not exists:
            try:
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(ALIGNMENT_DATABASE)))
            except psycopg.errors.DuplicateDatabase:
                pass


def database_dsn():
    explicit = os.environ.get("QIANZHI_ALIGNMENT_POSTGRES_DSN")
    if explicit:
        # A host-supplied DSN is used exactly as given; nothing is created for it.
        return make_conninfo(**_connection_options(explicit))
    values = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
    options = _connection_options(values["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1))
    options["dbname"] = ALIGNMENT_DATABASE
    ensure_alignment_database(options)
    return make_conninfo(**options)


def test_postgres_available():
    try:
        with psycopg.connect(database_dsn(), connect_timeout=4) as conn:
            assert conn.execute("SELECT 1").fetchone() == (1,)
    except psycopg.OperationalError:
        raise AssertionError("Local PostgreSQL is unavailable; real persistence gate cannot pass") from None


@pytest.fixture(scope="module")
def database():
    dsn = database_dsn()
    schema = "qz_align_" + uuid4().hex
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "cases": [],
              "database": conninfo_to_dict(dsn).get("dbname"),
              # 18/FR-1 后上游包已从生产环境摘除：包清单记录 psycopg（租约/账本数据面）
              # 与「上游缺席」事实本身，不再对已不存在的上游包取 version。
              "packages": {
                  name: _optional_version(name)
                  for name in ("psycopg", "langgraph-checkpoint-postgres", "langgraph")
              },
              "source_sha256": {name: hashlib.sha256((ROOT.parents[1] / name).read_bytes()).hexdigest() for name in (
                  "app/core/agent/postgres_persistence.py", "app/core/agent/graph_runtime.py",
                  "app/core/agent/framework/host_tools.py", "app/core/agent/postgres_admission_queue.py",
                  "evals/upstream_alignment/postgres_worker.py",
              )}}

    async def setup():
        async with PostgresAgentPersistence(dsn, schema=schema).open(setup=True):
            pass

    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None) as runner:
            runner.run(asyncio.wait_for(setup(), timeout=25))
        with psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema},pg_catalog") as conn:
            report["server_version"] = conn.execute("SHOW server_version").fetchone()[0]
            conn.execute("CREATE TABLE test_effects (id bigint GENERATED ALWAYS AS IDENTITY, "
                         "conversation text NOT NULL, value text NOT NULL)")
        yield {"dsn": dsn, "schema": schema, "report": report}
    finally:
        # Only the randomly generated schema owned by this fixture can be removed.
        assert re.fullmatch(r"qz_align_[a-f0-9]{32}", schema)
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        report["test_schema_removed"] = True
        (ROOT / "postgres-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def command(database, action, conversation):
    return [sys.executable, str(ROOT / "postgres_worker.py"), action, database["schema"], conversation]


def environment(database, **extra):
    return dict(os.environ, QIANZHI_ALIGNMENT_POSTGRES_DSN=database["dsn"], PYTHONIOENCODING="utf-8",
                LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGSMITH_API_KEY="", **extra)


def worker(database, action, conversation, expected=0, extra=None):
    completed = subprocess.run(command(database, action, conversation), cwd=ROOT.parents[1],
                               env=environment(database, **(extra or {})), capture_output=True, encoding="utf-8",
                               timeout=35)
    allowed = expected if isinstance(expected, tuple) else (expected,)
    assert completed.returncode in allowed, (completed.stdout[-2500:], completed.stderr[-2500:])
    if expected in (71, 72, 73, 74, 75):
        return None
    return json.loads(completed.stdout.strip().splitlines()[-1])


def effect_count(database, conversation):
    with psycopg.connect(database["dsn"], options=f"-c search_path={database['schema']},pg_catalog") as conn:
        return conn.execute("SELECT count(*) FROM test_effects WHERE conversation = %s", (conversation,)).fetchone()[0]


def test_approval_survives_process_restart(database):
    pending = worker(database, "start", "restart")
    assert pending["status"] == "waiting_approval" and effect_count(database, "restart") == 0
    complete = worker(database, "recover", "restart")
    assert complete["status"] == "succeeded" and complete["history_count"] > 2
    assert complete["pid"] != pending["pid"] and effect_count(database, "restart") == 1
    assert worker(database, "recover", "restart", expected=2)["type"] == "ValueError"
    assert effect_count(database, "restart") == 1
    database["report"]["cases"].append({"id": "approval_process_restart", "status": "passed", "effects": 1})


def test_recorded_result_survives_crash_before_graph_checkpoint(database):
    worker(database, "start", "recorded-window")
    worker(database, "crash_after_ledger", "recorded-window", expected=72)
    assert effect_count(database, "recorded-window") == 1
    assert worker(database, "recover", "recorded-window")["status"] == "succeeded"
    assert effect_count(database, "recorded-window") == 1
    database["report"]["cases"].append({"id": "crash_after_ledger_before_checkpoint", "status": "passed", "effects": 1})


def test_unknown_effect_requires_evidence_and_never_auto_repeats(database):
    worker(database, "start", "uncertain-window")
    worker(database, "crash_after_effect", "uncertain-window", expected=71)
    assert effect_count(database, "uncertain-window") == 1
    failure = worker(database, "recover", "uncertain-window", expected=2)
    assert failure["type"] == "UncertainToolExecutionError"
    assert effect_count(database, "uncertain-window") == 1
    assert worker(database, "reconcile", "uncertain-window")["status"] == "reconciled"
    assert worker(database, "recover", "uncertain-window")["status"] == "succeeded"
    assert effect_count(database, "uncertain-window") == 1
    with psycopg.connect(database["dsn"], options=f"-c search_path={database['schema']},pg_catalog") as conn:
        assert conn.execute("SELECT count(*) FROM agent_tool_reconciliations").fetchone()[0] == 1
    database["report"]["cases"].append({"id": "uncertain_effect_and_audited_reconciliation",
                                       "status": "passed", "effects": 1})


def test_process_lock_releases_after_owner_is_terminated(database):
    owner = subprocess.Popen(command(database, "hold_lease", "lock-owner"), cwd=ROOT.parents[1],
                             env=environment(database), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding="utf-8")
    ready, lines = threading.Event(), []

    def read_ready():
        for line in owner.stdout:
            lines.append(line)
            if line.strip() == "LEASE_READY":
                ready.set()
                return

    threading.Thread(target=read_ready, daemon=True).start()
    try:
        assert ready.wait(12), lines
        blocked = worker(database, "start", "lock-owner", expected=2)
        assert blocked["type"] == "RunAlreadyActiveError"
    finally:
        owner.terminate()
        owner.wait(timeout=10)
    assert worker(database, "start", "lock-owner")["status"] == "waiting_approval"
    database["report"]["cases"].append({"id": "process_ownership_and_crash_release", "status": "passed"})


def test_fencing_token_advances_and_stale_owner_is_rejected(database):
    first = worker(database, "lease_once", "fencing-epoch")
    second = worker(database, "lease_once", "fencing-epoch")
    assert second["fencing_token"] > first["fencing_token"]
    stale = worker(database, "invalidate_lease", "fencing-stale", expected=2)
    assert stale["type"] == "RunLeaseLostError"
    fenced_tool = worker(database, "fence_during_tool", "fencing-tool", expected=2)
    assert fenced_tool["type"] == "RunLeaseLostError"
    database["report"]["cases"].append({
        "id": "monotonic_fencing_and_stale_owner_tool_rejection",
        "status": "passed",
    })


def test_cross_process_capacity_admission_releases_after_exit(database):
    extra = {
        "QIANZHI_ALIGNMENT_MAX_CONCURRENT_RUNS": "1",
        "QIANZHI_ALIGNMENT_CAPACITY_WAIT_SECONDS": "0.2",
    }
    owner = subprocess.Popen(
        command(database, "hold_lease", "capacity-owner"),
        cwd=ROOT.parents[1],
        env=environment(database, **extra),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    ready, lines = threading.Event(), []

    def read_ready():
        for line in owner.stdout:
            lines.append(line)
            if line.strip() == "LEASE_READY":
                ready.set()
                return

    threading.Thread(target=read_ready, daemon=True).start()
    try:
        assert ready.wait(12), lines
        blocked = worker(database, "lease_once", "capacity-blocked", expected=2, extra=extra)
        assert blocked["type"] == "AgentCapacityExceededError"
        assert blocked["waited_seconds"] >= 0.2
        assert blocked["retry_after_seconds"] == 1
    finally:
        owner.terminate()
        owner.wait(timeout=10)
    admitted = worker(database, "lease_once", "capacity-blocked", extra=extra)
    assert admitted["status"] == "leased" and admitted["capacity_slot"] == 0
    database["report"]["cases"].append({
        "id": "bounded_capacity_backpressure_and_crash_release",
        "status": "passed",
    })


def test_database_terminated_lease_loses_ownership_and_new_epoch_recovers(database):
    owner = subprocess.Popen(
        command(database, "hold_check_lease", "database-disconnect"),
        cwd=ROOT.parents[1],
        env=environment(database),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    ready, lease_info, lines = threading.Event(), {}, []

    def read_ready():
        for line in owner.stdout:
            lines.append(line)
            if line.startswith("LEASE_BACKEND "):
                lease_info.update(json.loads(line.removeprefix("LEASE_BACKEND ")))
                ready.set()

    reader = threading.Thread(target=read_ready, daemon=True)
    reader.start()
    try:
        assert ready.wait(12), lines
        with psycopg.connect(database["dsn"], autocommit=True) as admin:
            terminated = admin.execute(
                "SELECT pg_terminate_backend(%s)",
                (lease_info["pid"],),
            ).fetchone()[0]
        assert terminated is True
        owner.wait(timeout=12)
        reader.join(timeout=2)
        failure = json.loads(lines[-1])
        assert owner.returncode == 2 and failure["type"] == "RunLeaseLostError"
    finally:
        if owner.poll() is None:
            owner.terminate()
            owner.wait(timeout=10)
    recovered = worker(database, "lease_once", "database-disconnect")
    assert recovered["fencing_token"] > lease_info["fencing_token"]
    database["report"]["cases"].append({
        "id": "database_disconnect_loses_lease_and_new_epoch_recovers",
        "status": "passed",
    })


def test_admission_tickets_are_tenant_fair_cancellable_and_restart_recoverable(database):
    async def scenario():
        queue = PostgresAgentPersistence(database["dsn"], schema=database["schema"]).admission_queue
        tenant_a_first = await queue.enqueue(tenant_id="tenant-a", thread_id="ticket-a-1")
        tenant_a_second = await queue.enqueue(tenant_id="tenant-a", thread_id="ticket-a-2")
        tenant_b_first = await queue.enqueue(tenant_id="tenant-b", thread_id="ticket-b-1")
        duplicate = await queue.enqueue(tenant_id="tenant-a", thread_id="ticket-a-1")
        assert duplicate.ticket_id == tenant_a_first.ticket_id
        with pytest.raises(AdmissionTicketConflictError):
            await queue.enqueue(
                tenant_id="tenant-a",
                thread_id="ticket-a-1",
                reuse_existing=False,
            )

        first_claim = await queue.claim_next(worker_id="worker-1")
        second_claim = await queue.claim_next(worker_id="worker-2")
        assert first_claim.ticket_id == tenant_a_first.ticket_id
        assert second_claim.ticket_id == tenant_b_first.ticket_id

        cancelled = await queue.cancel(tenant_id="tenant-a", ticket_id=tenant_a_second.ticket_id)
        assert cancelled.status == "cancelled"
        with pytest.raises(AdmissionClaimLostError):
            await queue.complete(
                ticket_id=first_claim.ticket_id,
                claim_token="00000000-0000-0000-0000-000000000000",
            )
        assert (
            await queue.complete(ticket_id=first_claim.ticket_id, claim_token=first_claim.claim_token)
        ).status == "completed"
        assert (
            await queue.complete(ticket_id=second_claim.ticket_id, claim_token=second_claim.claim_token)
        ).status == "completed"

        recoverable = await queue.enqueue(tenant_id="tenant-a", thread_id="ticket-recover")
        abandoned_claim = await queue.claim_next(worker_id="worker-before-restart", claim_seconds=15)
        assert abandoned_claim.ticket_id == recoverable.ticket_id
        async with await queue._connect() as connection:
            await connection.execute(
                "UPDATE agent_admission_tickets SET claim_expires_at = now() - interval '1 second' "
                "WHERE ticket_id = %s",
                (recoverable.ticket_id,),
            )
        with pytest.raises(AdmissionClaimLostError):
            await queue.complete(
                ticket_id=abandoned_claim.ticket_id,
                claim_token=abandoned_claim.claim_token,
            )
        reclaimed = await queue.claim_next(worker_id="worker-after-restart")
        assert reclaimed.ticket_id == recoverable.ticket_id
        assert reclaimed.claim_token != abandoned_claim.claim_token
        await queue.complete(ticket_id=reclaimed.ticket_id, claim_token=reclaimed.claim_token)

        concurrent_a = await queue.enqueue(tenant_id="tenant-a", thread_id="ticket-concurrent-a")
        concurrent_b = await queue.enqueue(tenant_id="tenant-b", thread_id="ticket-concurrent-b")
        concurrent_claims = await asyncio.gather(
            queue.claim_next(worker_id="worker-concurrent-1"),
            queue.claim_next(worker_id="worker-concurrent-2"),
        )
        assert {item.ticket_id for item in concurrent_claims} == {concurrent_a.ticket_id, concurrent_b.ticket_id}
        for item in concurrent_claims:
            await queue.complete(ticket_id=item.ticket_id, claim_token=item.claim_token)

        caller_owned_first = await queue.enqueue(tenant_id="tenant-a", thread_id="ticket-owned-a")
        caller_owned_second = await queue.enqueue(tenant_id="tenant-b", thread_id="ticket-owned-b")
        assert await queue.claim_if_next(
            tenant_id="tenant-b",
            ticket_id=caller_owned_second.ticket_id,
            worker_id="worker-owned-b",
        ) is None
        owned_claim = await queue.claim_if_next(
            tenant_id="tenant-a",
            ticket_id=caller_owned_first.ticket_id,
            worker_id="worker-owned-a",
        )
        assert owned_claim.ticket_id == caller_owned_first.ticket_id
        await queue.complete(ticket_id=owned_claim.ticket_id, claim_token=owned_claim.claim_token)
        second_owned_claim = await queue.claim_if_next(
            tenant_id="tenant-b",
            ticket_id=caller_owned_second.ticket_id,
            worker_id="worker-owned-b",
        )
        assert second_owned_claim.ticket_id == caller_owned_second.ticket_id
        await queue.complete(
            ticket_id=second_owned_claim.ticket_id,
            claim_token=second_owned_claim.claim_token,
        )

        expiring = await queue.enqueue(tenant_id="tenant-b", thread_id="ticket-expire")
        async with await queue._connect() as connection:
            await connection.execute(
                "UPDATE agent_admission_tickets SET expires_at = now() - interval '1 second' "
                "WHERE ticket_id = %s",
                (expiring.ticket_id,),
            )
        assert await queue.expire_stale() == 1
        assert (await queue.get(tenant_id="tenant-b", ticket_id=expiring.ticket_id)).status == "expired"

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None) as runner:
        runner.run(scenario())
    database["report"]["cases"].append({
        "id": "durable_tenant_fair_admission_ticket_state_machine",
        "status": "passed",
    })


def test_admission_ticket_hands_off_to_capacity_lease_without_wait_connection(database):
    async def scenario():
        persistence = PostgresAgentPersistence(
            database["dsn"],
            schema=database["schema"],
            max_concurrent_runs=1,
            capacity_wait_seconds=1,
        )
        async with persistence.open():
            owner_entered = asyncio.Event()
            owner_release = asyncio.Event()
            waiter_entered = asyncio.Event()
            waiter_release = asyncio.Event()
            result = {}

            async def owner():
                async with persistence.lease("admission-owner"):
                    owner_entered.set()
                    await owner_release.wait()

            async def waiter():
                async with persistence.admitted_lease(
                    "admission-waiter",
                    tenant_id="tenant-runtime",
                ) as lease:
                    async with await persistence.admission_queue._connect() as connection:
                        row = await (
                            await connection.execute(
                                "SELECT status FROM agent_admission_tickets "
                                "WHERE thread_id = %s ORDER BY created_at DESC LIMIT 1",
                                ("admission-waiter",),
                            )
                        ).fetchone()
                    result.update(status=row["status"], capacity_slot=lease.capacity_slot)
                    waiter_entered.set()
                    await waiter_release.wait()

            owner_task = asyncio.create_task(owner())
            await owner_entered.wait()
            waiter_task = asyncio.create_task(waiter())
            await asyncio.sleep(0.1)
            assert not waiter_task.done()
            owner_release.set()
            await owner_task
            await asyncio.wait_for(waiter_entered.wait(), timeout=1)
            assert result == {"status": "completed", "capacity_slot": 0}
            waiter_release.set()
            await waiter_task

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None) as runner:
        runner.run(scenario())
    database["report"]["cases"].append({
        "id": "admission_ticket_to_capacity_lease_handoff",
        "status": "passed",
    })


def test_two_processes_race_to_approve_only_one_executes(database):
    worker(database, "start", "approval-race")
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker, database, "recover", "approval-race", expected=(0, 2)) for _ in range(2)]
        results = [future.result() for future in futures]
    assert sum(row["status"] == "succeeded" for row in results) == 1, results
    loser = next(row for row in results if row["status"] == "error")
    assert loser["type"] in {"ValueError", "RunAlreadyActiveError"}
    assert effect_count(database, "approval-race") == 1
    database["report"]["cases"].append({"id": "cross_process_approval_race", "status": "passed", "effects": 1})


def test_reused_model_call_id_is_a_new_effect_in_a_new_graph_task(database):
    for _ in range(2):
        assert worker(database, "start", "reused-call-id")["status"] == "waiting_approval"
        assert worker(database, "recover", "reused-call-id")["status"] == "succeeded"
    assert effect_count(database, "reused-call-id") == 2
    database["report"]["cases"].append({"id": "same_call_id_distinct_graph_tasks", "status": "passed", "effects": 2})


def test_reconciliation_can_allow_retry_only_after_no_effect_is_confirmed(database):
    worker(database, "start", "no-effect-window")
    worker(database, "crash_before_effect", "no-effect-window", expected=73)
    assert effect_count(database, "no-effect-window") == 0
    assert worker(database, "recover", "no-effect-window", expected=2)["type"] == "UncertainToolExecutionError"
    assert worker(database, "reconcile_no_effect", "no-effect-window")["status"] == "reconciled"
    assert worker(database, "recover", "no-effect-window")["status"] == "succeeded"
    assert effect_count(database, "no-effect-window") == 1
    database["report"]["cases"].append({"id": "audited_no_effect_retry", "status": "passed", "effects": 1})


def test_shared_uncommitted_session_is_rejected(database):
    assert worker(database, "shared_session", "uncommitted-session", expected=2)["type"] == "ValueError"
    assert effect_count(database, "uncommitted-session") == 0
    database["report"]["cases"].append({"id": "shared_session_rejected", "status": "passed", "effects": 0})


def test_platform_tool_commits_in_own_session_before_ledger(database):
    pending = worker(database, "platform_start", "platform-commit")
    assert pending["status"] == "waiting_approval" and effect_count(database, "platform-commit") == 0
    complete = worker(database, "platform_recover", "platform-commit")
    assert complete["status"] == "succeeded" and complete["uncertain"] == 0
    # The row was committed by the tool's own session and is visible to an independent connection.
    assert effect_count(database, "platform-commit") == 1
    database["report"]["cases"].append({"id": "platform_tool_own_session_commit", "status": "passed", "effects": 1})


def test_business_commit_before_ledger_crash_requires_reconciliation(database):
    worker(database, "platform_start", "platform-window")
    # Dies after the business transaction committed but before the ledger recorded completion.
    worker(database, "platform_recover", "platform-window", expected=74,
           extra={"QIANZHI_ALIGNMENT_CRASH_AFTER_COMMIT": "1"})
    assert effect_count(database, "platform-window") == 1
    failure = worker(database, "platform_recover", "platform-window", expected=2)
    assert failure["type"] == "UncertainToolExecutionError"
    assert effect_count(database, "platform-window") == 1
    assert worker(database, "platform_reconcile", "platform-window")["status"] == "reconciled"
    assert worker(database, "platform_recover", "platform-window")["status"] == "succeeded"
    assert effect_count(database, "platform-window") == 1
    database["report"]["cases"].append({"id": "business_commit_before_ledger_reconciliation",
                                        "status": "passed", "effects": 1})


def test_failed_platform_tool_call_rolls_back_its_session(database):
    worker(database, "platform_start", "platform-rollback", extra={"QIANZHI_ALIGNMENT_TOOL_FAIL": "1"})
    complete = worker(database, "platform_recover", "platform-rollback",
                      extra={"QIANZHI_ALIGNMENT_TOOL_FAIL": "1"})
    assert complete["status"] == "succeeded" and complete["uncertain"] == 0
    # The flushed row belonged to a failed call and must not survive its rollback.
    assert effect_count(database, "platform-rollback") == 0
    database["report"]["cases"].append({"id": "failed_platform_tool_rollback", "status": "passed", "effects": 0})


def test_durable_run_without_factory_never_borrows_a_session(database):
    worker(database, "platform_start", "platform-nofactory", extra={"QIANZHI_ALIGNMENT_NO_FACTORY": "1"})
    complete = worker(database, "platform_recover", "platform-nofactory",
                      extra={"QIANZHI_ALIGNMENT_NO_FACTORY": "1"})
    assert complete["status"] == "succeeded" and complete["uncertain"] == 0
    assert effect_count(database, "platform-nofactory") == 0
    database["report"]["cases"].append({"id": "durable_without_factory_no_session", "status": "passed", "effects": 0})


def _thread_id() -> str:
    """按 GraphRuntime._config 口径重算 worker 的 thread_id（workspace/conversation/actor 与 worker ctx 一致）。"""
    from app.core.agent.framework.host_tools import digest

    return digest(
        [
            "qianzhi-native-runtime-v1",
            "postgres-evaluation",
            "alignment",
            "outbox-window",
            "owner",
        ]
    )


def test_outbox_auto_reconciles_after_crash_without_human(database):
    """18/FR-7：effect 已提交、账本未落的窗口由 outbox result 自动对账，无人工介入。

    崩溃窗口：outbox result 已回写、账本 completed 前（worker exit 75）。恢复时
    只调收敛器 reconcile_pending_outbox（不提供任何人工 evidence），断言：
    效果已记一次、账本 completed、outbox delivered、后续 recover 直接 succeeded。
    """
    worker(database, "platform_start", "outbox-window")
    # effect 已提交（业务事务独立于账本），账本停在 started、outbox 带 result。
    worker(database, "platform_recover", "outbox-window", expected=75,
           extra={"QIANZHI_ALIGNMENT_CRASH_AFTER_OUTBOX": "1"})
    assert effect_count(database, "outbox-window") == 1

    async def reconcile():
        from app.core.agent.postgres_persistence import PostgresAgentPersistence
        from app.services.outbox_reconcile_service import reconcile_pending_outbox

        async with PostgresAgentPersistence(
            database["dsn"], schema=database["schema"],
            max_concurrent_runs=8, capacity_wait_seconds=2,
        ).open() as persistence:
            counters = await reconcile_pending_outbox(persistence)
        return counters

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None) as runner:
        counters = runner.run(reconcile())
    # 收敛器按线程全量处理（共享 schema 下其他测试遗留的可收敛行同样会被正确
    # 收敛——这正是生产行为），因此只断言本线程行被收敛且副作用不重复。
    assert counters["reconciled"] >= 1, counters
    import psycopg as _psycopg
    with _psycopg.connect(database["dsn"], options=f"-c search_path={database['schema']},pg_catalog") as _c:
        _row = _c.execute(
            "SELECT o.status FROM agent_tool_outbox o WHERE o.thread_id = %s",
            (_thread_id(),),
        ).fetchone()
        # psycopg 默认连接返回 tuple 行，取列位 0。
        _status = _row[0] if _row is not None else None
    assert _status == "delivered", (_status, _row)
    assert effect_count(database, "outbox-window") == 1, "自动对账不得重复副作用"
    # 收敛后无 uncertain，恢复正常执行路径。
    complete = worker(database, "platform_recover", "outbox-window")
    assert complete["status"] == "succeeded" and complete["uncertain"] == 0
    database["report"]["cases"].append({"id": "outbox_auto_reconcile_no_human", "status": "passed"})
