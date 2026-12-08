"""Opt-in real PostgreSQL validation for 03 durable execution (v3.0).

Trigger-run 持久队列的数据库层语义：认领互斥（FOR UPDATE SKIP LOCKED 下两
"实例"抢同一 queued 行只一个成功）与执行租约过期收割。服务层状态机由离线
测试（tests/test_trigger_durable_execution.py）覆盖；本文件验证真 PG 行为，
不 substitute 假库、不静默跳过（无 DSN 时显式失败，与 18/FR-2 门禁同口径）。
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from evals.upstream_alignment.test_postgres_persistence import (
    database_dsn,
)

pytest.importorskip("psycopg")

import psycopg  # noqa: E402
from psycopg import sql as pg_sql  # noqa: E402

SCHEMA = "qz_trig_" + uuid.uuid4().hex


@pytest.fixture(scope="module")
def trig_db():
    dsn = database_dsn()
    assert os.environ.get("QIANZHI_ALIGNMENT_POSTGRES_DSN") or dsn, "real PG DSN required"
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(pg_sql.SQL("CREATE SCHEMA {}").format(pg_sql.Identifier(SCHEMA)))
        conn.execute(
            pg_sql.SQL(
                """
                CREATE TABLE {}.agent_trigger_runs (
                    id text PRIMARY KEY,
                    trigger_id text NOT NULL,
                    workspace_id text NOT NULL,
                    status text NOT NULL,
                    terminal_reason text DEFAULT '',
                    execution_lease_owner text,
                    execution_lease_expires_at timestamptz,
                    started_at timestamptz,
                    created_at timestamptz NOT NULL DEFAULT now()
                )
                """
            ).format(pg_sql.Identifier(SCHEMA))
        )
    yield {"dsn": dsn}
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(pg_sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(pg_sql.Identifier(SCHEMA)))


def _connect(trig_db):
    return psycopg.connect(trig_db["dsn"], autocommit=True, options=f"-c search_path={SCHEMA},pg_catalog")


def _enqueue(conn, run_id: str, workspace_id: str = "ws-1") -> None:
    conn.execute(
        "INSERT INTO agent_trigger_runs (id, trigger_id, workspace_id, status) VALUES (%s, %s, %s, 'queued')",
        (run_id, "t-1", workspace_id),
    )


CLAIM_SQL = (
    "SELECT id FROM agent_trigger_runs WHERE status = 'queued' "
    "ORDER BY created_at ASC LIMIT 1 FOR UPDATE SKIP LOCKED"
)


def test_two_instances_race_claim_only_one_wins(trig_db):
    """① 认领互斥（真 PG 行锁）：实例 A 持锁认领窗口内，实例 B SKIP LOCKED 跳过。"""
    run_id = f"race-{uuid.uuid4().hex[:8]}"
    with _connect(trig_db) as conn_a, _connect(trig_db) as conn_b:
        _enqueue(conn_a, run_id)
        # 实例 A：BEGIN → 认领（FOR UPDATE）→ 行锁持有中
        with conn_a.transaction():
            claimed_a = conn_a.execute(CLAIM_SQL).fetchone()
            assert claimed_a is not None and claimed_a[0] == run_id
            # 实例 A 置 running + 租约（事务未提交）
            conn_a.execute(
                "UPDATE agent_trigger_runs SET status='running', execution_lease_owner=%s, "
                "execution_lease_expires_at=now() + interval '90 seconds', started_at=now() WHERE id=%s",
                ("inst-A", run_id),
            )
            # 实例 B：同窗口认领——SKIP LOCKED 跳过被锁行，看不到该 run
            claimed_b = conn_b.execute(CLAIM_SQL).fetchone()
            assert claimed_b is None, "实例 B 不得认领已被实例 A 锁定的 queued 行"
        # A 提交后 run 已是 running
        status = conn_b.execute("SELECT status FROM agent_trigger_runs WHERE id=%s", (run_id,)).fetchone()[0]
        assert status == "running"
        # B 再认领：无 queued 可拿（running 不在认领集）
        assert conn_b.execute(CLAIM_SQL).fetchone() is None


def test_lease_expiry_run_is_reaped_to_interrupted(trig_db):
    """① 失联收割（真 PG）：租约过期的 running 行被收割为 interrupted。"""
    run_id = f"dead-{uuid.uuid4().hex[:8]}"
    with _connect(trig_db) as conn:
        _enqueue(conn, run_id)
        conn.execute(
            "UPDATE agent_trigger_runs SET status='running', execution_lease_owner='inst-dead', "
            "execution_lease_expires_at=%s, started_at=now() WHERE id=%s",
            (datetime.now(UTC) - timedelta(seconds=5), run_id),
        )
        alive_id = f"alive-{uuid.uuid4().hex[:8]}"
        _enqueue(conn, alive_id)
        conn.execute(
            "UPDATE agent_trigger_runs SET status='running', execution_lease_owner='inst-A', "
            "execution_lease_expires_at=%s, started_at=now() WHERE id=%s",
            (datetime.now(UTC) + timedelta(seconds=60), alive_id),
        )
        expired = conn.execute(
            "SELECT id FROM agent_trigger_runs WHERE status='running' "
            "AND execution_lease_expires_at IS NOT NULL AND execution_lease_expires_at < now()"
        ).fetchall()
        assert [row[0] for row in expired] == [run_id], "只有过期租约行进入收割集"
        conn.execute(
            "UPDATE agent_trigger_runs SET status='interrupted', "
            "terminal_reason='execution_lease_lost: 执行实例（owner=inst-dead）失联' WHERE id=%s",
            (run_id,),
        )
        row = conn.execute(
            "SELECT status, terminal_reason FROM agent_trigger_runs WHERE id=%s", (run_id,)
        ).fetchone()
        assert row[0] == "interrupted" and "inst-dead" in row[1]
        alive = conn.execute("SELECT status FROM agent_trigger_runs WHERE id=%s", (alive_id,)).fetchone()[0]
        assert alive == "running", "租约未过期的运行不受收割影响"
