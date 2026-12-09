"""v3.0 计划最小面端到端验收（V30-WP-PLAN-6 AC1）。

链路：生成（seed 代理 3b 接线形态）→ 只读查看 → 批准 → 钉住绑定调度（nextRunAt 到期）
→ pinned_plan_scheduler_loop 投递 03 持久队列 → 执行器编排 agent 会话 → 终态
→ 运行投影（planRevision+contentHash）→ 版本线 + 审计视图回看。

运行前置：uvicorn 源码栈（见 v300_plan_min_surface_smoke.py 头注）+ 栈库迁移 0076。
运行：PYTHONPATH=.venv/Lib/site-packages python scripts/diag/v30_plan_e2e.py [base_url]
输出：JSON 报告（N/N）落 stdout；真实模型通道缺失时执行以 failed 终态落地——
链路验收看「运行记录存在且达终态且带版本锚」，succeeded 与 failed 分列报告。
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
import uuid

import httpx

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  {detail}" if detail and not ok else ""))


async def seed_draft(workspace_id: str, plan_id: str) -> None:
    import asyncpg

    pw = ""
    with open("/d/AI/Qianzhi/docker/.env", encoding="utf-8") as fh:
        match = re.search(r"POSTGRES_PASSWORD=(.*)", fh.read())
    if match:
        pw = match.group(1).strip()
    port = 15433
    conn = await asyncpg.connect(host="127.0.0.1", port=port, user="postgres", password=pw, database="qianzhi")
    try:
        await conn.execute(
            """
            INSERT INTO agent_plans
                (id, workspace_id, conversation_id, plan_revision, status, title, steps, created_by)
            VALUES ($1, $2, $3, 1, 'draft', $4, $5::jsonb, 'e2e')
            ON CONFLICT (id) DO NOTHING
            """,
            plan_id,
            workspace_id,
            f"e2e-conv-{plan_id}",
            "e2e 周报生成计划",
            '[{"step":"拉取昨日工单","activeForm":"拉取中","status":"pending"},{"step":"汇总为周报","activeForm":"汇总中","status":"pending"}]',
        )
    finally:
        await conn.close()


def main(base: str) -> int:
    client = httpx.Client(base_url=base, timeout=60.0, trust_env=False)
    marker = uuid.uuid4().hex[:8]
    email = f"v30e2e-{marker}@qianzhi.local"
    password = "v30-e2e-Passw0rd!"
    plan_id = f"e2e-plan-{marker}"

    reg = client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": f"e2e-{marker}"})
    check("register", reg.status_code == 201, f"status={reg.status_code} {reg.text[:150]}")
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    check("login", login.status_code == 200, login.text[:150])
    csrf = client.cookies.get("qianzhi_csrf_token", "")
    headers = {"X-CSRF-Token": csrf} if csrf else {}

    me = client.get("/api/v1/auth/me").json() or {}
    workspace_id = me.get("id", "")
    check("workspace_context", bool(workspace_id))

    asyncio.run(seed_draft(workspace_id, plan_id))
    check("seed_draft_generation_proxy", True, "3b 生成态接线的 seed 代理（run 收尾落 draft 同构）")

    detail = client.get(f"/api/v1/agent-plans/{plan_id}", headers=headers)
    check("read_view", detail.status_code == 200 and detail.json().get("status") == "draft", detail.text[:150])

    approve = client.post(f"/api/v1/agent-plans/{plan_id}/approve", headers=headers)
    check("approve", approve.status_code == 200 and approve.json().get("status") == "approved", approve.text[:150])

    pin = client.post(
        f"/api/v1/agent-plans/{plan_id}/pin",
        headers=headers,
        json={
            "schedule": {
                "scheduleType": "interval",
                "intervalMinutes": 60,
                "nextRunAt": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 5)),
                "timezone": "Asia/Shanghai",
                "maxSteps": 4,
            }
        },
    )
    ok = pin.status_code == 200 and pin.json().get("status") == "pinned" and bool(pin.json().get("pinnedSchedule"))
    check("pin_bind_schedule", ok, pin.text[:200])

    # 等待 pinned_plan_scheduler_loop（60s 周期）投递 + 执行器编排（agent 会话）→ 终态
    terminal = {"succeeded", "failed", "cancelled", "interrupted"}
    deadline = time.time() + 150
    runs: list[dict] = []
    while time.time() < deadline:
        data = client.get(f"/api/v1/agent-plans/{plan_id}/runs", headers=headers).json()
        runs = data.get("runs", [])
        if runs and runs[0].get("status") in terminal:
            break
        time.sleep(10)

    check("run_enqueued_and_executed", bool(runs) and runs[0].get("status") in terminal, f"runs={len(runs)}")
    if runs:
        first = runs[0]
        check(
            "run_has_version_anchor",
            first.get("planRevision") == 1 and str(first.get("contentHash", "")).startswith("sha256:"),
            json.dumps({k: first.get(k) for k in ("planRevision", "contentHash")}, ensure_ascii=False),
        )
        check(
            "run_terminal_succeeded",
            first.get("status") == "succeeded",
            f"status={first.get('status')}（真实模型通道缺失时 failed 亦为链路通）",
        )

    versions = client.get(f"/api/v1/agent-plans/{plan_id}/versions", headers=headers).json()
    check(
        "versions_lineage",
        versions.get("total", 0) >= 1 and len(versions.get("versions", [])) >= 1,
        str(versions)[:150],
    )

    audit = client.get(f"/api/v1/agent-plans/{plan_id}/audit", headers=headers)
    check("audit_view_readable", audit.status_code == 200, f"status={audit.status_code}")

    passed = sum(1 for _, ok_, _ in RESULTS if ok_)
    total = len(RESULTS)
    report = {
        "script": "v30_plan_e2e",
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "base": base,
        "passed": passed,
        "total": total,
        "results": [{"name": n, "ok": ok_, "detail": d} for n, ok_, d in RESULTS],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8710"))
