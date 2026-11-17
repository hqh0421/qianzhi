"""18/FR-6 浸泡负载场景（Locust）。

三类混合负载，对齐 FR-3 四场景的真实出口：
* read：轻量多轮会话（不调工具，压模型通道与快照写入）；
* write：文件创建（risk_only 挂审批→自动批准→恢复）——压审批挂起/租约/账本；
* budget：maxSteps 收紧的任务——压确定性终止路径。

用法（独立 uv 环境，见 README）：
  cd backend/evals/soak && uv sync
  uv run locust -f locustfile.py --headless -u 10 -r 2 --run-time 10m \
      --host http://localhost \
      --soak-email ops@qianzhi.local --soak-password '...' \
      --csv output/soak-run
"""

from __future__ import annotations

import os
import uuid

import httpx
from locust import HttpUser, between, task

CHAT = "/api/v1/agents/chat"
CONVERSATIONS = "/api/v1/conversations/conversations"


class SoakUser(HttpUser):
    wait_time = between(1, 4)

    def on_start(self):
        email = os.environ.get("SOAK_EMAIL", "")
        password = os.environ.get("SOAK_PASSWORD", "")
        with self.client.post(
            "/api/v1/auth/login", json={"email": email, "password": password}, catch_response=True
        ) as response:
            body = response.json()
            self.token = body["access_token"]
            self.workspace_id = body["workspaces"][0]["id"]
        self.headers = {"Authorization": f"Bearer {self.token}", "X-Workspace-ID": self.workspace_id}

    def _headers(self):
        return self.headers

    def _new_conversation(self) -> str:
        response = httpx.post(
            self.client.base_url + CONVERSATIONS,
            json={"surface": "workspace_agent", "scopeType": "generic", "title": f"soak-{uuid.uuid4().hex[:8]}"},
            headers=self._headers(),
            timeout=30,
        )
        response.raise_for_status()
        return response.json()["conversation"]["id"]

    @task(6)
    def read_roundtrip(self):
        """轻量多轮：压模型通道、快照写入与事件落库。"""
        conversation_id = self._new_conversation()
        with self.client.post(
            CHAT,
            headers=self._headers(),
            timeout=120,
            json={
                "surface": "workspace_agent",
                "conversationId": conversation_id,
                "prompt": "用一句话回答：PostgreSQL 的 MVCC 是什么？",
                "maxSteps": 3,
            },
            catch_response=True,
        ) as response:
            if response.status_code == 200 and response.json().get("result", {}).get("status") == "succeeded":
                response.success()
            else:
                response.failure(f"status={response.status_code} body={response.text[:120]}")

    @task(3)
    def write_with_approval(self):
        """写类任务：压审批挂起、租约、幂等账本与恢复路径。"""
        conversation_id = self._new_conversation()
        file_name = f"soak-{uuid.uuid4().hex[:8]}.txt"
        with self.client.post(
            CHAT,
            headers=self._headers(),
            timeout=180,
            json={
                "surface": "workspace_agent",
                "conversationId": conversation_id,
                "prompt": f"请调用 file_write 创建文件 {file_name}，内容写 soak。",
                "maxSteps": 5,
            },
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"suspend http={response.status_code}")
                return
            result = response.json().get("result") or {}
            if result.get("status") != "waiting_approval":
                response.failure(f"expected waiting_approval got {result.get('status')}")
                return
            requests = result.get("approvalRequests") or []
            approval_id = (requests[0] or {}).get("approvalId")
            keys = sorted({k for item in requests for key in (item.get("approvalKeys") or []) for k in (key,)})
        with self.client.post(
            CHAT,
            headers=self._headers(),
            timeout=180,
            json={
                "surface": "workspace_agent",
                "conversationId": conversation_id,
                "prompt": "已批准，请继续。",
                "maxSteps": 5,
                "approvalId": approval_id,
                "approvalDecision": "approve",
                "approvedToolCallKeys": keys,
            },
            catch_response=True,
        ) as response:
            if response.status_code == 200 and response.json().get("result", {}).get("status") == "succeeded":
                response.success()
            else:
                response.failure(f"resume status={response.status_code}")

    @task(1)
    def budget_guard(self):
        """预算护栏：任务在预算内确定性收敛（FR-3 S4 口径）。"""
        conversation_id = self._new_conversation()
        with self.client.post(
            CHAT,
            headers=self._headers(),
            timeout=180,
            json={
                "surface": "workspace_agent",
                "conversationId": conversation_id,
                "prompt": "创建文件 soak-budget.txt 内容 B 然后读取它。",
                "maxSteps": 5,
                "approvalMode": "ask_every_time",
            },
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                status = response.json().get("result", {}).get("status")
                if status in {"succeeded", "waiting_approval", "failed"}:
                    response.success()
                else:
                    response.failure(f"unexpected status {status}")
            else:
                response.failure(f"http={response.status_code}")
