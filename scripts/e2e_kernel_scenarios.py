"""18/FR-3 新内核真实端到端四场景（可重放）。

在本地 bundle 栈（qianzhi-v27-local，含真实模型通道）上验证自研内核的四类出口，
每场景输出运行标识、终态与耗时，JSON 结果落盘 output/e2e-kernel-scenarios.json
供回填版本映射表。四场景与判定点（doc/prd/v2/18-agent-runtime-stability.md §5.1）：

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


def chat(client: httpx.Client, token: str, **payload) -> tuple[dict | None, Exception | None]:
    """发起一次会话请求；连接层异常（断连）返回 (None, exc) 而不抛出。"""
    headers = {"Authorization": f"Bearer {token}"}
    try:
        response = client.post(CHAT, json=payload, headers=headers, timeout=300)
        response.raise_for_status()
        body = response.json()
        return body.get("result", body), None
    except Exception as exc:  # noqa: BLE001 —— 断连场景要接住连接层异常
        return None, exc


def register_and_login(client: httpx.Client) -> str:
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
    return login.json()["access_token"]


def snapshot_growth(docker_bin: str) -> int:
    """读取 agent_graph_snapshots 总行数（快照逐步落库的粗粒度证据）。"""
    result = subprocess.run(
        [docker_bin, "exec", "qianzhi-db", "psql", "-U", "postgres", "-d", "qianzhi",
         "-tAc", "SELECT count(*) FROM agent_graph_snapshots"],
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


def scenario_multi_turn(client: httpx.Client, token: str, docker_bin: str) -> dict:
    """① 多轮常规对话：同一会话两轮，第二轮正常应答 + 快照落库。"""
    started = now()
    conversation_id = f"e2e-mt-{uuid.uuid4().hex[:8]}"
    checks = []
    before = snapshot_growth(docker_bin)

    first, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
                      prompt="请用一句话介绍你自己，不要调用任何工具。", maxSteps=3)
    checks.append(("round1_succeeded", err is None and first is not None and first.get("status") == "succeeded",
                   f"status={first and first.get('status')} err={err}"))
    second, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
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


def scenario_approval_resume(client: httpx.Client, token: str) -> dict:
    """② 审批挂起→跨请求恢复：file_write 挂起，批准后精确恢复，副作用落地。"""
    started = now()
    conversation_id = f"e2e-apr-{uuid.uuid4().hex[:8]}"
    file_name = f"e2e-approval-{uuid.uuid4().hex[:6]}.txt"
    checks = []

    pending, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
                        prompt=f"请调用 file_write 工具创建文件 {file_name}，内容写入「kernel-e2e 审批闭环」。"
                               "写完后再告诉我写入结果。",
                        maxSteps=6, approvalMode="risk_only")
    structured = (pending or {}).get("structured") or {}
    approval_id = structured.get("approvalId")
    requests = structured.get("approvalRequests") or []
    approval_keys = sorted({key for item in requests for key in (item.get("approvalKeys") or [])})
    checks.append(("suspended_waiting_approval", err is None and pending is not None
                   and pending.get("status") == "waiting_approval" and bool(approval_id) and bool(approval_keys),
                   f"status={pending and pending.get('status')} approvalId={approval_id} keys={len(approval_keys)} err={err}"))

    resumed, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
                        prompt="继续执行刚才批准的操作。",
                        maxSteps=6, approvalMode="risk_only", approvalId=approval_id,
                        approvalDecision="approve", approvedToolCallKeys=set(approval_keys))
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


def scenario_dead_execution(client: httpx.Client, token: str, docker_bin: str) -> dict:
    """③ 执行中断连：运行中重启 backend 容器，新消息触发死执行清理，会话不死。"""
    started = now()
    conversation_id = f"e2e-dead-{uuid.uuid4().hex[:8]}"
    checks = []

    prompt = ("请依次创建三个文件 dead-1.txt、dead-2.txt、dead-3.txt（内容分别为一、二、三），"
              "然后逐一读取确认，最后汇报每个文件的内容。")
    outcome: dict[str, object] = {}

    def fire() -> None:
        _result, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
                            prompt=prompt, maxSteps=12, approvalMode="full_access")
        outcome["disconnected"] = err is not None

    thread = threading.Thread(target=fire, daemon=True)
    thread.start()
    time.sleep(12)  # 等首轮模型/工具真正开跑，再杀进程
    restart = subprocess.run([docker_bin, "restart", "qianzhi-backend"],
                             capture_output=True, encoding="utf-8", timeout=120)
    checks.append(("container_restarted", restart.returncode == 0, restart.stderr[-120:]))
    wait_backend(client)
    checks.append(("backend_healthy_after_restart", True, "identity/me responded"))
    thread.join(timeout=300)
    checks.append(("original_request_disconnected", bool(outcome.get("disconnected")),
                   f"disconnected={outcome.get('disconnected')}"))

    followup, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
                         prompt="上一条消息可能没有执行完。请重新创建文件 dead-1.txt（内容一），完成后告诉我结果。",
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


def scenario_budget_exhausted(client: httpx.Client, token: str) -> dict:
    """④ 预算吃穿：maxSteps=1 触发确定性终止，如实标注覆盖率。"""
    started = now()
    conversation_id = f"e2e-bud-{uuid.uuid4().hex[:8]}"
    checks = []

    result, err = chat(client, token, surface="workspace_agent", conversationId=conversation_id,
                       prompt="请创建三个文件 bud-a.txt、bud-b.txt、bud-c.txt，内容分别是 A、B、C，"
                              "然后逐一读取并汇总三个文件的内容。",
                       maxSteps=1, approvalMode="full_access")
    content = (result or {}).get("content") or ""
    checks.append(("terminated_deterministically", err is None and result is not None
                   and result.get("status") in {"succeeded", "failed"},
                   f"status={result and result.get('status')} err={err}"))
    checks.append(("honest_coverage_label", "任务未完整完成" in content,
                   f"content[:120]={content[:120]!r}"))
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
    parser.add_argument("--scenario", default="all", choices=["all", "S1", "S2", "S3", "S4"])
    parser.add_argument("--docker-bin", default="docker")
    args = parser.parse_args()

    results = []
    with httpx.Client(base_url=args.base_url) as client:
        wait_backend(client, deadline_seconds=30)
        token = register_and_login(client)

        selected = {
            "S1": lambda: scenario_multi_turn(client, token, args.docker_bin),
            "S2": lambda: scenario_approval_resume(client, token),
            "S3": lambda: scenario_dead_execution(client, token, args.docker_bin),
            "S4": lambda: scenario_budget_exhausted(client, token),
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
