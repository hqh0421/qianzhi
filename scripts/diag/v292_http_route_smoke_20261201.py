"""v2.9.2 HTTP 路由层端到端冒烟——资源归属与用户级隔离（05/FR-1~4 + 04/FR-1~3 + 12/4.2b）。

映射表 v2.9.2 行遗留验收动作：服务层矩阵（test_resource_scope_pg_matrix.py）之外，
对真实部署栈的 HTTP 路由层做端到端验证（「路由为服务层同参数薄透传」的实证），
含 a8d45dc0 的跨库 doc_id IDOR 回归在路由层的复验。

前置：
  1) 本地验证栈已起（docker-compose.bundle.yaml，APP_IMAGE_TAG=v2.9.2）；
  2) 栈内 AUTH_ALLOW_REGISTRATION=true（docker/.env 已配置）；
  3) qianzhi-db 容器可 docker exec——注册即建新工作区，A/B 挂入同一工作区的
     成员关系与 PG 矩阵测试同口径直插 DB；其余资源创建与全部断言走 HTTP。

用法：
  cd backend && uv run python ../scripts/diag/v292_http_route_smoke_20261201.py
  可选 env：SMOKE_BASE（默认 http://localhost）、SMOKE_DB_CONTAINER（默认 qianzhi-db）

产物：scripts/diag/v292_http_route_smoke_20261201.json（逐项断言证据；
SMOKE_EXPECT_VERSION 非 v2.9.2 时文件名追加版本后缀，避免覆盖各版证据）。
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone

import httpx

BASE = os.getenv("SMOKE_BASE", "http://localhost").rstrip("/")
DB_CONTAINER = os.getenv("SMOKE_DB_CONTAINER", "qianzhi-db")
EXPECT_VERSION = os.getenv("SMOKE_EXPECT_VERSION", "v2.9.2")
SUFFIX = uuid.uuid4().hex[:8]
_evidence_name = (
    "v292_http_route_smoke_20261201.json"
    if EXPECT_VERSION == "v2.9.2"
    else f"v292_http_route_smoke_20261201_{EXPECT_VERSION}.json"
)
EVIDENCE = os.path.join(os.path.dirname(__file__), _evidence_name)

checks: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    checks.append({"name": name, "ok": ok, "detail": detail})
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" —— {detail}" if detail and not ok else ""))
    return ok


def api(client: httpx.Client, method: str, path: str, **kw) -> httpx.Response:
    return client.request(method, f"{BASE}{path}", timeout=60.0, **kw)


def db_exec(sql: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", DB_CONTAINER, "psql", "-U", "postgres", "-d", "qianzhi", "-Atc", sql],
        capture_output=True,
        text=True,
    )


def make_client(token: str, workspace_id: str) -> httpx.Client:
    return httpx.Client(
        base_url=BASE,
        headers={"Authorization": f"Bearer {token}", "X-Workspace-ID": workspace_id},
        timeout=60.0,
    )


def register(email: str) -> dict:
    resp = httpx.post(
        f"{BASE}/api/v1/auth/register",
        json={
            "email": email,
            "password": "Smoke#v292!pass",
            "name": email.split("@")[0],
            "workspace_name": f"smoke-{SUFFIX}-{email.split('@')[0]}",
        },
        timeout=60.0,
    )
    assert resp.status_code == 201, f"register {email} -> {resp.status_code} {resp.text[:200]}"
    body = resp.json()
    return {
        "id": body["user"]["id"],
        "token": body["access_token"],
        "workspace_id": body["workspaces"][0]["id"],
    }


def main() -> int:
    print(f"== v2.9.2 HTTP 路由层端到端冒烟（suffix={SUFFIX}, base={BASE}）==")

    # 0) 版本核对：/health 经 backend 容器内取（nginx 只代理 /api/）
    health = subprocess.run(
        ["docker", "exec", "qianzhi-backend", "python", "-c",
         "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/health').read().decode())"],
        capture_output=True, text=True,
    )
    try:
        version = json.loads(health.stdout.strip().splitlines()[-1]).get("version")
    except Exception:
        version = f"<unreadable: {health.stderr[:120]}>"
    check(f"health 版本 = {EXPECT_VERSION}", version == EXPECT_VERSION, f"实际 version={version}")

    # 1) 注册 Owner / A（创建者，editor——member 无 knowledge.edit 建不了 KB）
    owner = register(f"smoke-o-{SUFFIX}@example.com")
    user_a = register(f"smoke-a-{SUFFIX}@example.com")
    user_b = register(f"smoke-b-{SUFFIX}@example.com")
    ws = owner["workspace_id"]
    check("三用户注册并拿到 Bearer", all(u["token"] for u in (owner, user_a, user_b)))

    # 2) A/B 挂入 Owner 工作区（成员关系与 PG 矩阵同口径直插 DB）。
    #    A 用 editor：member 角色无 knowledge.edit 能力建不了 KB（产品权限矩阵如此）；
    #    editor 不在 ROLE_ADMIN_LEVEL={owner,admin}，A 仍是「非管理员创建者」，
    #    不可见断言语义不变。B 保持 member。
    ins = db_exec(
        "INSERT INTO workspace_members (id, workspace_id, user_id, role) VALUES "
        f"('{uuid.uuid4()}', '{ws}', '{user_a['id']}', 'editor'), "
        f"('{uuid.uuid4()}', '{ws}', '{user_b['id']}', 'member');"
    )
    check("A/B 挂入工作区（DB 成员关系）", ins.returncode == 0, ins.stderr[:200])

    a = make_client(user_a["token"], ws)
    b = make_client(user_b["token"], ws)
    o = make_client(owner["token"], ws)

    # 2.5) Owner 给工作区注册一个 mock 嵌入模型（KB 创建硬要求：嵌入模型必须来自
    #      已保存且启用的配置——knowledge_service.create_kb 2026-11 口径）。
    #      embed_query 对假端点失败后走维度回退（1536），不阻塞建库。
    now_iso = datetime.now(timezone.utc).isoformat()
    cur = api(o, "GET", "/api/v1/model/catalog")
    cur_body = (cur.json() or {}).get("catalog") or {} if cur.status_code == 200 else {}
    providers = cur_body.get("providers", [])
    providers.append({
        "id": "mock",
        "name": f"smoke-embedding-{SUFFIX}",
        "models": [{
            "id": f"emb{SUFFIX}", "name": "smoke-embedding", "type": "text-embedding",
            "modelId": "text-embedding-mock", "baseUrl": "https://example.com/v1",
            "isDefault": True, "enabled": True, "createdAt": now_iso,
        }],
    })
    cat = api(o, "PUT", "/api/v1/model/catalog", json={
        "providers": providers, "updatedAt": cur_body.get("updatedAt") or ""})
    check("工作区嵌入模型目录就绪（PUT /model/catalog）", cat.status_code == 200, cat.text[:200])

    # 3) A 创建资源：personal 文件（路由缺省 personal）+ team 文件 + 两 KB + personal KB 手动文档
    content_personal = f"personal-secret-{SUFFIX}".encode()
    up_p = api(a, "POST", "/api/v1/files/workspace/upload",
               files={"file": (f"personal-{SUFFIX}.txt", io.BytesIO(content_personal), "text/plain")})
    check("05/FR-1 A 上传文件（无显式 scope → 默认 personal）", up_p.status_code == 200, up_p.text[:200])
    file_personal = up_p.json()["id"]

    content_team = f"team-doc-{SUFFIX}".encode()
    up_t = api(a, "POST", "/api/v1/files/workspace/upload?resource_scope=team",
               files={"file": (f"team-{SUFFIX}.txt", io.BytesIO(content_team), "text/plain")})
    check("05/FR-1 A 上传 team 文件（显式 scope）", up_t.status_code == 200, up_t.text[:200])
    file_team = up_t.json()["id"]

    kb_p = api(a, "POST", "/api/v1/knowledge-bases", json={
        "name": f"kb-personal-{SUFFIX}", "embedding_provider": "mock", "embedding_model": "text-embedding-mock"})
    check("04/FR-3 A 建 KB（缺省 personal）", kb_p.status_code in (200, 201), kb_p.text[:200])
    kb_personal = kb_p.json()["id"]

    kb_t = api(a, "POST", "/api/v1/knowledge-bases", json={
        "name": f"kb-team-{SUFFIX}", "resource_scope": "team",
        "embedding_provider": "mock", "embedding_model": "text-embedding-mock"})
    check("04/FR-3 A 建 team KB（显式 scope）", kb_t.status_code in (200, 201), kb_t.text[:200])
    kb_team = kb_t.json()["id"]

    doc_p = api(a, "POST", f"/api/v1/knowledge-bases/{kb_personal}/documents/manual",
                json={"name": f"doc-personal-{SUFFIX}.md", "content": f"# personal {SUFFIX}\n secret content"})
    check("A 在 personal KB 建手动文档", doc_p.status_code in (200, 201), doc_p.text[:200])
    doc_personal = doc_p.json()["id"]

    doc_t = api(a, "POST", f"/api/v1/knowledge-bases/{kb_team}/documents/manual",
                json={"name": f"doc-team-{SUFFIX}.md", "content": f"# team {SUFFIX}\n shared content"})
    check("A 在 team KB 建手动文档", doc_t.status_code in (200, 201), doc_t.text[:200])
    doc_team = doc_t.json()["id"]

    # 4) 控制组：真实不存在的 ID（统一 404 形状比对基准）
    ghost_file, ghost_kb, ghost_doc = uuid.uuid4().hex, uuid.uuid4().hex, uuid.uuid4().hex

    # 5) B 视角断言（普通成员互不可见 + 统一 404）
    ghost_f = api(b, "GET", f"/api/v1/files/workspace/{ghost_file}")
    lst = api(b, "GET", "/api/v1/files/workspace/list")
    lst_ids = json.dumps(lst.json())
    check("05/FR-2 B 列表不含 A 的 personal 文件", file_personal not in lst_ids)
    check("05/FR-2 B 列表含 team 文件", file_team in lst_ids)
    search = api(b, "GET", "/api/v1/files/workspace/list", params={"search": f"personal-{SUFFIX}"})
    check("05/FR-2 B 按名搜索 personal 文件为空", file_personal not in json.dumps(search.json()))

    for action in ("", "/download", "/preview"):
        ghost_resp = api(b, "GET", f"/api/v1/files/workspace/{ghost_file}{action}")
        got = api(b, "GET", f"/api/v1/files/workspace/{file_personal}{action}")
        uniform = got.status_code == 404 and got.status_code == ghost_resp.status_code and got.text == ghost_resp.text
        label = "get" if action == "" else action.strip("/")
        check(f"05/FR-2+FR-4 B {label} personal 文件 → 统一 404（与不存在同形）", uniform,
              f"got={got.status_code} ghost={ghost_resp.status_code}")

    # impact 路由要求 file.delete 能力（仅 owner/admin 具备，editor 也不具备）：
    # 「能触达该路由却看不见文件」的用户类在结构上不存在——可达者皆 admin 级，
    # 对 personal 本就可见（且留审计）。路由层的统一拒绝即能力门禁 403：
    # 对存在/不存在同形，无泄露，强于 404。可见性层逻辑与 download/preview
    # 同款（同一 get_file 调用），服务层矩阵已覆盖。
    ghost_impact = api(b, "GET", f"/api/v1/files/workspace/{ghost_file}/impact")
    got_impact = api(b, "GET", f"/api/v1/files/workspace/{file_personal}/impact")
    check("05/FR-2+FR-4 B impact personal 文件 → 能力门禁统一 403（无泄露）",
          got_impact.status_code == 403 and got_impact.text == ghost_impact.text,
          f"got={got_impact.status_code} ghost={ghost_impact.status_code}")

    ghost_kb_resp = api(b, "GET", f"/api/v1/knowledge-bases/{ghost_kb}")
    kbl = api(b, "GET", "/api/v1/knowledge-bases")
    kbl_json = json.dumps(kbl.json())
    check("04/FR-1 B 的 KB 列表不含 A 的 personal KB", kb_personal not in kbl_json)
    check("04/FR-1 B 的 KB 列表含 team KB", kb_team in kbl_json)

    got = api(b, "GET", f"/api/v1/knowledge-bases/{kb_personal}")
    check("04/FR-1 B 打开 A 的 personal KB → 统一 404",
          got.status_code == 404 and got.text == ghost_kb_resp.text, got.text[:120])

    got = api(b, "GET", f"/api/v1/knowledge-bases/{kb_personal}/documents")
    ghost_docs = api(b, "GET", f"/api/v1/knowledge-bases/{ghost_kb}/documents")
    check("04/FR-1 B 列 A 的 personal KB 文档 → 统一 404",
          got.status_code == 404 and got.text == ghost_docs.text, got.text[:120])

    got = api(b, "POST", f"/api/v1/knowledge-bases/{kb_personal}/retrieve", json={"query": f"secret {SUFFIX}"})
    ghost_ret = api(b, "POST", f"/api/v1/knowledge-bases/{ghost_kb}/retrieve", json={"query": f"secret {SUFFIX}"})
    check("04/FR-2 B 检索 A 的 personal KB → 统一 404",
          got.status_code == 404 and got.text == ghost_ret.text, got.text[:120])

    got = api(b, "GET", f"/api/v1/knowledge-bases/{kb_personal}/documents/{doc_personal}")
    check("04/FR-1 B 读 A personal KB 内文档 → 统一 404",
          got.status_code == 404 and got.text == ghost_kb_resp.text, got.text[:120])

    # 6) 跨库 IDOR 回归（a8d45dc0）：可见库的 URL + 他人库的 doc_id
    got = api(b, "GET", f"/api/v1/knowledge-bases/{kb_team}/documents/{doc_personal}")
    check("a8d45dc0 B 借可见 team KB 读 personal 库 doc_id → 404",
          got.status_code == 404, f"实际 {got.status_code} {got.text[:120]}")
    ok_t = api(b, "GET", f"/api/v1/knowledge-bases/{kb_team}/documents/{doc_team}")
    check("对照组 B 读 team KB 内 doc_id → 200", ok_t.status_code == 200, f"实际 {ok_t.status_code}")

    # 7) team 正向可读 + Owner/Admin 可读并留审计
    dl_t = api(b, "GET", f"/api/v1/files/workspace/{file_team}/download")
    check("B 下载 team 文件 → 200 内容一致", dl_t.status_code == 200 and dl_t.content == content_team)

    dl_o = api(o, "GET", f"/api/v1/files/workspace/{file_personal}/download")
    check("Owner 读成员 personal 文件 → 200 内容一致",
          dl_o.status_code == 200 and dl_o.content == content_personal, f"实际 {dl_o.status_code}")

    audit = api(o, "GET", f"/api/v1/auth/workspaces/{ws}/audit-logs",
                params={"action": "resource.admin_access"})
    logs = audit.json().get("logs", []) if audit.status_code == 200 else []
    hit = [r for r in logs if r.get("resource_id") == file_personal]
    leak = any(file_personal and f"personal-{SUFFIX}" in json.dumps(r.get("metadata") or {}) for r in logs)
    check("05/FR-4 Owner 读取留 resource.admin_access 审计", len(hit) >= 1,
          f"audit={audit.status_code} logs={len(logs)}")
    check("05/FR-4 审计元数据不含文件名", not leak)

    # 8) 汇总
    failed = [c for c in checks if not c["ok"]]
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base": BASE,
        "suffix": SUFFIX,
        "version_checked": version,
        "total": len(checks),
        "failed": len(failed),
        "checks": checks,
    }
    with open(EVIDENCE, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(f"\n== {len(checks) - len(failed)}/{len(checks)} PASS，证据已写 {EVIDENCE} ==")
    if failed:
        print("失败项：")
        for c in failed:
            print(f"  - {c['name']}: {c['detail']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
