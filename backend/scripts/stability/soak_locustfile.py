"""18/FR-6 多实例持续负载长稳——Locust 场景（工具链，执行见 run_soak.ps1）。

覆盖三条常驻读路径 + 一条触发面板路径（均为 automation.read 级只读，
不产生模型调用与副作用——长稳目标是稳定性与资源水位，不是吞吐压测）：
  GET /health、GET /api/v1/knowledge-bases、GET /api/v1/files/workspace/list、
  GET /api/v1/agent-triggers

用法（夜间例行，见 run_soak.ps1）：
  locust -f soak_locustfile.py --headless -u 10 -r 2 -t 12h --csv output/soak
前置：种子账号（SOAK_EMAIL/SOAK_PASSWORD 环境变量）与本地栈基址（SOAK_HOST）。
"""

from __future__ import annotations

import os

from locust import HttpUser, between, task

HOST = os.getenv("SOAK_HOST", "http://localhost:8080")


class SoakUser(HttpUser):
    wait_time = between(1, 5)
    host = HOST

    def on_start(self) -> None:
        email = os.getenv("SOAK_EMAIL", "")
        password = os.getenv("SOAK_PASSWORD", "")
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            catch_response=True,
        )
        if resp.status_code != 200:
            resp.failure(f"登录失败 {resp.status_code}——请检查 SOAK_EMAIL/SOAK_PASSWORD")

    @task(3)
    def health(self) -> None:
        self.client.get("/health", catch_response=True)

    @task(2)
    def knowledge_list(self) -> None:
        self.client.get("/api/v1/knowledge-bases", catch_response=True)

    @task(2)
    def files_list(self) -> None:
        self.client.get("/api/v1/files/workspace/list", catch_response=True)

    @task(1)
    def trigger_list(self) -> None:
        self.client.get("/api/v1/agent-triggers", catch_response=True)
