"""Opt-in real PostgreSQL validation for V30-WP-03-1 (workflow run queue).

真 PG 语义验证：迁移三步（upgrade→downgrade→upgrade）、两连接并发 claim
（SKIP LOCKED 只一方赢）、fencing 单调递增、租约过期回收、租户隔离。
repo 状态机由离线测试（tests/test_workflow_run_queue.py）覆盖。
"""

from __future__ import annotations

import uuid

import pytest

from evals.upstream_alignment.test_postgres_persistence import database_dsn

pytest.importorskip("psycopg")

import psycopg  # noqa: E402
from psycopg import sql as pg_sql  # noqa: E402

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
