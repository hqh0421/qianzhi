"""v3.0 计划最小面 API HTTP 冒烟（验收执行：只读 + 批准 + 钉住 + 退役 + 门禁）。

前置：uvicorn 源码起在 127.0.0.1:8710，DATABASE_URL 指向 15432 隧道的栈库（迁移 0076）。
运行：PYTHONPATH=.venv/Lib/site-packages python scripts/diag/v300_plan_min_surface_smoke.py
注意：trust_env=False —— 本地确定性冒烟不得被环境代理变量（ALL_PROXY 等）劫持。
"""

from __future__ import annotations

import sys
import uuid

import httpx

BASE = "http://127.0.0.1:8710"

_RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    _RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  {detail}" if detail and not ok else ""))


async def seed_plan(user_id: str, workspace_id: str, plan_id: str) -> None:
    import asyncio
    import os
    import re

    pw = os.environ.get("SMOKE_PG_PASSWORD", "")
    if not pw:
        for path in ("../docker/.env", "docker/.env", "/d/AI/Qianzhi/docker/.env"):
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    m = re.search(r"POSTGRES_PASSWORD=(.*)", fh.read())
                if m:
                    pw = m.group(1).strip()
                    break
    port = int(os.environ.get("SMOKE_PG_PORT", "15432"))
    database = os.environ.get("SMOKE_PG_DB", "qianzhi")
    import asyncpg

    async def _insert() -> None:
        conn = await asyncpg.connect(
            host="127.0.0.1", port=port, user="postgres", password=pw, database=database
        )
        nonlocal workspace_id
        if not workspace_id:
            # auth/me 返回 user 形态——真实工作区从 membership 反查（register 自动建 owner 工作区）
            workspace_id = await conn.fetchval(
                "SELECT workspace_id FROM workspace_members WHERE user_id = $1 LIMIT 1",
                user_id,
            ) or ""
        try:
            await conn.execute(
                """
                INSERT INTO agent_plans
                    (id, workspace_id, plan_revision, status, title, steps, created_by)
                VALUES ($1, $2, 1, 'draft', $3, '[]'::jsonb, 'smoke')
                ON CONFLICT (id) DO NOTHING
                """,
                plan_id,
                workspace_id,
                "v3.0 验收冒烟计划",
            )
        finally:
            await conn.close()

    await asyncio.wait_for(_insert(), timeout=10)
    return workspace_id


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=30.0, trust_env=False)
    marker = uuid.uuid4().hex[:8]
    email = f"v300smoke-{marker}@qianzhi.local"
    password = "v300-smoke-Passw0rd!"

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "name": f"v300smoke-{marker}",
            "workspace_name": f"v300smoke-ws-{marker}",
        },
    )
    check("register", reg.status_code in (200, 201), f"status={reg.status_code} {reg.text[:200]}")

    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    check("login", login.status_code == 200, login.text[:200])
    csrf = client.cookies.get("qianzhi_csrf_token", "")
    headers = {"X-CSRF-Token": csrf} if csrf else {}

    me = client.get("/api/v1/auth/me")
    check("auth_me", me.status_code == 200, me.text[:200])
    user_id = (me.json() or {}).get("id", "")
    check("workspace_id_present", bool(user_id), str(me.text[:120]))

    plan_id = f"v300smoke-{marker}"
    import asyncio

    workspace_id = ""
    try:
        workspace_id = asyncio.run(seed_plan(user_id, workspace_id, plan_id)) or ""
        check("seed_draft_plan", bool(workspace_id), f"workspace={workspace_id[:12]}")
    except Exception as exc:  # noqa: BLE001
        check("seed_draft_plan", False, repr(exc)[:200])
    except Exception as exc:  # noqa: BLE001
        check("seed_draft_plan", False, repr(exc)[:200])

    def hx(method: str, path: str, **kw):
        kw.pop("headers", None)
        return client.request(method, path, headers=headers, **kw)

    lst = hx("GET", "/api/v1/agent-plans")
    ok = lst.status_code == 200 and any(p.get("id") == plan_id for p in lst.json().get("plans", []))
    check("list_plans_read", ok, f"status={lst.status_code} {lst.text[:200]}")

    detail = hx("GET", f"/api/v1/agent-plans/{plan_id}")
    ok = detail.status_code == 200 and detail.json().get("status") == "draft"
    check("get_detail_draft", ok, f"status={detail.status_code} {detail.text[:200]}")

    approve = hx("POST", f"/api/v1/agent-plans/{plan_id}/approve")
    ok = approve.status_code == 200 and approve.json().get("status") == "approved"
    check("approve_draft_to_approved", ok, f"status={approve.status_code} {approve.text[:200]}")

    re_approve = hx("POST", f"/api/v1/agent-plans/{plan_id}/approve")
    ok = re_approve.status_code == 409
    check("illegal_transition_409", ok, f"status={re_approve.status_code} {re_approve.text[:200]}")

    pin = hx("POST", f"/api/v1/agent-plans/{plan_id}/pin", json={"schedule": {"type": "cron", "cron": "0 9 * * *"}})
    ok = pin.status_code == 200 and pin.json().get("status") == "pinned"
    ok = ok and bool((pin.json() or {}).get("pinnedSchedule") or (pin.json() or {}).get("pinned_schedule"))
    check("pin_with_schedule", ok, f"status={pin.status_code} {pin.text[:200]}")

    audit = hx("GET", f"/api/v1/agent-plans/{plan_id}/audit")
    check("audit_view_projection", audit.status_code == 200, f"status={audit.status_code} {audit.text[:200]}")

    retire = hx("POST", f"/api/v1/agent-plans/{plan_id}/retire")
    ok = retire.status_code == 200 and retire.json().get("status") == "retired"
    check("retire_pinned", ok, f"status={retire.status_code} {retire.text[:200]}")

    anon = httpx.Client(base_url=BASE, timeout=30.0, trust_env=False)
    unauth = anon.get("/api/v1/agent-plans")
    check("unauthenticated_rejected", unauth.status_code in (401, 403), f"status={unauth.status_code}")

    passed = sum(1 for _, ok, _ in _RESULTS if ok)
    total = len(_RESULTS)
    print(f"\n{passed}/{total} passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
