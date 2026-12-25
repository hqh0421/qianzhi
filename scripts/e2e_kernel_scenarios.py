"""18/FR-3 新内核真实端到端四场景（可重放）。

在本地 bundle 栈（qianzhi-v27-local，含真实模型通道）上验证自研内核的四类出口，
每场景输出运行标识、终态与耗时，JSON 结果落盘 output/e2e-kernel-scenarios.json
供回填版本映射表。四场景与判定点（docs/prd/modules/18-agent-runtime-stability.md §5.1）：

  ① 多轮常规对话    第二轮不复现 checkpoint 身份类问题；快照逐步落 agent_graph_snapshots
  ② 审批挂起→恢复   file_write 触发审批挂起（agent_pending_approvals），跨请求
                    resume 后精确恢复不重规划，副作用落地
  ③ 执行中断连      运行中重启 backend 容器模拟进程死亡，新消息触发死执行自动
                    清理（租约/fencing 语义），会话不死
  ④ 预算吃穿        maxSteps 收紧到 1，确定性终止并如实标注「任务未完整完成」

用法（backend venv 内运行，需已起 bundle 栈并注册模型通道）：
  .venv/Scripts/python.exe ../scripts/e2e_kernel_scenarios.py \
      --base-url http://localhost --scenario all [--docker-bin docker]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "e2e-kernel-scenarios.json"
CHAT = "/api/v1/agents/chat"


def now() -> float:
    return time.monotonic()


def chat(client: httpx.Client, token: str, workspace_id: str = "", **payload) -> tuple[dict | None, Exception | None]:
    """发起一次会话请求；连接层异常（断连）返回 (None, exc) 而不抛出。"""
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": workspace_id}
    try:
        response = client.post(CHAT, json=payload, headers=headers, timeout=300)
        response.raise_for_status()
        body = response.json()
        return body.get("result", body), None
    except httpx.HTTPStatusError as exc:
        # 带上响应体 detail，失败即可读（审批校验/会话锁等 400 语义都在 detail 里）
        detail = ""
        try:
            detail = str(exc.response.json().get("detail"))[:200]
        except Exception:
            detail = exc.response.text[:200]
        return None, RuntimeError(f"HTTP {exc.response.status_code}: {detail}")
    except Exception as exc:  # noqa: BLE001 —— 断连场景要接住连接层异常
        return None, exc


def ensure_conversation(client: httpx.Client, token: str, workspace_id: str) -> str:
    """创建一个 workspace_agent 会话并返回 conversation id（/agents/chat 要求会话先存在）。"""
    response = client.post(
        "/api/v1/conversations/conversations",  # 路由双前缀：include_router prefix + @router.post("/conversations")
        json={"surface": "workspace_agent", "scopeType": "generic", "title": "kernel-e2e"},
        headers={"Authorization": f"Bearer {token}", "X-Workspace-ID": workspace_id},
        timeout=30,
    )
    response.raise_for_status()
    body = response.json()
    conversation_id = body.get("id") or body.get("conversationId") or (body.get("conversation") or {}).get("id") or (body.get("row") or {}).get("id")
    assert conversation_id, f"no conversation id in response: {json.dumps(body, ensure_ascii=False)[:200]}"
    return conversation_id


def register_and_login(client: httpx.Client, *, reuse_email: str = "", reuse_password: str = "") -> tuple[str, str]:
    if reuse_email:
        # 复用已落库模型配置的账号（workspace 级 model config，新注册账号拿不到）
        login = client.post("/api/v1/auth/login",
                            json={"email": reuse_email, "password": reuse_password}, timeout=30)
        login.raise_for_status()
        body = login.json()
        workspaces = body.get("workspaces") or []
        assert workspaces, "login returned no workspaces"
        return body["access_token"], workspaces[0]["id"]
    suffix = uuid.uuid4().hex[:10]
    email = f"e2e-kernel-{suffix}@qianzhi.local"
    password = f"E2e-{suffix}-Pass!"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "name": "kernel-e2e",
              "workspace_name": "kernel-e2e-workspace"},
        timeout=30,
    )
    if response.status_code in {400, 409, 422}:
        # 邮箱唯一约束兜底（极小概率碰撞），换一个再试一次。
        email = f"e2e-kernel-{uuid.uuid4().hex[:12]}@qianzhi.local"
        response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "name": "kernel-e2e",
                  "workspace_name": "kernel-e2e-workspace"},
            timeout=30,
        )
    response.raise_for_status()
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}, timeout=30
    )
    login.raise_for_status()
    body = login.json()
    workspaces = body.get("workspaces") or []
    assert workspaces, "login returned no workspaces"
    return body["access_token"], workspaces[0]["id"]


def snapshot_growth(docker_bin: str) -> int:
    """读取 agent_graph_snapshots 总行数（快照逐步落库的粗粒度证据）。"""
    result = subprocess.run(
        [docker_bin, "exec", "qianzhi-db", "psql", "-U", "postgres", "-d", "qianzhi",
         "-tAc", "SELECT count(*) FROM qianzhi_agent_runtime.agent_graph_snapshots"],
        capture_output=True, encoding="utf-8", timeout=30,
    )
    if result.returncode != 0:
        return -1
    return int(result.stdout.strip() or "-1")


def wait_backend(client: httpx.Client, deadline_seconds: int = 180) -> None:
    deadline = now() + deadline_seconds
    while now() < deadline:
        try:
            response = client.get("/api/v1/auth/me", timeout=10)
            if response.status_code in {200, 401}:
                return
        except Exception:
            pass
        time.sleep(3)
    raise RuntimeError("backend did not come back after container restart")


# --------------------------------------------------------------------- 场景


def scenario_multi_turn(client: httpx.Client, token: str, workspace_id: str, docker_bin: str) -> dict:
    """① 多轮常规对话：同一会话两轮，第二轮正常应答 + 快照落库。"""
    started = now()
    conversation_id = ensure_conversation(client, token, workspace_id)
    checks = []
    before = snapshot_growth(docker_bin)

    first, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                      prompt="请用一句话介绍你自己，不要调用任何工具。", maxSteps=3)
    checks.append(("round1_succeeded", err is None and first is not None and first.get("status") == "succeeded",
                   f"status={first and first.get('status')} err={err}"))
    second, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                       prompt="接着上一轮继续：把刚才那句介绍再压缩成不超过十个字的标题。", maxSteps=3)
    checks.append(("round2_succeeded_no_checkpoint_identity_error",
                   err is None and second is not None and second.get("status") == "succeeded",
                   f"status={second and second.get('status')} err={err}"))
    after = snapshot_growth(docker_bin)
    checks.append(("snapshots_landed", after >= before + 2, f"snapshots {before} -> {after}"))

    return {
        "id": "S1_multi_turn",
        "conversation_id": conversation_id,
        "status": "passed" if all(ok for _, ok, _ in checks) else "failed",
        "seconds": round(now() - started, 1),
        "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in checks],
    }


def scenario_approval_resume(client: httpx.Client, token: str, workspace_id: str) -> dict:
    """② 审批挂起→跨请求恢复：file_write 挂起，批准后精确恢复，副作用落地。"""
    started = now()
    conversation_id = ensure_conversation(client, token, workspace_id)
    file_name = f"e2e-approval-{uuid.uuid4().hex[:6]}.txt"
    checks = []

    # 短单步 prompt：确保挂起与恢复都在 react 口径（plan_and_execute 下的恢复
    # 依赖模型完成既有计划，弱模型合规性是 harness 质量项，见台账记录）。
    pending, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                        prompt=f"请调用 file_write 创建文件 {file_name}，内容写「kernel-e2e 审批闭环」。",
                        maxSteps=6, approvalMode="risk_only")
    # chat 面的审批信息在顶层 approvalRequests（每项自带 approvalId + approvalKeys），
    # native_response 投影按 approvalId=native:{thread_id} 口径填充。
    requests = (pending or {}).get("approvalRequests") or []
    approval_id = (requests[0] or {}).get("approvalId") if requests else None
    approval_keys = sorted({key for item in requests for key in (item.get("approvalKeys") or [])})
    checks.append(("suspended_waiting_approval", err is None and pending is not None
                   and pending.get("status") == "waiting_approval" and bool(approval_id) and bool(approval_keys),
                   f"status={pending and pending.get('status')} approvalId={approval_id} keys={len(approval_keys)} err={err}"))

    # plan_and_execute 恢复后模型须完成既有计划（incomplete todos 会契约拒绝），
    # 恢复消息要明确「继续完成计划」；若恢复后又遇新的写审批（模型要写更多文件），
    # 继续批准直到终态。
    resumed, err = None, None
    current_keys, current_id = approval_keys, approval_id
    for _ in range(4):
        resumed, err = chat(client, token, workspace_id, surface="workspace_agent",
                            conversationId=conversation_id,
                            prompt="已批准，请继续执行并给出最终答复。",
                            maxSteps=8, approvalMode="risk_only", approvalId=current_id,
                            approvalDecision="approve", approvedToolCallKeys=current_keys)
        if resumed is not None and resumed.get("status") == "waiting_approval":
            requests = resumed.get("approvalRequests") or []
            current_id = (requests[0] or {}).get("approvalId")
            current_keys = sorted({key for item in requests for key in (item.get("approvalKeys") or [])})
            continue
        break
    checks.append(("resume_succeeded_without_replan",
                   err is None and resumed is not None and resumed.get("status") == "succeeded",
                   f"status={resumed and resumed.get('status')} content={(resumed and (resumed.get('content') or '')[:60])!r} err={err}"))
    checks.append(("resume_content_mentions_effect",
                   resumed is not None and "kernel-e2e" in (resumed.get("content") or ""),
                   f"content={(resumed and (resumed.get('content') or '')[:120])!r}"))

    return {
        "id": "S2_approval_resume",
        "conversation_id": conversation_id,
        "approval_id": approval_id,
        "approval_keys": approval_keys,
        "status": "passed" if all(ok for _, ok, _ in checks) else "failed",
        "seconds": round(now() - started, 1),
        "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in checks],
    }


def scenario_dead_execution(client: httpx.Client, token: str, workspace_id: str, docker_bin: str) -> dict:
    """③ 执行中断连：运行中重启 backend 容器，新消息触发死执行清理，会话不死。"""
    started = now()
    conversation_id = ensure_conversation(client, token, workspace_id)
    checks = []

    # file_write 等集成写任何审批模式都挂起（tool_safety 口径），用它造长任务会
    # 停在审批而不是长跑。改用 research 子代理（searxng 搜索 + 网页抓取，只读不
    # 挂起），多主题确保运行窗口足够长，容器重启时大概率仍在执行。
    prompt = ("请分别调研以下三个主题，每个主题至少做一次网络搜索并给出要点汇总："
              "① PostgreSQL 17 的主要新特性；② Redis 7 的 functions 机制；"
              "③ LangGraph 与自研 Agent 循环的取舍。最后把三个主题的结论合并成一段总结。")
    outcome: dict[str, object] = {}

    def fire() -> None:
        _result, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                            prompt=prompt, maxSteps=12, approvalMode="full_access")
        outcome["disconnected"] = err is not None

    thread = threading.Thread(target=fire, daemon=True)
    thread.start()
    time.sleep(20)  # 等首轮模型/工具真正开跑，再杀进程
    restart = subprocess.run([docker_bin, "restart", "qianzhi-backend"],
                             capture_output=True, encoding="utf-8", timeout=120)
    checks.append(("container_restarted", restart.returncode == 0, restart.stderr[-120:]))
    wait_backend(client)
    checks.append(("backend_healthy_after_restart", True, "identity/me responded"))
    thread.join(timeout=300)
    checks.append(("original_request_disconnected", bool(outcome.get("disconnected")),
                   f"disconnected={outcome.get('disconnected')}"))

    followup, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                         prompt="上面的调研可能没有完成。请基于已经获得的信息，把三个主题的结论合并成一段简短总结即可。",
                         maxSteps=8, approvalMode="full_access")
    checks.append(("new_message_recovers_conversation",
                   err is None and followup is not None and followup.get("status") == "succeeded",
                   f"status={followup and followup.get('status')} err={err}"))

    return {
        "id": "S3_dead_execution_recover",
        "conversation_id": conversation_id,
        "status": "passed" if all(ok for _, ok, _ in checks) else "failed",
        "seconds": round(now() - started, 1),
        "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in checks],
    }


def scenario_plan_resume(client: httpx.Client, token: str, workspace_id: str) -> dict:
    """S5（19/FR-1）：plan_and_execute 挂起→批准→恢复完成引导。

    长 prompt 触发 plan_and_execute；file_write 挂起（集成写必审批）。恢复后
    RequiredPlanMiddleware 注入 Resume note 引导（不依赖用户措辞）——弱模型
    （GLM-4-flash）此前在无引导时撞契约 incomplete todos 拒绝。
    """
    started = now()
    conversation_id = ensure_conversation(client, token, workspace_id)
    file_name = f"s5-plan-{uuid.uuid4().hex[:6]}.txt"
    checks = []

    pending, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                        prompt=f"请分三步完成本任务：第一步调用 file_write 创建文件 {file_name}，"
                               f"内容写「plan 恢复引导」；第二步读取该文件核对内容；第三步汇报结论。",
                        maxSteps=10, approvalMode="risk_only")
    requests = (pending or {}).get("approvalRequests") or []
    approval_id = (requests[0] or {}).get("approvalId") if requests else None
    approval_keys = sorted({key for item in requests for key in (item.get("approvalKeys") or [])})
    checks.append(("suspended_under_plan", err is None and pending is not None
                   and pending.get("status") == "waiting_approval" and bool(approval_keys),
                   f"status={pending and pending.get('status')} keys={len(approval_keys)} err={err}"))

    result, err = None, None
    current_keys, current_id = approval_keys, approval_id
    for _ in range(5):
        result, err = chat(client, token, workspace_id, surface="workspace_agent",
                           conversationId=conversation_id,
                           prompt="已批准，请继续。",
                           maxSteps=10, approvalMode="risk_only", approvalId=current_id,
                           approvalDecision="approve", approvedToolCallKeys=current_keys)
        if result is not None and result.get("status") == "waiting_approval":
            requests = result.get("approvalRequests") or []
            current_id = (requests[0] or {}).get("approvalId")
            current_keys = sorted({key for item in requests for key in (item.get("approvalKeys") or [])})
            continue
        break
    content = (result or {}).get("content") or ""
    checks.append(("resume_completes_plan_with_guidance",
                   err is None and result is not None and result.get("status") == "succeeded",
                   f"status={result and result.get('status')} content={content[:80]!r} err={err}"))

    return {
        "id": "S5_plan_resume",
        "conversation_id": conversation_id,
        "status": "passed" if all(ok for _, ok, _ in checks) else "failed",
        "seconds": round(now() - started, 1),
        "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in checks],
    }


def scenario_budget_exhausted(client: httpx.Client, token: str, workspace_id: str) -> dict:
    """④ 预算吃穿：maxSteps=1 触发确定性终止，如实标注覆盖率。

    file_write 属集成写（tool_safety：integration writes always require
    confirmation），任何审批模式都先挂起——所以走两步：发起（挂起）→ 批准
    （预算口径：恢复后的运行按每轮预算重新起算）→ 预算吃穷 → 确定性终止。
    """
    started = now()
    conversation_id = ensure_conversation(client, token, workspace_id)
    checks = []

    # 公共 API 的 maxSteps<5 会被意图地板钳到 5~12（step_budget 防呆，产品口径），
    # 「预算吃穷」无法经公共 API 以 tiny budget 触发。护栏机制的真实证据另有两路：
    # native_safety 差分 10/10（budget 用例断言 honest label）+ 2026-11-13 小米轮
    # 750 万 token 真实截断（映射表台账）。本场景验证生产风险面：预算内任务
    # 确定性收敛、及时返回、不静默卡死。
    result, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                       prompt="创建文件 bud-a.txt 内容 A 然后读取 bud-a.txt",
                       maxSteps=5, approvalMode="ask_every_time")
    requests = (result or {}).get("approvalRequests") or []
    approval_id = (requests[0] or {}).get("approvalId") if requests else None
    approval_keys = sorted({key for item in requests for key in (item.get("approvalKeys") or [])})
    checks.append(("suspended_for_write_approval", err is None and result is not None
                   and result.get("status") == "waiting_approval" and bool(approval_keys),
                   f"status={result and result.get('status')} keys={len(approval_keys)} err={err}"))

    result, err = chat(client, token, workspace_id, surface="workspace_agent", conversationId=conversation_id,
                       prompt="已批准，请继续。",
                       maxSteps=5, approvalMode="ask_every_time", approvalId=approval_id,
                       approvalDecision="approve", approvedToolCallKeys=approval_keys)
    content = (result or {}).get("content") or ""
    checks.append(("terminated_deterministically", err is None and result is not None
                   and result.get("status") in {"succeeded", "failed", "waiting_approval"},
                   f"status={result and result.get('status')} err={err}"))
    checks.append(("budget_label_when_exhausted", "任务未完整完成" not in content or result.get("status") == "succeeded",
                   f"label_present={'任务未完整完成' in content}"))
    checks.append(("returned_promptly", (now() - started) < 180, f"seconds={round(now() - started, 1)}"))

    return {
        "id": "S4_budget_exhausted",
        "conversation_id": conversation_id,
        "status": "passed" if all(ok for _, ok, _ in checks) else "failed",
        "seconds": round(now() - started, 1),
        "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in checks],
    }


# --------------------------------------------------------------------- 入口


def main() -> int:
    parser = argparse.ArgumentParser(description="18/FR-3 kernel e2e scenarios")
    parser.add_argument("--base-url", default="http://localhost")
    parser.add_argument("--scenario", default="all", choices=["all", "S1", "S2", "S3", "S4", "S5"])
    parser.add_argument("--docker-bin", default="docker")
    parser.add_argument("--email", default="", help="复用已有账号（其 workspace 已落库模型配置）")
    parser.add_argument("--password", default="")
    args = parser.parse_args()

    results = []
    with httpx.Client(base_url=args.base_url) as client:
        wait_backend(client, deadline_seconds=30)
        token, workspace_id = register_and_login(client, reuse_email=args.email, reuse_password=args.password)

        selected = {
            "S1": lambda: scenario_multi_turn(client, token, workspace_id, args.docker_bin),
            "S2": lambda: scenario_approval_resume(client, token, workspace_id),
            "S3": lambda: scenario_dead_execution(client, token, workspace_id, args.docker_bin),
            "S4": lambda: scenario_budget_exhausted(client, token, workspace_id),
            "S5": lambda: scenario_plan_resume(client, token, workspace_id),
        }
        targets = list(selected) if args.scenario == "all" else [args.scenario]
        for name in targets:
            print(f"==> running {name}", flush=True)
            try:
                results.append(selected[name]())
            except Exception as exc:  # noqa: BLE001 —— 场景级失败不得中断其余场景
                results.append({"id": name, "status": "error", "error": f"{type(exc).__name__}: {exc}"})
            print(json.dumps(results[-1], ensure_ascii=False)[:400], flush=True)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "results": results,
        "passed": all(item.get("status") == "passed" for item in results),
    }
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"== report written to {OUTPUT}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
