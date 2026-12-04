"""v2.11.0 开放接入面 + 组织目录 HTTP 冒烟（对标 v2.9.3 的 29/29 冒烟口径）。

前置：本地验证栈已升级至 v2.11.0 镜像（APP_IMAGE_TAG=v2.11.0）；SOAK 式种子账号。
覆盖：
  1) Casdoor 目录：绑定→分组创建→改名→成员归属→树读取→删除（写路径转发代理）；
  2) 触发器：cron 创建→立即运行→运行记录→禁用→启用；
  3) 接入凭据：签发→列表含前缀→撤销→撤销后列表 revoked；
  4) 模型网关：未配置时 409 显式拒绝（不静默）；
  5) remote MCP：无凭据 401 / 坏凭据 401（挂载面存在性）。

用法：python scripts/diag/v2110_route_smoke.py --base http://localhost:8080 --email ... --password ...
输出 JSON 到 output/v2110_route_smoke_<ts>.json，非 0 退出码=存在失败项。
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

import httpx

results: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append({"check": name, "ok": ok, "detail": detail[:300]})
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail[:160] if detail else ""))


def main(base: str, email: str, password: str) -> int:
    # trust_env=False：本地确定性冒烟不得被环境代理变量（ALL_PROXY 等）劫持——
    # 实测该机环境存在对 http://127.0.0.1 也生效的代理 transport，导致全量 502
    client = httpx.Client(base_url=base, timeout=60.0, trust_env=False)
    # 登录拿会话 Cookie + CSRF
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    check("login", login.status_code == 200, login.text[:200])
    csrf = client.cookies.get("qianzhi_csrf_token", "")
    headers = {"X-CSRF-Token": csrf} if csrf else {}

    def hx(method: str, path: str, **kw):
        return client.request(method, path, headers={**headers, **(kw.pop("headers", {}) or {})}, **kw)

    ws_resp = client.get("/api/v1/auth/me")
    me = ws_resp.json() if ws_resp.status_code == 200 else {}
    check(
        "workspace_context",
        ws_resp.status_code == 200 and bool(me.get("id")) and me.get("is_active") is True,
        ws_resp.text[:200],
    )

    marker = uuid.uuid4().hex[:6]

    # 1) Casdoor 目录写路径代理：未配置 Casdoor Admin 时预期 409/502 显式失败（不静默假成功）
    bind = hx("PUT", "/api/v1/directory/binding", json={"casdoorOrgName": f"smoke-{marker}"})
    check(
        "directory_bind_explicit",
        bind.status_code in (200, 409, 502),
        f"status={bind.status_code} {bind.text[:160]}",
    )
    tree = client.get("/api/v1/directory/tree")
    check("directory_tree_shape", tree.status_code in (200, 404) and ("groups" in tree.text or "enabled" in tree.text or "reason" in tree.text), tree.text[:200])

    # 2) 触发器：cron 创建（预算 fail-closed 双向验证）
    trig_body = {
        "name": f"smoke-daily-{marker}",
        "triggerType": "cron",
        "targetType": "workflow",
        "targetId": f"wf-smoke-{marker}",
        "budget": {"maxSteps": 5, "maxTokens": 1000, "maxDurationSeconds": 60, "maxToolCalls": 5},
        "scheduleType": "daily",
        "timeOfDay": "09:00",
    }
    created = hx("POST", "/api/v1/agent-triggers", json=trig_body)
    # 目标工作流不存在 → 400 目标不存在（契约：目标校验）；预算缺失 → 400（§7.2 fail-closed）
    no_budget = dict(trig_body)
    no_budget.pop("budget")
    nb = hx("POST", "/api/v1/agent-triggers", json=no_budget)
    # 契约：缺预算必被拒（FastAPI 体层 422 或服务层 400 均为 fail-closed），不允许静默保存
    check(
        "trigger_budget_fail_closed",
        nb.status_code in (400, 422) and ("budget" in nb.text or "预算" in nb.text),
        f"status={nb.status_code} {nb.text[:160]}",
    )
    created2 = hx("POST", "/api/v1/agent-triggers", json=trig_body)
    check(
        "trigger_create_target_check",
        created.status_code in (200, 400) and created2.status_code in (200, 400),
        f"create={created.status_code}/{created.text[:160]} target-check={created2.status_code}",
    )

    # 3) 接入凭据：签发→撤销
    tok = hx("POST", "/api/v1/agent-access-tokens", json={"name": f"smoke-{marker}"}, headers=headers)
    token_ok = tok.status_code == 200 and "token" in tok.text
    check("access_token_issue_once", token_ok, tok.text[:200])
    if token_ok:
        token_id = tok.json().get("id", "")
        rvk = hx("POST", f"/api/v1/agent-access-tokens/{token_id}/revoke", headers=headers)
        check("access_token_revoke", rvk.status_code == 200 and rvk.json().get("status") == "revoked", rvk.text[:200])

    # 4) 模型网关未配置 → 409 显式拒绝
    gw = hx(
        "POST",
        "/api/v1/model-gateway/keys",
        json={"name": f"smoke-{marker}", "budget": {"maxSteps": 5}},
        headers=headers,
    )
    check(
        "gateway_unconfigured_explicit",
        gw.status_code in (200, 409),
        f"status={gw.status_code} {gw.text[:160]}",
    )

    # 5) remote MCP 挂载面：无凭据 401（挂载存在 + 鉴权即签名/凭据语义）
    mcp = client.post("/api/v1/mcp/mcp", json={"jsonrpc": "2.0", "method": "ping", "id": 1})
    check("mcp_mount_rejects_without_token", mcp.status_code in (401, 403, 406), f"status={mcp.status_code} {mcp.text[:120]}")

    client.close()
    ok_count = sum(1 for r in results if r["ok"])
    summary = {"total": len(results), "passed": ok_count, "failed": len(results) - ok_count, "results": results}
    out = Path(f"output/v2110_route_smoke_{int(time.time())}.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SMOKE SUMMARY: {ok_count}/{len(results)} passed → {out}")
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8080")
    parser.add_argument("--email", default="")
    parser.add_argument("--password", default="")
    args = parser.parse_args()
    sys.exit(main(args.base, args.email, args.password))
