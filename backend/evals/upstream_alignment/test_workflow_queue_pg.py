"""Opt-in real PostgreSQL validation for V30-WP-03-1 / 03-4 / 03-5 (workflow run queue).

V30-WP-03-1 真 PG 语义验证：迁移三步（upgrade→downgrade→upgrade）、两连接并发
claim（SKIP LOCKED 只一方赢）、fencing 单调递增、租约过期回收、租户隔离。

V30-WP-03-4（跨实例 lifecycle）：
* 同步（psycopg 原生 SQL 镜像）：paused 迁移与恢复 CAS、两实例取消传导与
  「终态只写一次」、令牌不符的旧 worker 条件更新 0 行；
* 异步（**直接驱动真实 repo / 真实监听器 / 真实 worker + 引擎**，隔离 schema 内
  的 ``workflow_run_queue`` 与按模型元数据建出的 ``workflow_runs``）：
  ``resume`` 行锁 CAS（并发恢复只一方成功）、``pg_notify`` 事务性送达
  （commit 后送达、回滚不送达）、暂停-恢复全链路（活动租约数 0、run 行 paused、
  恢复后已完成步骤不重跑）。

V30-WP-03-5（durable approval，异步）：真实 repo 的 wake_at 认领门禁 / fenced 释放 /
批准唤醒 / 拒绝 / 到期过期与四类通知送达；真实 worker + 引擎的「落库释放 → 批准 →
新实例续跑至终态」全链路；到期扫描与认领兜底收口 expired；**三进程重启演练**
（worker 进程 1 释放后退出 → API 进程批准 → worker 进程 2 续跑，子进程入口
``tests/fixtures/workflow_approval_worker.py``）。

repo 状态机由离线测试（tests/test_workflow_run_queue.py）覆盖。
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from evals.upstream_alignment.test_postgres_persistence import database_dsn

pytest.importorskip("psycopg")

import psycopg  # noqa: E402
from psycopg import sql as pg_sql  # noqa: E402
from psycopg.conninfo import conninfo_to_dict  # noqa: E402

SCHEMA = "qz_wfq_" + uuid.uuid4().hex

CREATE_TABLE = """
CREATE TABLE {schema}.workflow_run_queue (
    id text PRIMARY KEY,
    run_id text NOT NULL,
    workspace_id text NOT NULL,
    workflow_id text NOT NULL,
    status text NOT NULL DEFAULT 'queued',
    lease_owner text,
    lease_expires_at timestamptz,
    fencing_token bigint NOT NULL DEFAULT 0,
    attempt integer NOT NULL DEFAULT 0,
    wake_at timestamptz,
    cancel_requested boolean NOT NULL DEFAULT false,
    pause_requested boolean NOT NULL DEFAULT false,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    last_error text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_workflow_run_queue_run UNIQUE (run_id)
)
"""

CLAIM_SQL = (
    f"SELECT id FROM {SCHEMA}.workflow_run_queue WHERE status = 'queued' "
    "ORDER BY created_at ASC LIMIT 1 FOR UPDATE SKIP LOCKED"
)


@pytest.fixture(scope="module")
def queue_db():
    dsn = database_dsn()
    # CREATE TABLE 用 f-string 内嵌 schema 名——SCHEMA 是本模块生成的 hex 安全值，
    # 且 pg_sql.SQL 模板会把 JSONB default 的 '{}' 花括号误当占位符
    create_sql = CREATE_TABLE.replace("{schema}", SCHEMA)
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(pg_sql.SQL("CREATE SCHEMA {}").format(pg_sql.Identifier(SCHEMA)))
        conn.execute(create_sql)
    yield {"dsn": dsn}
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(pg_sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(pg_sql.Identifier(SCHEMA)))


def _connect(queue_db):
    return psycopg.connect(
        queue_db["dsn"], autocommit=True, options=f"-c search_path={SCHEMA},pg_catalog"
    )


def _enqueue(conn, run_id: str, workspace_id: str = "ws-A") -> None:
    conn.execute(
        "INSERT INTO workflow_run_queue (id, run_id, workspace_id, workflow_id) VALUES (%s, %s, %s, 'wf-1')",
        (f"q-{run_id}", run_id, workspace_id),
    )


def _claim_and_lease(conn, owner: str) -> str | None:
    row = conn.execute(CLAIM_SQL).fetchone()
    if row is None:
        return None
    queue_row_id = row[0]
    conn.execute(
        "UPDATE workflow_run_queue SET status='leased', lease_owner=%s, "
        "fencing_token = fencing_token + 1, attempt = attempt + 1, "
        "lease_expires_at = now() + interval '90 seconds' WHERE id = %s",
        (owner, queue_row_id),
    )
    return queue_row_id


def test_two_workers_race_claim_only_one_wins(queue_db):
    """AC3：两连接并发认领同一 queued run 只一方赢（SKIP LOCKED 行锁）。"""
    run_id = f"race-{uuid.uuid4().hex[:8]}"
    with _connect(queue_db) as conn_a, _connect(queue_db) as conn_b:
        _enqueue(conn_a, run_id)
        # 实例 A：BEGIN → 认领（FOR UPDATE 持锁）→ 置 leased（事务未提交）
        with conn_a.transaction():
            got_a = conn_a.execute(CLAIM_SQL).fetchone()
            assert got_a is not None and got_a[0] == f"q-{run_id}"
            conn_a.execute(
                "UPDATE workflow_run_queue SET status='leased', lease_owner='w-A', "
                "fencing_token = fencing_token + 1, lease_expires_at = now() + interval '90 seconds' "
                "WHERE id = %s",
                (f"q-{run_id}",),
            )
            # 实例 B：同窗口认领——锁行被跳过
            assert conn_b.execute(CLAIM_SQL).fetchone() is None, "B 不得认领 A 持锁的行"
        # A 提交后：状态 leased、令牌 1；B 再认领无 queued 可拿
        status, token = conn_b.execute(
            "SELECT status, fencing_token FROM workflow_run_queue WHERE run_id=%s", (run_id,)
        ).fetchone()
        assert status == "leased" and token == 1
        assert conn_b.execute(CLAIM_SQL).fetchone() is None


def test_reclaim_after_expiry_advances_fencing(queue_db):
    """AC3：租约过期回收后重认领，fencing 单调递增（旧 worker 提交被拒依据）。"""
    run_id = f"fence-{uuid.uuid4().hex[:8]}"
    with _connect(queue_db) as conn:
        _enqueue(conn, run_id)
        token1 = _claim_and_lease(conn, "w-1")
        assert token1 == f"q-{run_id}"
        # 模拟租约过期：回 queued（attempt+1），重认领令牌 +1
        conn.execute(
            "UPDATE workflow_run_queue SET status='queued', lease_owner=NULL, attempt = attempt + 1 "
            "WHERE run_id=%s",
            (run_id,),
        )
        assert _claim_and_lease(conn, "w-2") == f"q-{run_id}"
        token = conn.execute(
            "SELECT fencing_token, attempt FROM workflow_run_queue WHERE run_id=%s", (run_id,)
        ).fetchone()
        assert token[0] == 2 and token[1] == 3, "fencing 单调（1→2）、attempt 按序（claim1=1，requeue=2，claim2=3）"


def test_tenant_b_cannot_touch_tenant_a_row(queue_db):
    """AC4：租户隔离——B 工作区条件查询不到 A 的队列行（读写皆拒）。"""
    run_id = f"tenant-{uuid.uuid4().hex[:8]}"
    with _connect(queue_db) as conn:
        _enqueue(conn, run_id, workspace_id="ws-A")
        row_b = conn.execute(
            "SELECT id FROM workflow_run_queue WHERE run_id=%s AND workspace_id='ws-B'", (run_id,)
        ).fetchone()
        assert row_b is None, "租户 B 读取不到租户 A 的记录"
        updated = conn.execute(
            "UPDATE workflow_run_queue SET status='cancelled' "
            "WHERE run_id=%s AND workspace_id='ws-B' RETURNING id",
            (run_id,),
        ).fetchone()
        assert updated is None, "租户 B 不得取消租户 A 的记录"
        status = conn.execute(
            "SELECT status FROM workflow_run_queue WHERE run_id=%s", (run_id,)
        ).fetchone()[0]
        assert status == "queued", "A 的记录未被 B 触碰"


def test_queue_table_columns_complete(queue_db):
    """AC1 列齐备性（迁移三步由 alembic 外层驱动：0076→0077→0076→0077 实测）。"""
    with _connect(queue_db) as conn:
        cols = {
            row[0]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='workflow_run_queue'"
            ).fetchall()
        }
    expected = {"lease_owner", "lease_expires_at", "fencing_token", "attempt", "wake_at",
                "cancel_requested", "pause_requested"}
    assert expected <= cols, f"队列表列齐备（缺：{expected - cols}）"


# ── V30-WP-03-4 跨实例 lifecycle：原生 SQL 镜像（同步，psycopg 两连接=两实例）────


def test_pause_resume_transitions_and_fenced_pause(queue_db):
    """03-4 AC3/AC4（SQL 镜像）：未认领直暂停；恢复 paused→queued 且 attempt+1，
    重复恢复 0 行（CAS）；安全点暂停释放租约、基准随行；令牌不符的旧 worker 暂停 0 行。"""
    _drain_pending(queue_db)
    run_id = f"pause-{uuid.uuid4().hex[:8]}"
    with _connect(queue_db) as holder, _connect(queue_db) as requester:
        _enqueue(holder, run_id)
        # 实例 B：暂停请求——未认领的行直接 paused
        paused = requester.execute(
            "UPDATE workflow_run_queue SET status='paused', pause_requested=true "
            "WHERE run_id=%s AND workspace_id='ws-A' AND status IN ('queued','leased') RETURNING status",
            (run_id,),
        ).fetchone()
        assert paused is not None and paused[0] == "paused"

        # 实例 A：恢复——仅 paused 可恢复，attempt+1、清标志
        resumed = holder.execute(
            "UPDATE workflow_run_queue SET status='queued', pause_requested=false, wake_at=NULL, "
            "attempt = attempt + 1 WHERE run_id=%s AND status='paused' RETURNING attempt",
            (run_id,),
        ).fetchone()
        assert resumed is not None and resumed[0] == 1
        assert holder.execute(
            "UPDATE workflow_run_queue SET status='queued' WHERE run_id=%s AND status='paused'", (run_id,)
        ).rowcount == 0, "重复恢复 0 行（CAS）"

        # 认领（令牌 1）→ 持有者在安全点暂停：fenced 条件更新 + 基准入 payload
        assert _claim_and_lease(holder, "w-A") == f"q-{run_id}"
        hint = json.dumps(
            {"resume": {"runId": run_id, "nextIndex": 2, "steps": [{"nodeId": "start"}, {"nodeId": "a"}]}}
        )
        safe_pause = holder.execute(
            "UPDATE workflow_run_queue SET status='paused', lease_owner=NULL, lease_expires_at=NULL, "
            "payload = payload || %s::jsonb "
            "WHERE run_id=%s AND status='leased' AND fencing_token=1 "
            "RETURNING payload->'resume'->>'nextIndex'",
            (hint, run_id),
        ).fetchone()
        assert safe_pause is not None and safe_pause[0] == "2"
        assert holder.execute(
            "SELECT count(*) FROM workflow_run_queue WHERE run_id=%s AND status='leased'", (run_id,)
        ).fetchone()[0] == 0, "暂停后该 run 的活动租约数为 0"

        # 恢复后被 w-2 重新认领（令牌 2）：旧 worker w-1（令牌 1）的暂停收口 0 行
        holder.execute(
            "UPDATE workflow_run_queue SET status='queued', pause_requested=false, attempt = attempt + 1 "
            "WHERE run_id=%s AND status='paused'",
            (run_id,),
        )
        assert _claim_and_lease(holder, "w-2") == f"q-{run_id}"
        stale = holder.execute(
            "UPDATE workflow_run_queue SET status='paused', lease_owner=NULL "
            "WHERE run_id=%s AND status='leased' AND fencing_token=1",
            (run_id,),
        ).rowcount
        assert stale == 0, "令牌被抢占后的旧 worker 不得释放新持有者的租约"
        status, owner, token = holder.execute(
            "SELECT status, lease_owner, fencing_token FROM workflow_run_queue WHERE run_id=%s", (run_id,)
        ).fetchone()
        assert (status, owner, token) == ("leased", "w-2", 2)


def _drain_pending(queue_db) -> None:
    """把队列里残留的 queued/leased 行退场：真实 repo 的认领不带租户条件、原生
    CLAIM_SQL 取最老的 queued 行——不清场会卷入前序用例的遗留行。"""
    with psycopg.connect(queue_db["dsn"], autocommit=True, options=f"-c search_path={SCHEMA},pg_catalog") as conn:
        conn.execute(
            "UPDATE workflow_run_queue SET status='cancelled', lease_owner=NULL, lease_expires_at=NULL "
            "WHERE status IN ('queued', 'leased')"
        )


def test_cancel_propagates_across_instances_and_terminal_written_once(queue_db):
    """03-4 AC1（SQL 镜像）：实例 B 落库取消标志 → 持有者 A 的连接读到 → 条件更新落
    cancelled 终态恰一次；重复提交与令牌不符均为 0 行。"""
    _drain_pending(queue_db)
    run_id = f"xcancel-{uuid.uuid4().hex[:8]}"
    with _connect(queue_db) as holder, _connect(queue_db) as requester:
        _enqueue(holder, run_id)
        assert _claim_and_lease(holder, "w-A") == f"q-{run_id}"
        # 实例 B：取消请求（leased 行只置标志——执行由 A 在检查点停机）
        assert requester.execute(
            "UPDATE workflow_run_queue SET cancel_requested=true "
            "WHERE run_id=%s AND workspace_id='ws-A' AND status IN ('queued','leased')",
            (run_id,),
        ).rowcount == 1
        # 实例 A：下一个检查点（轮询）读到标志
        assert holder.execute(
            "SELECT cancel_requested FROM workflow_run_queue WHERE run_id=%s", (run_id,)
        ).fetchone()[0] is True
        finalize = (
            "UPDATE workflow_run_queue SET status='cancelled', lease_owner=NULL, lease_expires_at=NULL "
            "WHERE run_id=%s AND status='leased' AND fencing_token=%s"
        )
        assert holder.execute(finalize, (run_id, 1)).rowcount == 1
        assert holder.execute(finalize, (run_id, 1)).rowcount == 0, "终态只写一次"
        assert holder.execute(finalize, (run_id, 0)).rowcount == 0, "令牌不符的旧 worker 提交 0 行"
        status, owner = holder.execute(
            "SELECT status, lease_owner FROM workflow_run_queue WHERE run_id=%s", (run_id,)
        ).fetchone()
        assert (status, owner) == ("cancelled", None)


# ── V30-WP-03-4：直接驱动真实 repo / 监听器 / worker（异步，隔离 schema 内真表）────


def _async_url(queue_db, drivername: str) -> str:
    """门禁 DSN（libpq conninfo）→ SQLAlchemy URL 字符串。"""
    from sqlalchemy import URL

    options = conninfo_to_dict(queue_db["dsn"])
    return URL.create(
        drivername,
        username=options.get("user"),
        password=options.get("password"),
        host=options.get("host") or options.get("hostaddr"),
        port=int(options.get("port") or 5432),
        database=options["dbname"],
        query={"sslmode": options["sslmode"]} if options.get("sslmode") else {},
    ).render_as_string(hide_password=False)


async def _async_engine(queue_db):
    from sqlalchemy.ext.asyncio import create_async_engine

    return create_async_engine(
        _async_url(queue_db, "postgresql+asyncpg"),
        connect_args={
            "timeout": 5,
            "prepared_statement_cache_size": 0,
            "server_settings": {"search_path": f"{SCHEMA},pg_catalog"},
        },
    )


async def _wait_until(predicate, timeout: float = 10.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        assert asyncio.get_running_loop().time() < deadline, "条件在限定时间内未满足"
        await asyncio.sleep(0.02)


def _scalar(queue_db, statement: str):
    """独立连接读标量（不经被测会话，避开身份映射缓存）。"""
    with psycopg.connect(queue_db["dsn"], autocommit=True, options=f"-c search_path={SCHEMA},pg_catalog") as conn:
        return conn.execute(statement).fetchone()[0]


@pytest.mark.parametrize("winner", ["heartbeat", "sweep"])
async def test_expiry_scan_skips_locked_and_refreshes_stale_lease(queue_db, winner):
    """Two PG transactions: a lock loser must neither recycle a renewal nor revive a recycled lease."""
    pytest.importorskip("asyncpg")
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository

    _drain_pending(queue_db)
    engine = await _async_engine(queue_db)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    run_id = f"expiry-{uuid.uuid4().hex[:8]}"
    ws = "ws-A"
    now = datetime.now(UTC)
    try:
        async with maker() as seed:
            repo = WorkflowRunQueueRepository(seed)
            await repo.enqueue(run_id=run_id, workspace_id=ws, workflow_id="wf-1")
            await repo.claim(lease_owner="w-1", now=now - timedelta(days=1))
            await seed.commit()

        async with maker() as first, maker() as second:
            a, b = WorkflowRunQueueRepository(first), WorkflowRunQueueRepository(second)
            stale = await b.get(run_id, workspace_id=ws)
            assert stale.status == "leased" and stale.lease_expires_at < now
            if winner == "heartbeat":
                assert await a.renew_lease(run_id, workspace_id=ws, lease_owner="w-1")
            else:
                assert [r.run_id for r in await a.expired_leases(now=now)] == [run_id]
            assert await asyncio.wait_for(b.expired_leases(now=now), timeout=3) == []
            if winner == "sweep":
                assert await a.requeue_on_lease_expiry(run_id, workspace_id=ws, now=now)
            await first.commit()
            assert stale.status == "leased" and stale.lease_expires_at < now
            if winner == "sweep":
                assert await b.renew_lease(run_id, workspace_id=ws, lease_owner="w-1") is None
            assert await b.requeue_on_lease_expiry(run_id, workspace_id=ws, now=now) is None
            await second.commit()

        async with maker() as check:
            row = await WorkflowRunQueueRepository(check).get(run_id, workspace_id=ws)
            if winner == "heartbeat":
                assert (row.status, row.lease_owner, row.attempt) == ("leased", "w-1", 1)
                assert row.lease_expires_at > now
            else:
                assert (row.status, row.lease_owner, row.attempt) == ("queued", None, 2)
                assert row.lease_expires_at is None
    finally:
        await engine.dispose()
        _drain_pending(queue_db)


async def test_repo_resume_is_row_lock_cas_under_concurrency(queue_db):
    """03-4：真实 repo——并发恢复同一 paused 行只一方成功（FOR UPDATE + 状态等值），
    attempt 恰 +1；恢复后可被重新认领且 fencing 单调、基准随行保留。"""
    pytest.importorskip("asyncpg")
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.repositories.workflow_run_queue_repository import QueueStatusError, WorkflowRunQueueRepository

    _drain_pending(queue_db)
    engine = await _async_engine(queue_db)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    run_id = f"cas-{uuid.uuid4().hex[:8]}"
    try:
        async with maker() as seeder:
            repo = WorkflowRunQueueRepository(seeder)
            await repo.enqueue(run_id=run_id, workspace_id="ws-A", workflow_id="wf-1")
            await repo.claim(lease_owner="w-1")
            await repo.pause(
                run_id, workspace_id="ws-A", lease_owner="w-1", fencing_token=1,
                resume_hint={"runId": run_id, "nextIndex": 1},
            )
            await seeder.commit()

        async with maker() as first, maker() as second:
            resumed = await WorkflowRunQueueRepository(first).resume(run_id, workspace_id="ws-A")
            assert resumed.status == "queued" and resumed.attempt == 2  # 行锁持有、未提交
            rival = asyncio.create_task(WorkflowRunQueueRepository(second).resume(run_id, workspace_id="ws-A"))
            await asyncio.sleep(0.3)
            assert not rival.done(), "并发恢复被行锁阻塞，不与首个恢复交错"
            await first.commit()
            with pytest.raises(QueueStatusError, match="仅 paused"):
                await rival
            await second.rollback()

        async with maker() as check:
            repo = WorkflowRunQueueRepository(check)
            row = await repo.get(run_id, workspace_id="ws-A")
            assert row.status == "queued" and row.attempt == 2, "attempt 恰 +1"
            assert row.payload["resume"]["nextIndex"] == 1, "续跑基准随行保留"
            claimed = [item for item in await repo.claim(lease_owner="w-2") if item.run_id == run_id]
            assert len(claimed) == 1 and claimed[0].fencing_token == 2, "恢复后可被重新认领，令牌单调"
            done = await repo.complete(run_id, workspace_id="ws-A", lease_owner="w-2", fencing_token=2)
            assert done.status == "completed"
            await check.commit()
    finally:
        await engine.dispose()


async def test_pg_notify_is_delivered_only_after_commit(queue_db):
    """03-4 AC1 加速：真实 repo 事务内 pg_notify + 真实 LISTEN 连接——commit 后送达，
    未提交与回滚均不送达；事件覆盖入队/取消/暂停/恢复，worker 安全点收口不发。"""
    pytest.importorskip("asyncpg")
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.repositories.workflow_run_queue_repository import NOTIFY_CHANNEL, WorkflowRunQueueRepository
    from app.workers.queue_notify_listener import QueueNotifyListener

    _drain_pending(queue_db)
    run_id = f"notify-{uuid.uuid4().hex[:8]}"
    pause_id = f"notify-pause-{uuid.uuid4().hex[:8]}"
    listener = QueueNotifyListener(dsn=_async_url(queue_db, "postgresql"), backoff_min=0.05)
    listener_task = asyncio.create_task(listener.run())
    engine = await _async_engine(queue_db)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def next_notice() -> dict:
        await asyncio.wait_for(listener.wait_wake(), 5)
        listener.clear_wake()
        return json.loads(listener.last_payloads[-1])

    try:
        await _wait_until(lambda: listener.connected)
        assert listener.channel == NOTIFY_CHANNEL
        async with maker() as session:
            repo = WorkflowRunQueueRepository(session)
            await repo.enqueue(run_id=run_id, workspace_id="ws-A", workflow_id="wf-1")
            await asyncio.sleep(0.3)
            assert listener.received == 0, "NOTIFY 是事务性的：未提交不送达"
            await session.commit()
            notice = await next_notice()
            assert (notice["event"], notice["runId"], notice["workspaceId"], notice["status"]) == (
                "enqueue", run_id, "ws-A", "queued"
            )

            await repo.request_cancel(run_id, workspace_id="ws-A")  # queued → 直接终态
            await session.rollback()
            await asyncio.sleep(0.3)
            assert listener.received == 1, "回滚不送达"

            await repo.request_cancel(run_id, workspace_id="ws-A")
            await asyncio.sleep(0.2)
            assert listener.received == 1, "请求已执行但事务未提交：仍不送达"
            await session.commit()
            notice = await next_notice()
            assert (notice["event"], notice["status"]) == ("cancel", "cancelled")

            await repo.enqueue(run_id=pause_id, workspace_id="ws-A", workflow_id="wf-1")
            await session.commit()
            assert (await next_notice())["runId"] == pause_id

            await repo.claim(lease_owner="w-1")
            await session.commit()
            await repo.request_pause(pause_id, workspace_id="ws-A")  # leased → 只置标志
            await session.commit()
            notice = await next_notice()
            assert (notice["event"], notice["status"]) == ("pause", "leased")

            await repo.pause(
                pause_id, workspace_id="ws-A", lease_owner="w-1", fencing_token=1,
                resume_hint={"runId": pause_id, "nextIndex": 0},
            )
            await session.commit()
            await asyncio.sleep(0.2)
            assert listener.received == 4, "worker 安全点收口（leased→paused）不发通知——paused 行无需认领"

            await repo.resume(pause_id, workspace_id="ws-A")
            await session.commit()
            notice = await next_notice()
            assert (notice["event"], notice["status"], notice["attempt"]) == ("resume", "queued", 2)

            # 退场：恢复后的 queued 行收成终态，不给后续用例留可认领行
            await repo.claim(lease_owner="w-1")
            await repo.complete(pause_id, workspace_id="ws-A", lease_owner="w-1", fencing_token=2)
            await session.commit()
        assert [json.loads(item)["event"] for item in listener.last_payloads] == [
            "enqueue", "cancel", "enqueue", "pause", "resume"
        ]
    finally:
        await listener.stop()
        listener_task.cancel()
        await asyncio.gather(listener_task, return_exceptions=True)
        await engine.dispose()


async def test_lifecycle_request_sees_state_committed_after_its_first_read(queue_db):
    """03-4：请求方「先无锁读判合法、再行锁读受理」——行锁读必须刷新身份映射里的旧属性。
    认领恰在两次读之间提交时，暂停请求须看到 leased 只置标志，不得把执行中的行改成 paused。"""
    pytest.importorskip("asyncpg")
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository

    _drain_pending(queue_db)
    engine = await _async_engine(queue_db)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    run_id = f"stale-{uuid.uuid4().hex[:8]}"
    try:
        async with maker() as requester, maker() as holder:
            repo = WorkflowRunQueueRepository(requester)
            holder_repo = WorkflowRunQueueRepository(holder)
            await repo.enqueue(run_id=run_id, workspace_id="ws-A", workflow_id="wf-1")
            await requester.commit()
            first = await repo.get(run_id, workspace_id="ws-A")  # 请求方的无锁读
            assert first.status == "queued"

            claimed = [item for item in await holder_repo.claim(lease_owner="w-1") if item.run_id == run_id]
            await holder.commit()  # worker 在两次读之间认领并提交
            assert len(claimed) == 1

            seen = await repo.request_pause(run_id, workspace_id="ws-A")
            await requester.commit()
            assert (seen.status, seen.pause_requested, seen.lease_owner) == ("leased", True, "w-1"), (
                "行锁读按已提交的最新行判定：leased 行只置标志，不被改成 paused"
            )
            assert first.status == "leased", "身份映射中的同一对象也被刷新，调用方后续判断不被旧值误导"

            await holder_repo.cancel(run_id, workspace_id="ws-A", lease_owner="w-1", fencing_token=1)  # 退场
            await holder.commit()
    finally:
        await engine.dispose()


_E2E_SNAPSHOT = {
    "id": "wf-e2e",
    "name": "PauseResumeE2E",
    "nodes": [
        {"id": "start", "type": "start", "title": "开始", "config": {}, "enabled": True},
        {"id": "step_a", "type": "template", "title": "A", "config": {"template": "A-done"}, "enabled": True},
        {"id": "step_b", "type": "template", "title": "B",
         "config": {"template": "B:{{step_a.result}}"}, "enabled": True},
        {"id": "step_c", "type": "template", "title": "C",
         "config": {"template": "C:{{step_b.result}}"}, "enabled": True},
        {"id": "end", "type": "end", "title": "结束", "config": {"outputs": []}, "enabled": True},
    ],
    "edges": [
        {"id": "e1", "source": "start", "target": "step_a"},
        {"id": "e2", "source": "step_a", "target": "step_b"},
        {"id": "e3", "source": "step_b", "target": "step_c"},
        {"id": "e4", "source": "step_c", "target": "end"},
    ],
    "settings": {},
}


class _CountingHandler:
    """真实处理器外包一层计数；首个 step_c 调用挂起（模拟长步骤，等暂停 watcher 中止）。"""

    def __init__(self, node_type: str, inner, log: dict):
        self.node_type = node_type
        self._inner = inner
        self._log = log

    def __getattr__(self, name):
        return getattr(self._inner, name)

    async def execute(self, context):
        node_id = context.node["id"]
        self._log.setdefault("started", []).append(node_id)
        if node_id == "step_c" and self._log["started"].count("step_c") == 1:
            await asyncio.Event().wait()
        result = await self._inner.execute(context)
        self._log.setdefault("finished", []).append(node_id)
        return result


class _AsyncFactory:
    def __init__(self, maker):
        self._maker = maker

    def create_session(self):
        return self._maker()


async def test_worker_pause_resume_end_to_end_on_real_tables(queue_db, monkeypatch):
    """03-4 AC3★〔集成〕：真实 worker + 真实引擎 + 真 PG——执行中另一实例落库暂停 →
    队列 paused、活动租约数为 0、run 行 paused；恢复 → 重新认领续跑，已完成步骤不重跑，
    终态与步骤回落 run 行。"""
    pytest.importorskip("asyncpg")
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.core.nodes.registry import create_default_node_registry
    from app.models.base import Base as ModelBase
    from app.models.workflow_run import WorkflowRun, WorkflowStepRun
    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository
    from app.repositories.workflow_run_repository import WorkflowRunRepository
    from app.services import workflow_service
    from app.workers import workflow_worker as worker

    _drain_pending(queue_db)
    engine = await _async_engine(queue_db)
    tables = [WorkflowRun.__table__, WorkflowStepRun.__table__]
    async with engine.connect() as conn:
        await conn.run_sync(lambda sync_conn: ModelBase.metadata.create_all(sync_conn, tables=tables))
        await conn.commit()  # DDL 在连接的隐式事务里，不提交即随连接归还回滚
    maker = async_sessionmaker(engine, expire_on_commit=False)
    run_id = f"e2e-{uuid.uuid4().hex[:8]}"
    workspace_id = "ws-e2e"
    log: dict = {}

    def counting_registry():
        registry = create_default_node_registry()
        for node_type in ("start", "template", "end"):
            registry.register(_CountingHandler(node_type, registry.get(node_type), log))
        return registry

    async def no_model_config(session, workspace):
        return None

    monkeypatch.setattr(worker, "session_factory", _AsyncFactory(maker))
    monkeypatch.setattr(worker, "INSTANCE_ID", "wfworker-A")
    monkeypatch.setattr(worker, "PAUSE_WATCH_SECONDS", 0.05)
    monkeypatch.setattr(worker, "_load_model_config", no_model_config)
    monkeypatch.setattr(workflow_service, "create_default_node_registry", counting_registry)
    payload = {"inputText": "hello", "workflowId": "wf-e2e", "workflowSnapshot": _E2E_SNAPSHOT}
    try:
        async with maker() as session:
            await WorkflowRunRepository(session).create_with_steps(
                {"id": run_id, "workflowId": "wf-e2e", "status": "queued", "input": "hello", "steps": []},
                tenant_id=workspace_id,
            )
            queue_repo = WorkflowRunQueueRepository(session)
            await queue_repo.enqueue(
                run_id=run_id, workspace_id=workspace_id, workflow_id="wf-e2e", payload=payload
            )
            # 认领（模拟 worker tick 的 SKIP LOCKED 认领；实例 A 持租约）
            claimed = await queue_repo.claim(lease_owner="wfworker-A")
            assert [item.run_id for item in claimed] == [run_id] and claimed[0].fencing_token == 1
            await session.commit()

        # 第一段：实例 A 执行到 step_c（start/step_a/step_b 已完成），实例 B 落库暂停
        execute = asyncio.create_task(
            worker._execute_claimed(run_id, workspace_id, dict(payload), workflow_id="wf-e2e")
        )
        await _wait_until(lambda: "step_c" in log.get("started", []))
        assert log["finished"] == ["start", "step_a", "step_b"]
        async with maker() as other:  # 另一实例：独立连接 + 独立会话
            await WorkflowRunQueueRepository(other).request_pause(run_id, workspace_id=workspace_id)
            await other.commit()
        await asyncio.wait_for(execute, 20)

        async with maker() as check:
            queue_row = await WorkflowRunQueueRepository(check).get(run_id, workspace_id=workspace_id)
            run_row = await WorkflowRunRepository(check).get(run_id, tenant_id=workspace_id)
        assert queue_row.status == "paused" and queue_row.lease_owner is None
        assert _scalar(queue_db, "SELECT count(*) FROM workflow_run_queue WHERE status='leased'") == 0, (
            "暂停后队列活动租约数为 0（全表）"
        )
        hint = queue_row.payload["resume"]
        assert [step["nodeId"] for step in hint["steps"]] == ["start", "step_a", "step_b"]
        assert hint["nextIndex"] == 3
        assert run_row.status == "paused"
        assert [step["nodeId"] for step in run_row.steps] == ["start", "step_a", "step_b"]
        assert run_row.checkpoint["pauseReason"] == "user_paused"

        # 恢复：paused → queued（attempt+1）→ 任一 worker 重新认领（令牌 2）→ 续跑
        async with maker() as other:
            repo_other = WorkflowRunQueueRepository(other)
            resumed = await repo_other.resume(run_id, workspace_id=workspace_id)
            assert resumed.status == "queued" and resumed.attempt == 2
            claimed = [item for item in await repo_other.claim(lease_owner="wfworker-A") if item.run_id == run_id]
            assert len(claimed) == 1 and claimed[0].fencing_token == 2
            resumed_payload = dict(claimed[0].payload)
            await other.commit()
        assert resumed_payload["resume"]["nextIndex"] == 3, "续跑基准经队列 payload 交给续跑的 worker"

        await asyncio.wait_for(
            worker._execute_claimed(run_id, workspace_id, resumed_payload, workflow_id="wf-e2e"), 20
        )
        assert log["finished"] == ["start", "step_a", "step_b", "step_c", "end"], "已完成步骤不重跑，第三步继续"
        assert log["started"].count("step_c") == 2, "被打断的进行中步骤恢复后重跑一次"

        async with maker() as check:
            queue_row = await WorkflowRunQueueRepository(check).get(run_id, workspace_id=workspace_id)
            run_repo = WorkflowRunRepository(check)
            run_row = await run_repo.get(run_id, tenant_id=workspace_id)
            step_rows = await run_repo.list_steps(run_id)
        assert queue_row.status == "completed" and queue_row.lease_owner is None
        assert run_row.status == "succeeded"
        assert [step["nodeId"] for step in run_row.steps] == ["start", "step_a", "step_b", "step_c", "end"]
        assert all(step["status"] == "succeeded" for step in run_row.steps)
        assert step_rows == [], "step_runs 不随 update_run 回写（既有行为：步骤明细在 run.steps）"
    finally:
        async with engine.connect() as conn:
            await conn.run_sync(lambda sync_conn: ModelBase.metadata.drop_all(sync_conn, tables=tables))
            await conn.commit()
        await engine.dispose()


# ── V30-WP-03-5 durable approval：真实 repo / worker / 引擎 / 多进程重启演练（异步，隔离 schema 内真表）────

from tests.fixtures.workflow_approval_worker import (  # noqa: E402
    REPORT_PREFIX,
    STEPS_AFTER_APPROVAL,
    STEPS_BEFORE_APPROVAL,
    approval_payload,
    recording_registry,
)

APPROVAL_WORKER = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "workflow_approval_worker.py"
#: 审批挂起 checkpoint 的裁剪样本（repo 语义验证用）
WAIT_CHECKPOINT = {"runId": "wait", "approvalId": "wa-1", "nextIndex": 1, "steps": [{"nodeId": "start"}]}


async def _no_model_config(session, workspace):
    return None


@asynccontextmanager
async def _run_tables(queue_db, monkeypatch, audit: list[dict]):
    """按模型元数据建出 ``workflow_runs`` / ``workflow_step_runs`` 真表（隔离 schema 内），并把审计写入
    记到 ``audit``（schema 内没有 audit_logs 及其外键表）。"""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.base import Base as ModelBase
    from app.models.workflow_run import WorkflowRun, WorkflowStepRun
    from app.services import identity_service

    async def _record(session, *, workspace_id, actor_id, action, resource_type, resource_id=None, metadata=None):
        audit.append({"action": action, "resourceId": resource_id, "metadata": metadata or {}})

    monkeypatch.setattr(identity_service, "append_audit_log", _record)
    _drain_pending(queue_db)
    engine = await _async_engine(queue_db)
    tables = [WorkflowRun.__table__, WorkflowStepRun.__table__]
    async with engine.connect() as conn:
        await conn.run_sync(lambda sync_conn: ModelBase.metadata.create_all(sync_conn, tables=tables))
        await conn.commit()  # DDL 在连接的隐式事务里，不提交即随连接归还回滚
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        async with engine.connect() as conn:
            await conn.run_sync(lambda sync_conn: ModelBase.metadata.drop_all(sync_conn, tables=tables))
            await conn.commit()
        await engine.dispose()


def _wire_worker(monkeypatch, maker, instance: str, log: dict):
    """把真实 worker 接到隔离 schema 的会话工厂上（与离线端到端同款接线）。"""
    from app.services import workflow_service
    from app.workers import workflow_worker as worker

    monkeypatch.setattr(worker, "session_factory", _AsyncFactory(maker))
    monkeypatch.setattr(worker, "INSTANCE_ID", instance)
    monkeypatch.setattr(worker, "_load_model_config", _no_model_config)
    monkeypatch.setattr(workflow_service, "create_default_node_registry", lambda: recording_registry(log))
    return worker


async def _seed_approval_run(maker, run_id: str, workspace_id: str) -> None:
    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository
    from app.repositories.workflow_run_repository import WorkflowRunRepository

    async with maker() as session:
        await WorkflowRunRepository(session).create_with_steps(
            {"id": run_id, "workflowId": "wf-approval", "status": "queued", "input": "hello", "steps": []},
            tenant_id=workspace_id,
        )
        await WorkflowRunQueueRepository(session).enqueue(
            run_id=run_id, workspace_id=workspace_id, workflow_id="wf-approval", payload=approval_payload()
        )
        await session.commit()


async def _claim_run(maker, run_id: str, instance: str) -> dict:
    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository

    async with maker() as session:
        claimed = [
            row for row in await WorkflowRunQueueRepository(session).claim(lease_owner=instance) if row.run_id == run_id
        ]
        assert len(claimed) == 1, "目标 run 可认领"
        claim = {"payload": dict(claimed[0].payload), "token": claimed[0].fencing_token}
        await session.commit()
    return claim


async def _read_run(maker, run_id: str, workspace_id: str) -> tuple:
    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository
    from app.repositories.workflow_run_repository import WorkflowRunRepository

    async with maker() as check:
        queue_row = await WorkflowRunQueueRepository(check).get(run_id, workspace_id=workspace_id)
        run_row = await WorkflowRunRepository(check).get(run_id, tenant_id=workspace_id)
    return queue_row, run_row


def _rewind_approval(queue_db, run_id: str) -> None:
    """模拟时间越过审批截止：run 行截止时间与队列唤醒点（同源）一起拨到过去。"""
    with psycopg.connect(queue_db["dsn"], autocommit=True, options=f"-c search_path={SCHEMA},pg_catalog") as conn:
        conn.execute(
            "UPDATE workflow_runs SET approval_expires_at = now() - interval '1 minute' WHERE id = %s", (run_id,)
        )
        conn.execute(
            "UPDATE workflow_run_queue SET wake_at = now() - interval '1 minute' WHERE run_id = %s", (run_id,)
        )


def _spawn_approval_worker(role: str, request: dict, *, exit_code: int = 0) -> dict | None:
    """起一个独立进程（worker 或 API 片段）：连接参数经 stdin 传入（DSN 不进命令行），结果取
    stdout 的 ``@@REPORT@@`` 行。子进程与本进程只经 PostgreSQL 交换状态。"""
    backend_dir = str(APPROVAL_WORKER.parents[2])
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join(filter(None, [backend_dir, os.environ.get("PYTHONPATH")])),
        PYTHONIOENCODING="utf-8",
    )
    completed = subprocess.run(
        [sys.executable, str(APPROVAL_WORKER), role],
        cwd=backend_dir,
        env=env,
        input=json.dumps(request),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert completed.returncode == exit_code, completed.stderr[-3000:]
    if exit_code:
        return None
    reports = [line for line in completed.stdout.splitlines() if line.startswith(REPORT_PREFIX)]
    assert len(reports) == 1, completed.stdout[-2000:]
    return json.loads(reports[0][len(REPORT_PREFIX):])


async def test_repo_durable_wait_semantics_and_notify_delivery(queue_db):
    """03-5：真实 repo——wake_at 未到不认领；fenced 释放后活动租约数 0；令牌被抢占的释放被拒；批准即
    认领且不得被到期扫描判过期；拒绝 / 到期收口；waiting_approval / approval_approved /
    approval_rejected / approval_expired 四类通知随 commit 送达真实 LISTEN 连接。"""
    pytest.importorskip("asyncpg")
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.repositories.workflow_run_queue_repository import (
        NOTIFY_CHANNEL,
        QueueStatusError,
        WorkflowRunQueueRepository,
    )
    from app.workers.queue_notify_listener import QueueNotifyListener

    _drain_pending(queue_db)
    tag = uuid.uuid4().hex[:8]
    ids = {name: f"dw-{name}-{tag}" for name in ("wait", "plain", "reject", "expire")}
    wake_at = datetime.now(UTC) + timedelta(minutes=15)
    listener = QueueNotifyListener(dsn=_async_url(queue_db, "postgresql"), backoff_min=0.05)
    listener_task = asyncio.create_task(listener.run())
    engine = await _async_engine(queue_db)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    def events(run_id: str) -> list[str]:
        return [json.loads(item)["event"] for item in listener.last_payloads if json.loads(item)["runId"] == run_id]

    async def until_events(run_id: str, count: int) -> list[str]:
        await _wait_until(lambda: len(events(run_id)) >= count)
        return events(run_id)

    try:
        await _wait_until(lambda: listener.connected)
        assert listener.channel == NOTIFY_CHANNEL
        async with maker() as session:
            repo = WorkflowRunQueueRepository(session)
            await repo.enqueue(run_id=ids["wait"], workspace_id="ws-A", workflow_id="wf-1", wake_at=wake_at)
            await repo.enqueue(run_id=ids["plain"], workspace_id="ws-A", workflow_id="wf-1")
            await session.commit()

            claimed = [row for row in await repo.claim(lease_owner="w-1") if row.run_id in ids.values()]
            assert [row.run_id for row in claimed] == [ids["plain"]], "wake_at 未到的行不参与认领"
            await session.commit()

            # 唤醒点到期被认领（唤醒点随认领消费）→ fenced 释放：租约释放、基准随行
            claimed = [
                row for row in await repo.claim(lease_owner="w-1", now=wake_at + timedelta(seconds=1))
                if row.run_id == ids["wait"]
            ]
            assert len(claimed) == 1 and claimed[0].fencing_token == 1 and claimed[0].wake_at is None
            released = await repo.set_wake_at(
                ids["wait"], workspace_id="ws-A", lease_owner="w-1", fencing_token=1,
                wake_at=wake_at, resume_hint=WAIT_CHECKPOINT,
            )
            await session.commit()
            assert released.status == "queued" and released.lease_owner is None
            assert released.payload["resume"] == WAIT_CHECKPOINT
            assert _scalar(
                queue_db, f"SELECT count(*) FROM workflow_run_queue WHERE run_id='{ids['wait']}' AND status='leased'"
            ) == 0, "释放后该 run 的活动租约数为 0"

            # 令牌被抢占：w-2 重新认领（令牌 2）后，w-1（令牌 1）的释放被拒，新持有者的租约不被覆盖
            reclaimed = [
                row for row in await repo.claim(lease_owner="w-2", now=wake_at + timedelta(seconds=1))
                if row.run_id == ids["wait"]
            ]
            assert len(reclaimed) == 1 and reclaimed[0].fencing_token == 2
            with pytest.raises(QueueStatusError, match="fencing"):
                await repo.set_wake_at(
                    ids["wait"], workspace_id="ws-A", lease_owner="w-1", fencing_token=1, wake_at=wake_at
                )
            released = await repo.set_wake_at(
                ids["wait"], workspace_id="ws-A", lease_owner="w-2", fencing_token=2,
                wake_at=wake_at, resume_hint=WAIT_CHECKPOINT,
            )
            await session.commit()
            assert await until_events(ids["wait"], 3) == ["enqueue", "waiting_approval", "waiting_approval"]

            # 批准：清唤醒点立即可认领；到期扫描不得把已批准的行判过期
            woken = await repo.clear_wake_at(ids["wait"], workspace_id="ws-A", approved_approval_id="wa-1")
            await session.commit()
            assert woken.wake_at is None and woken.payload["approvedApprovalId"] == "wa-1"
            with pytest.raises(QueueStatusError, match="仅唤醒点已到"):
                await repo.mark_expired(
                    ids["wait"], workspace_id="ws-A", fencing_token=woken.fencing_token,
                    now=wake_at + timedelta(minutes=1),
                )
            resumed = [row for row in await repo.claim(lease_owner="w-3") if row.run_id == ids["wait"]]
            assert len(resumed) == 1, "批准后立即可被任一 worker 认领"
            await repo.complete(
                ids["wait"], workspace_id="ws-A", lease_owner="w-3", fencing_token=resumed[0].fencing_token
            )
            await session.commit()

            await repo.enqueue(run_id=ids["reject"], workspace_id="ws-A", workflow_id="wf-1", wake_at=wake_at)
            await repo.enqueue(run_id=ids["expire"], workspace_id="ws-A", workflow_id="wf-1", wake_at=wake_at)
            await session.commit()
            closed = await repo.cancel_wait(ids["reject"], workspace_id="ws-A", reason="approval rejected")
            due = [row.run_id for row in await repo.expired_waits(now=wake_at + timedelta(seconds=1))]
            assert ids["expire"] in due and ids["reject"] not in due, "到期巡检候选：仅仍在等待的到期行"
            expired = await repo.mark_expired(
                ids["expire"], workspace_id="ws-A", fencing_token=0, reason="approval timed out",
                now=wake_at + timedelta(seconds=1),
            )
            await session.commit()
            assert (closed.status, expired.status) == ("cancelled", "expired")

        assert await until_events(ids["wait"], 4) == [
            "enqueue", "waiting_approval", "waiting_approval", "approval_approved"
        ]
        assert await until_events(ids["reject"], 2) == ["enqueue", "approval_rejected"]
        assert await until_events(ids["expire"], 2) == ["enqueue", "approval_expired"]
    finally:
        await listener.stop()
        listener_task.cancel()
        await asyncio.gather(listener_task, return_exceptions=True)
        await engine.dispose()


async def test_durable_approval_park_approve_resume_end_to_end_on_real_tables(queue_db, monkeypatch):
    """03-5 AC1/AC2〔集成〕：真实 worker + 真实引擎 + 真 PG——执行到审批节点落库释放（活动租约数 0、
    run 行 waiting_approval）；独立会话受理批准 → 另一 worker 经真实 tick 认领 → 经 checkpoint 续跑
    至终态，审批前已完成步骤不重跑。"""
    pytest.importorskip("asyncpg")
    from app.services import workflow_service

    audit: list[dict] = []
    async with _run_tables(queue_db, monkeypatch, audit) as maker:
        run_id = f"apv-{uuid.uuid4().hex[:8]}"
        workspace_id = "ws-approval"
        log: dict = {}
        await _seed_approval_run(maker, run_id, workspace_id)
        worker_a = _wire_worker(monkeypatch, maker, "wfworker-A", log)
        claim = await _claim_run(maker, run_id, "wfworker-A")
        assert claim["token"] == 1
        await worker_a._execute_claimed(run_id, workspace_id, claim["payload"], workflow_id="wf-approval")

        queue_row, run_row = await _read_run(maker, run_id, workspace_id)
        assert queue_row.status == "queued" and queue_row.lease_owner is None
        assert queue_row.wake_at == run_row.approval_expires_at, "唤醒点 = 审批截止时间（同源）"
        assert _scalar(queue_db, "SELECT count(*) FROM workflow_run_queue WHERE status='leased'") == 0, (
            "到达审批节点后队列活动租约数为 0（全表）"
        )
        assert run_row.status == "waiting_approval" and run_row.approval_status == "pending"
        assert queue_row.payload["resume"]["approvalId"] == run_row.approval_id
        assert queue_row.payload["resume"]["nextIndex"] == 2
        assert log["started"] == STEPS_BEFORE_APPROVAL

        async with maker() as api:
            result = await workflow_service.resume_workflow_run(
                session=api, run_id=run_id, workspace_id=workspace_id, actor_user_id="u-1",
                approval_id=run_row.approval_id, decision="approve",
            )
            await api.commit()
        assert result["status"] == "queued" and result["approvalStatus"] == "approved"

        worker_b = _wire_worker(monkeypatch, maker, "wfworker-B", log)
        assert await asyncio.wait_for(worker_b.run_worker_tick(), 30) == 1, "真实 tick：认领已批准的等待行并续跑"
        assert log["started"] == STEPS_BEFORE_APPROVAL + STEPS_AFTER_APPROVAL, "审批前已完成步骤不重跑"
        queue_row, run_row = await _read_run(maker, run_id, workspace_id)
        assert queue_row.status == "completed" and queue_row.lease_owner is None and queue_row.wake_at is None
        assert run_row.status == "succeeded" and run_row.approval_status == "approved"
        expected = [(node, "succeeded") for node in STEPS_BEFORE_APPROVAL + STEPS_AFTER_APPROVAL]
        assert [(step["nodeId"], step["status"]) for step in run_row.steps] == expected
        assert audit == [], "worker 续跑不产生审计事件"


async def test_durable_approval_expiry_sweep_and_claim_fallback_on_real_tables(queue_db, monkeypatch):
    """03-5 AC4〔集成〕：到期扫描（tick）与认领兜底（到期行先于扫描被认领）均收口 expired——队列行
    expired、run 行 expired、审计在案、不重入引擎；过期后受理批准被拒。"""
    pytest.importorskip("asyncpg")
    from app.services import workflow_service

    audit: list[dict] = []
    async with _run_tables(queue_db, monkeypatch, audit) as maker:
        workspace_id = "ws-expiry"
        tag = uuid.uuid4().hex[:8]
        sweep_id, late_id = f"exp-sweep-{tag}", f"exp-late-{tag}"
        for run_id in (sweep_id, late_id):
            await _seed_approval_run(maker, run_id, workspace_id)
        log: dict = {}
        worker_a = _wire_worker(monkeypatch, maker, "wfworker-A", log)
        assert await asyncio.wait_for(worker_a.run_worker_tick(), 30) == 2, "两行均执行到审批节点并落库释放"
        assert sorted(log["started"]) == sorted(STEPS_BEFORE_APPROVAL * 2)
        assert _scalar(queue_db, "SELECT count(*) FROM workflow_run_queue WHERE status='leased'") == 0

        # 认领兜底：late 行到期（尚未扫描）即被认领——不重入引擎，本次认领直接收口 expired
        _rewind_approval(queue_db, late_id)
        log.clear()
        worker_b = _wire_worker(monkeypatch, maker, "wfworker-B", log)
        claim = await _claim_run(maker, late_id, "wfworker-B")
        await worker_b._execute_claimed(late_id, workspace_id, claim["payload"], workflow_id="wf-approval")
        queue_row, run_row = await _read_run(maker, late_id, workspace_id)
        assert queue_row.status == "expired" and queue_row.lease_owner is None
        assert run_row.status == "expired" and run_row.approval_status == "expired"

        # 到期扫描：sweep 行到期后由下一 tick 收口（先于认领）
        _rewind_approval(queue_db, sweep_id)
        assert await asyncio.wait_for(worker_b.run_worker_tick(), 30) == 0, "到期行被扫描收口，无可认领行"
        queue_row, run_row = await _read_run(maker, sweep_id, workspace_id)
        assert queue_row.status == "expired" and run_row.status == "expired"
        assert log.get("started") is None, "两条过期路径都不重入引擎"
        assert [entry["action"] for entry in audit] == ["workflow.run_approval_expired"] * 2
        assert sorted(entry["resourceId"] for entry in audit) == sorted([sweep_id, late_id])

        async with maker() as api:
            with pytest.raises(workflow_service.WorkflowApprovalExpiredError):
                await workflow_service.resume_workflow_run(
                    session=api, run_id=sweep_id, workspace_id=workspace_id, actor_user_id="u-1",
                    approval_id=run_row.approval_id, decision="approve",
                )
            await api.rollback()


async def test_restart_drill_worker_and_api_processes_resume_after_approval(queue_db, monkeypatch):
    """03-5 AC2★〔演练〕真·多进程：worker 进程 1 执行到审批节点后落库释放并退出；API 进程受理批准后
    退出；worker 进程 2（全新进程）认领续跑至终态。三个进程只经 PostgreSQL 交换状态——重启 worker 与
    API 后批准仍可续跑，审批前已完成步骤不重跑。"""
    pytest.importorskip("asyncpg")
    async with _run_tables(queue_db, monkeypatch, []) as maker:
        run_id = f"drill-{uuid.uuid4().hex[:8]}"
        workspace_id = "ws-drill"
        await _seed_approval_run(maker, run_id, workspace_id)
        base = {
            "url": _async_url(queue_db, "postgresql+asyncpg"),
            "searchPath": SCHEMA,
            "runId": run_id,
            "workspaceId": workspace_id,
            "workflowId": "wf-approval",
            "actorUserId": "u-1",
        }

        first = _spawn_approval_worker("run", {**base, "instance": "wfworker-drill-1"})
        assert first["claimed"] is True
        assert (first["queueStatus"], first["runStatus"]) == ("queued", "waiting_approval")
        assert first["started"] == STEPS_BEFORE_APPROVAL, "worker 进程 1：执行到审批节点后落库释放"
        assert first["wakeAt"] is not None
        assert _scalar(queue_db, "SELECT count(*) FROM workflow_run_queue WHERE status='leased'") == 0

        approved = _spawn_approval_worker("approve", base)
        assert (approved["runStatus"], approved["approvalStatus"]) == ("queued", "approved")
        assert approved["pid"] != first["pid"], "受理批准的是另一个进程（API）"

        second = _spawn_approval_worker("run", {**base, "instance": "wfworker-drill-2"})
        assert second["pid"] not in {first["pid"], approved["pid"]}, "续跑的是全新 worker 进程"
        assert (second["claimed"], second["queueStatus"], second["runStatus"]) == (True, "completed", "succeeded")
        assert second["started"] == STEPS_AFTER_APPROVAL, "重启后续跑：审批前已完成步骤不重跑"
        assert second["fencingToken"] == 2, "续跑是一次新的认领（令牌单调）"

        queue_row, run_row = await _read_run(maker, run_id, workspace_id)
        assert queue_row.status == "completed" and queue_row.lease_owner is None
        assert run_row.status == "succeeded" and run_row.approval_status == "approved"
        expected = [(node, "succeeded") for node in STEPS_BEFORE_APPROVAL + STEPS_AFTER_APPROVAL]
        assert [(step["nodeId"], step["status"]) for step in run_row.steps] == expected




async def test_scheduled_admission_is_atomic_and_concurrent_ticks_create_one_run(queue_db, monkeypatch):
    """Use real row locks and rollback across the schedule, run and queue tables."""
    from sqlalchemy import func, select

    from app.config import settings
    from app.models.base import Base
    from app.models.identity import User, Workspace
    from app.models.workflow import Workflow, WorkflowEdge, WorkflowNode
    from app.models.workflow_run import WorkflowRun
    from app.models.workflow_run_queue import WorkflowRunQueue
    from app.models.workflow_schedule import WorkflowSchedule
    from app.repositories.workflow_run_queue_repository import WorkflowRunQueueRepository
    from app.services import workflow_schedule_service as schedules

    workspace_id = "ws-schedule-pg"
    workflow_id = "wf-schedule-pg"
    schedule_id = "schedule-pg"
    due = datetime.now(UTC) - timedelta(seconds=1)
    tables = [m.__table__ for m in (User, Workspace, Workflow, WorkflowNode, WorkflowEdge, WorkflowSchedule)]
    monkeypatch.setattr(settings, "workflow_execution_mode", "queued")

    async with _run_tables(queue_db, monkeypatch, []) as maker:
        engine = maker.kw["bind"]
        async with engine.begin() as connection:
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=tables))
        try:
            async with maker.begin() as session:
                session.add(Workspace(id=workspace_id, name="Schedule test", slug=workspace_id))
                session.add(Workflow(id=workflow_id, tenant_id=workspace_id, name="Read-only fixture"))
                await session.flush()
                session.add(
                    WorkflowSchedule(
                        id=schedule_id, workspace_id=workspace_id, workflow_id=workflow_id,
                        name="Schedule", interval_minutes=15, schedule_type="interval",
                        timezone="UTC", next_run_at=due, inputs={"region": "east"},
                    )
                )
            monkeypatch.setattr(schedules, "session_factory", _AsyncFactory(maker))

            async def check_rows():
                async with maker() as session:
                    row = await session.get(WorkflowSchedule, schedule_id)
                    runs = await session.scalar(
                        select(func.count()).select_from(WorkflowRun).where(WorkflowRun.workflow_id == workflow_id)
                    )
                    queue = list(
                        (await session.scalars(
                            select(WorkflowRunQueue).where(WorkflowRunQueue.workflow_id == workflow_id)
                        )).all()
                    )
                    return row, runs, queue

            now = due + timedelta(seconds=1)
            async with maker.begin() as locker:
                await locker.scalar(
                    select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id).with_for_update()
                )
                assert await asyncio.wait_for(schedules.run_due_schedules_once(now), timeout=5) == 0

            enqueue = WorkflowRunQueueRepository.enqueue

            async def fail_after_writes(self, **kwargs):
                await enqueue(self, **kwargs)
                raise RuntimeError("synthetic failure before admission commit")

            with monkeypatch.context() as patch:
                patch.setattr(WorkflowRunQueueRepository, "enqueue", fail_after_writes)
                assert await schedules.run_due_schedules_once(now) == 0
            row, runs, queue = await check_rows()
            assert row.next_run_at == due and row.last_run_id is None
            assert runs == 0 and queue == []

            first, second = await asyncio.wait_for(
                asyncio.gather(schedules.run_due_schedules_once(now), schedules.run_due_schedules_once(now)),
                timeout=10,
            )
            assert sorted((first, second)) == [0, 1]
            row, runs, queue = await check_rows()
            assert row.next_run_at == now + timedelta(minutes=15)
            assert runs == 1 and len(queue) == 1
            assert row.last_run_id == queue[0].run_id and queue[0].status == "queued"
            assert queue[0].payload["inputVariables"] == {"region": "east"}
        finally:
            async with engine.begin() as connection:
                await connection.run_sync(lambda conn: Base.metadata.drop_all(conn, tables=tables))


def _surface_workflow() -> dict:
    """Read-only synthetic work: four callers can verify their own output without any model."""
    return {
        "id": "wf-matrix", "name": "Published",
        "nodes": [
            {"id": "start", "type": "start", "title": "Start", "enabled": True,
             "config": {"variables": [{"id": "topic", "type": "paragraph", "required": True}]}},
            {"id": "hook", "type": "webhook", "title": "Hook", "enabled": True, "config": {}},
            {"id": "end", "type": "end", "title": "End", "enabled": True,
             "config": {"outputs": [{"variable": "answer", "value": "{{start.topic}}"}]}},
        ],
        "edges": [
            {"id": "e-start", "source": "start", "target": "end"},
            {"id": "e-hook", "source": "hook", "target": "end"},
        ],
    }


async def _publish_surface_fixture(maker, workspace_id, now):
    from app.models.identity import Workspace
    from app.models.workflow_schedule import WorkflowSchedule
    from app.repositories.workflow_repository import WorkflowRepository
    from app.services.workflow_tool_api_key_service import WorkflowToolApiKeyService
    from app.services.workflow_tool_service import WorkflowToolService

    snapshot = _surface_workflow()
    async with maker.begin() as session:
        session.add(Workspace(id=workspace_id, name="Queue matrix", slug=workspace_id))
        await WorkflowRepository(session).upsert_definition(snapshot, tenant_id=workspace_id)
        service = WorkflowToolService(session)
        preview = await service.preview(workspace_id, snapshot["id"])
        tool = await service.publish(
            workspace_id, snapshot["id"], tool_key="matrix", display_name="Matrix", description="Matrix",
            actor_user_id=None, expected_source_hash=preview["sourceWorkflowHash"], api_enabled=True,
        )
        api_key, secret = await WorkflowToolApiKeyService(session).create(
            workspace_id=workspace_id, workflow_tool_id=tool.id, name="Fixture", actor_user_id=None
        )
        session.add(WorkflowSchedule(
            id="matrix-schedule", workspace_id=workspace_id, workflow_id=snapshot["id"],
            name="Schedule", interval_minutes=15, schedule_type="interval", timezone="UTC",
            next_run_at=now, inputs={"topic": "scheduled"},
        ))
    # Change the draft, not the publication. Only non-published callers should see the new name.
    async with maker.begin() as session:
        await WorkflowRepository(session).upsert_definition({**snapshot, "name": "Draft"}, tenant_id=workspace_id)
    return tool.id, tool.active_revision_id, preview["sourceWorkflowHash"], api_key.id, secret


async def test_four_surfaces_two_workers(queue_db, monkeypatch):
    """03-6 AC1: real admission, two independent worker processes, results and audit. Not an 8h soak."""
    import httpx
    from fastapi import FastAPI
    from sqlalchemy import func, select

    from app.api.v1 import workflow_external
    from app.config import settings
    from app.core.agent.tools.registry import AgentToolRegistry
    from app.core.agent.tools.workflow import register_workflow_tools
    from app.models.base import Base
    from app.models.identity import AuditLog, User, Workspace
    from app.models.model_config import ModelConfig
    from app.models.workflow import Workflow, WorkflowEdge, WorkflowNode
    from app.models.workflow_run import WorkflowRun
    from app.models.workflow_run_queue import WorkflowRunQueue
    from app.models.workflow_schedule import WorkflowSchedule
    from app.models.workflow_tool import WorkflowTool, WorkflowToolRevision
    from app.models.workflow_tool_api_key import WorkflowToolApiKey
    from app.services import identity_service, workflow_service, workflow_tool_service
    from app.services import workflow_schedule_service as schedules

    workspace_id = "ws-matrix"
    now = datetime.now(UTC)
    tables = [m.__table__ for m in (
        User, Workspace, AuditLog, ModelConfig, Workflow, WorkflowNode, WorkflowEdge, WorkflowSchedule,
        WorkflowTool, WorkflowToolRevision, WorkflowToolApiKey,
    )]
    monkeypatch.setattr(settings, "workflow_execution_mode", "queued")
    monkeypatch.setattr(settings, "workflow_published_wait_seconds", 90)
    monkeypatch.setattr(identity_service, "send_audit_alert", lambda **kwargs: None)
    monkeypatch.setattr(workflow_external, "append_audit_log", identity_service.append_audit_log)
    async with _run_tables(queue_db, monkeypatch, []) as maker:
        engine = maker.kw["bind"]
        async with engine.begin() as connection:
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=tables))
        for module in (workflow_service, workflow_tool_service, workflow_external, schedules):
            monkeypatch.setattr(module, "session_factory", _AsyncFactory(maker))
        tasks = []
        try:
            tool_id, revision_id, source_hash, key_id, secret = await _publish_surface_fixture(maker, workspace_id, now)
            app = FastAPI()
            app.include_router(workflow_external.router, prefix="/api/v1/external")

            async def webhook():
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    return await client.post(
                        f"/api/v1/external/workflow-apps/{tool_id}/webhook",
                        headers={"x-api-key": secret}, json={"topic": "hooked"},
                    )

            async def published_tool():
                async with maker() as caller:
                    service = workflow_tool_service.WorkflowToolService(caller)
                    tool = await service.get_by_id(workspace_id, tool_id)
                    definition = service.build_tool_definition(tool, revision_id=revision_id)
                    registry = AgentToolRegistry()
                    registry.register(definition)
                    return await registry.execute(definition.name, {"topic": "published"}, caller)

            assert await schedules.run_due_schedules_once(now) == 1
            registry = AgentToolRegistry()
            register_workflow_tools(registry)
            agent = await registry.execute(
                "run_workflow", {"workflow_id": "wf-matrix", "inputText": "agent"},
                runtime_context={"workspace_id": workspace_id},
            )
            assert agent.ok and agent.data["status"] == "queued" and not agent.data["completed"]
            tasks = [asyncio.create_task(webhook()), asyncio.create_task(published_tool())]
            async with asyncio.timeout(15):
                while True:
                    async with maker() as check:
                        rows = list(await check.scalars(
                            select(WorkflowRunQueue).where(WorkflowRunQueue.workspace_id == workspace_id)
                        ))
                    if len(rows) == 4:
                        break
                    for task in tasks:
                        if task.done():
                            pytest.fail(f"Caller returned before worker admission: {task.result()!r}")
                    await asyncio.sleep(0.05)
            assert all(r.status == "queued" and r.attempt == 0 for r in rows)
            assert all(secret not in json.dumps(r.payload) for r in rows)
            async with maker() as check:
                admission = (await check.scalars(select(AuditLog))).one()
                assert admission.action == "workflow.app_webhook_queued"
                assert admission.metadata_["apiKeyId"] == key_id
                assert (await check.get(WorkflowToolApiKey, key_id)).last_used_at is not None
                schedule_id = (await check.get(WorkflowSchedule, "matrix-schedule")).last_run_id

            base = {"url": _async_url(queue_db, "postgresql+asyncpg"), "searchPath": SCHEMA}
            reports = await asyncio.gather(*(
                asyncio.to_thread(_spawn_approval_worker, "surface-tick", {**base, "instance": f"matrix-{i}"})
                for i in (1, 2)
            ))
            assert len({r["pid"] for r in reports}) == 2 and all(r["claimed"] == 2 for r in reports)
            response, published = await asyncio.gather(*tasks)
            assert response.status_code == 200, response.text
            hook = response.json()
            assert published.ok and published.data["outputs"]["answer"] == "published"
            assert hook["outputs"]["answer"] == "hooked"
            assert hook["revisionId"] == published.data["revisionId"] == revision_id
            assert admission.metadata_["runId"] == hook["runId"]
            expected = {
                schedule_id: ("schedule", "scheduled", False),
                agent.data["runId"]: ("workflow_tool", "agent", False),
                hook["runId"]: ("webhook", "hooked", True),
                published.data["runId"]: ("workflow_tool", "published", True),
            }
            assert len(expected) == 4 and {r.run_id for r in rows} == set(expected)
            for run_id, (source, answer, pinned) in expected.items():
                queued, run = await _read_run(maker, run_id, workspace_id)
                assert queued.status == "completed" and queued.attempt == queued.fencing_token == 1
                assert queued.lease_owner is None and queued.lease_expires_at is None
                assert queued.payload.get("publishedRevisionId") == (revision_id if pinned else None)
                assert run.status == "succeeded" and run.invocation_source == source
                assert run.workflow_name == ("Published" if pinned else "Draft")
                assert (run.workflow_hash == source_hash) == pinned
                assert json.loads(run.output)["answer"] == answer
                assert [step["type"] for step in run.steps].count("end") == 1
            async with maker() as check:
                assert await check.scalar(select(func.count()).select_from(WorkflowRun)) == 4
                outcome = (await check.scalars(
                    select(AuditLog).where(AuditLog.action == "workflow.app_webhook_called")
                )).one()
                assert outcome.metadata_["runId"] == hook["runId"] and outcome.metadata_["status"] == "succeeded"
                summary, = await schedules.WorkflowScheduleService(check).list_summaries(workspace_id, "wf-matrix")
                assert summary["lastRunId"] == schedule_id and summary["lastStatus"] == "succeeded"
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            async with engine.begin() as connection:
                await connection.run_sync(lambda conn: Base.metadata.drop_all(conn, tables=tables))


async def test_worker_hard_exit_before_execution_then_recovery(queue_db, monkeypatch):
    """Isolated short crash drill: only a claim known not to have executed is replayed."""
    await _run_recovery_probe(queue_db, monkeypatch, fault=True)


async def test_worker_healthy_probe_for_soak(queue_db, monkeypatch):
    """Periodic no-fault probe for the isolated soak; run using the marked harness."""
    if os.environ.get("QIANZHI_QUEUE_SOAK_REPORT") != "1":
        pytest.skip("Run with the isolated workflow queue soak harness")
    await _run_recovery_probe(queue_db, monkeypatch, fault=False)


async def _run_recovery_probe(queue_db, monkeypatch, *, fault: bool):
    import time

    from sqlalchemy import func, select

    from app.models.workflow_run import WorkflowRun
    from app.repositories.workflow_run_queue_repository import QueueStatusError, WorkflowRunQueueRepository
    from app.repositories.workflow_run_repository import WorkflowRunRepository

    started = time.monotonic()
    run_id, workspace_id = f"queue-soak-{uuid.uuid4().hex}", "ws-short-crash-drill"
    snapshot = _surface_workflow()
    snapshot["nodes"] = [node for node in snapshot["nodes"] if node["id"] != "hook"]
    snapshot["edges"] = [edge for edge in snapshot["edges"] if edge["source"] != "hook"]
    payload = {
        "inputText": "", "inputVariables": {"topic": "recovered"}, "workflowSnapshot": snapshot,
        "invocationSource": "queued", "workflowId": "wf-matrix",
    }
    async with _run_tables(queue_db, monkeypatch, []) as maker:
        async with maker.begin() as session:
            await WorkflowRunRepository(session).create_with_steps(
                {"id": run_id, "workflowId": "wf-matrix", "status": "queued", "input": "", "steps": []},
                tenant_id=workspace_id,
            )
            await WorkflowRunQueueRepository(session).enqueue(
                run_id=run_id, workspace_id=workspace_id, workflow_id="wf-matrix", payload=payload
            )
        base = {"url": _async_url(queue_db, "postgresql+asyncpg"), "searchPath": SCHEMA,
                "runId": run_id, "workspaceId": workspace_id}
        lease_wait_seconds = None
        if fault:
            crashed = await asyncio.to_thread(
                _spawn_approval_worker, "recovery-tick",
                {**base, "instance": "before-execution", "crashBeforeExecution": True}, exit_code=74,
            )
            assert crashed is None
            row, run = await _read_run(maker, run_id, workspace_id)
            assert row.status == "leased" and row.lease_owner == "before-execution"
            assert row.attempt == 1 and row.fencing_token == 1 and run.status == "queued"
            assert not run.steps

            lease_wait_started = time.monotonic()
            with _connect(queue_db) as clock:
                await _wait_until(lambda: clock.execute(
                    "SELECT lease_expires_at < clock_timestamp() FROM workflow_run_queue WHERE run_id=%s",
                    (run_id,),
                ).fetchone()[0])
            lease_wait_seconds = round(time.monotonic() - lease_wait_started, 3)
        recovery = await asyncio.to_thread(
            _spawn_approval_worker, "recovery-tick", {**base, "instance": "healthy-worker"},
        )
        assert recovery["claimed"] == 1
        assert recovery["started"] == recovery["finished"] == ["start", "end"]
        row, run = await _read_run(maker, run_id, workspace_id)
        expected_attempt, expected_fence = (3, 2) if fault else (1, 1)
        assert row.status == "completed" and (row.attempt, row.fencing_token) == (expected_attempt, expected_fence)
        assert row.lease_owner is None and row.lease_expires_at is None
        assert run.status == "succeeded" and json.loads(run.output)["answer"] == "recovered"

        async with maker() as session:
            if fault:
                with pytest.raises(QueueStatusError, match="fencing"):
                    await WorkflowRunQueueRepository(session).complete(
                        run_id, workspace_id=workspace_id, lease_owner="before-execution", fencing_token=1,
                    )
                await session.rollback()
            assert await session.scalar(select(func.count()).select_from(WorkflowRun)) == 1
            assert [step["type"] for step in run.steps] == ["start", "end"]

        drained = await asyncio.to_thread(
            _spawn_approval_worker, "recovery-tick", {**base, "instance": "after-terminal"},
        )
        assert drained["claimed"] == 0 and drained["started"] == []
        final_row, final_run = await _read_run(maker, run_id, workspace_id)
        assert final_row.status == "completed" and final_row.attempt == expected_attempt
        assert final_row.lease_owner is None and final_row.lease_expires_at is None
        assert final_run.output == run.output
        if os.environ.get("QIANZHI_QUEUE_SOAK_REPORT") == "1":
            print("@@QUEUE_SOAK@@" + json.dumps({
                "runId": run_id,
                "fault": "after-claim-before-execution" if fault else None,
                "crashedExitCode": 74 if fault else None,
                "workerPid": recovery["pid"],
                "leaseWaitSeconds": lease_wait_seconds,
                "elapsedSeconds": round(time.monotonic() - started, 3),
                "terminalStatus": final_run.status,
                "attempt": final_row.attempt,
                "fencingToken": final_row.fencing_token,
                "inertEndExecutions": recovery["finished"].count("end"),
                "leasedRows": 0,
            }), flush=True)


async def test_guarded_http_expiry_quarantines_rows_atomically(queue_db, monkeypatch):
    """Real PG fencing + quarantine; this exercise has no external HTTP handler."""
    pytest.importorskip("asyncpg")
    from app.models.workflow_run import WorkflowRun
    from app.repositories.workflow_run_queue_repository import (
        OUTCOME_GUARD_KEY,
        OUTCOME_UNKNOWN_OUTPUT,
        QueueStatusError,
        WorkflowRunQueueRepository,
    )

    run_id, ws = f"guarded-{uuid.uuid4().hex[:8]}", "ws-A"
    async with _run_tables(queue_db, monkeypatch, []) as maker:
        async with maker() as seed:
            repo = WorkflowRunQueueRepository(seed)
            seed.add(WorkflowRun(id=run_id, tenant_id=ws, workflow_id="wf-http", status="queued"))
            await repo.enqueue(run_id=run_id, workspace_id=ws, workflow_id="wf-http")
            claim = (await repo.claim(lease_owner="first", lease_ttl_seconds=4))[0]
            fence = claim.fencing_token
            await seed.commit()
        async with maker() as marked:
            repo = WorkflowRunQueueRepository(marked)
            with pytest.raises(QueueStatusError):
                await repo.mark_http_write_dispatch(
                    run_id, workspace_id=ws, lease_owner="first", fencing_token=fence + 1
                )
            await marked.rollback()
            await repo.mark_http_write_dispatch(run_id, workspace_id=ws, lease_owner="first", fencing_token=fence)
            await marked.commit()
        await _wait_until(lambda: _scalar(
            queue_db, f"SELECT lease_expires_at < clock_timestamp() FROM workflow_run_queue WHERE run_id='{run_id}'"
        ), timeout=12)
        async with maker() as recovery:
            repo = WorkflowRunQueueRepository(recovery)
            assert await repo.get(run_id, workspace_id="ws-B") is None
            stopped = await repo.requeue_on_lease_expiry(run_id, workspace_id=ws)
            assert stopped.status == "outcome_unknown"
            assert stopped.payload[OUTCOME_GUARD_KEY] is True
            assert stopped.lease_owner is None and stopped.lease_expires_at is None
            assert await repo.claim(lease_owner="recovery") == []
            await recovery.commit()
        async with maker() as check:
            repo = WorkflowRunQueueRepository(check)
            with pytest.raises(QueueStatusError):
                await repo.require_live_claim(run_id, workspace_id=ws, lease_owner="first", fencing_token=fence)
            await check.rollback()
            stored = await check.get(WorkflowRun, run_id)
            assert (stored.status, stored.output) == ("outcome_unknown", OUTCOME_UNKNOWN_OUTPUT)
