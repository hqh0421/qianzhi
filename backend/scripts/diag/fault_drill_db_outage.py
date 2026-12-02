"""18/FR-5 故障注入演练：DB 宕机 → fail-closed → 恢复自愈（opt-in 真实演练）。

前置：本地集成 PG 可达（qianzhi-db 容器）；docker CLI 可用。
步骤：
  1) 基线：全局 session_factory 建会话 SELECT 1 成功；
  2) 注入：docker stop 数据库容器 → 断言连接失败快速暴露（不悬挂 >15s）；
  3) 恢复：docker start → 断言新建会话自愈（无半开连接悬挂）；
  4) 结论写入 output/fault-drill-db-outage.json。

用法：python scripts/diag/fault_drill_db_outage.py [--container qianzhi-db]
（需要 DATABASE_URL 或默认 .env；仅限本地演练环境运行）
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


async def _probe(db_session_factory) -> tuple[bool, str]:
    """建新会话执行 SELECT 1，返回 (成功?, 错误摘要)。"""
    try:
        async with db_session_factory.create_session() as session:
            from sqlalchemy import text

            await session.execute(text("SELECT 1"))
        return True, ""
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"[:300]


async def main(container: str, deadline_seconds: float = 15.0) -> int:
    from app.config import settings
    from app.db.session_factory import session_factory

    session_factory.ensure_configured()
    marker = uuid.uuid4().hex
    result: dict = {"drill": "db_outage", "container": container, "steps": [], "ok": False}

    ok, err = await _probe(session_factory)
    result["steps"].append({"step": "baseline", "ok": ok, "error": err})
    if not ok:
        print(json.dumps(result, ensure_ascii=False))
        return 1

    print(f"[{marker}] 注入故障：docker stop {container}")
    stop_started = time.monotonic()
    subprocess.run(["docker", "stop", container], capture_output=True, timeout=60)
    stopped_at = time.monotonic()

    fail_observed = False
    fail_error = ""
    while time.monotonic() - stopped_at < deadline_seconds:
        ok, err = await _probe(session_factory)
        if not ok:
            fail_observed = True
            fail_error = err
            break
        time.sleep(0.5)
    fail_latency = time.monotonic() - stopped_at
    result["steps"].append(
        {
            "step": "outage_fail_closed",
            "ok": fail_observed,
            "latency_seconds": round(fail_latency, 2),
            "error": fail_error,
        }
    )
    if not fail_observed:
        result["steps"][-1]["error"] = f"宕机后 {deadline_seconds}s 内未观察到失败（悬挂）"
        subprocess.run(["docker", "start", container], capture_output=True, timeout=60)
        print(json.dumps(result, ensure_ascii=False))
        return 1

    print(f"[{marker}] 恢复：docker start {container}（故障暴露耗时 {fail_latency:.1f}s）")
    subprocess.run(["docker", "start", container], capture_output=True, timeout=60)
    recover_started = time.monotonic()
    recovered = False
    recover_error = ""
    while time.monotonic() - recover_started < deadline_seconds:
        ok, err = await _probe(session_factory)
        if ok:
            recovered = True
            break
        time.sleep(0.5)
    recover_latency = time.monotonic() - recover_started
    result["steps"].append(
        {
            "step": "recovery",
            "ok": recovered,
            "latency_seconds": round(recover_latency, 2),
            "error": recover_error,
        }
    )
    result["ok"] = recovered

    out = Path("output/fault-drill-db-outage.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if recovered else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", default="qianzhi-db")
    sys.exit(asyncio.run(main(parser.parse_args().container)))
