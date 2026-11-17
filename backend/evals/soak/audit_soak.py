"""FR-6 浸泡指标 SQL 审计（运行后执行，产出 baseline/回归对照数据）。

四类指标（PRD 18 §5.2 FR-6 验收口径）：
  1. 卡死会话数：next_step 非空且超过 stale 阈值仍无终态的线程；
  2. 快照体积分布：agent_graph_snapshots.state_json 字节数 p50/p95/max（异常增长基线）；
  3. 租约/审批残留：released_at 为空的租约（排除活跃）、decision 为空的审批行龄；
  4. reaper 触发数：outbox 收敛与编排 reaper 的近期触发量。

用法：
  .venv/Scripts/python.exe evals/soak/audit_soak.py --dsn ... --schema qianzhi_agent_runtime \
      [--stale-minutes 30] [--output output/soak-audit.json]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg


def _percentile(values: list[int], q: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(len(ordered) * q)))
    return ordered[index]


def audit(dsn: str, schema: str, stale_minutes: int) -> dict:
    cut = datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)
    with psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema},pg_catalog") as conn:
        stuck = conn.execute(
            "SELECT count(*) FROM agent_graph_snapshots s "
            "WHERE s.next_step IS NOT NULL AND s.created_at < %s "
            "AND NOT EXISTS (SELECT 1 FROM agent_pending_approvals p WHERE p.thread_id = s.thread_id)",
            (cut,),
        ).fetchone()[0]
        sizes = [
            row[0]
            for row in conn.execute(
                "SELECT octet_length(state_json::text) FROM agent_graph_snapshots "
                "WHERE created_at > %s",
                (datetime.now(timezone.utc) - timedelta(hours=24),),
            ).fetchall()
        ]
        lease_residue = conn.execute(
            "SELECT count(*) FROM agent_run_leases "
            "WHERE released_at IS NULL AND acquired_at < %s",
            (cut,),
        ).fetchone()[0]
        approval_residue = conn.execute(
            "SELECT count(*) FROM agent_pending_approvals "
            "WHERE created_at < %s AND decision_json IS NULL",
            (cut,),
        ).fetchone()[0]
        outbox_pending = conn.execute(
            "SELECT count(*) FROM agent_tool_outbox WHERE status = 'pending'"
        ).fetchone()[0]
    return {
        "stuck_threads": stuck,
        "snapshot_bytes": {
            "count": len(sizes),
            "p50": _percentile(sizes, 0.5),
            "p95": _percentile(sizes, 0.95),
            "max": max(sizes) if sizes else 0,
        },
        "lease_residue": lease_residue,
        "approval_residue": approval_residue,
        "outbox_pending": outbox_pending,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dsn", required=True)
    parser.add_argument("--schema", default="qianzhi_agent_runtime")
    parser.add_argument("--stale-minutes", type=int, default=30)
    parser.add_argument("--output", default="output/soak-audit.json")
    args = parser.parse_args()

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "schema": args.schema,
        "stale_minutes": args.stale_minutes,
        "metrics": audit(args.dsn, args.schema, args.stale_minutes),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
