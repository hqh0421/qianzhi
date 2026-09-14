"""Run-level environment resource quotas shared by runtimes and the Harness backend.

H06 配额下沉的共享层：`EnvironmentQuota` 是部署策略值，`RunResourceBudget`
是每次运行的可变记账账本。Runtime 把账本挂到本次运行的工具注册表上，
`AgentToolRegistry.execute` 在副作用发生前检查并在执行后补充读入字节记账；
Harness 的 `PlatformEnvironmentBackend` 复用同一配额定义包装宿主自供的工具。

分类契约（按工具名，与平台工具目录对齐）：

- 联网工具：`web_fetch` / `web_search` / `web_site_search`，受联网次数配额；
- 文件工具：`file_` 前缀，受文件操作数配额，其中 `file_write` / `file_append`
  的 content 在副作用前预留字节预算；
- 其余工具不受环境配额约束（审批、工具所有权等既有边界继续生效）。

语义边界：检查与预留是同步原子操作（并发工具调用不会越过配额），一次调用
只要进入执行就消耗操作配额——异常失败同样计数，防止异常循环绕过预算；
超限返回确定性 `ok=False` Observation，不抛异常打断运行。
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.core.agent.tools.registry import AgentToolExecutionResult

NETWORK_TOOL_NAMES = frozenset({"web_fetch", "web_search", "web_site_search"})
FILE_TOOL_PREFIX = "file_"
FILE_WRITE_TOOLS = frozenset({"file_write", "file_append"})

_QUOTA_EXHAUSTED_SUMMARY = "环境资源额度已用尽，本次运行不能再执行该类操作。"


@dataclass(frozen=True)
class EnvironmentQuota:
    """Per-run resource budgets enforced host-side, before any side effect."""

    max_file_operations: int = 40
    max_file_bytes: int = 4_000_000
    max_network_requests: int = 10
    max_code_executions: int = 5
    code_timeout_seconds: float = 30.0
    code_output_char_limit: int = 20_000
    code_max_source_chars: int = 100_000


def resolve_agent_environment_quota() -> EnvironmentQuota | None:
    """Deployment policy seam: quotas apply only when enabled in settings."""
    if not settings.agent_environment_quota_enabled:
        return None
    return EnvironmentQuota(
        max_file_operations=max(1, settings.agent_environment_quota_max_file_operations),
        max_file_bytes=max(1, settings.agent_environment_quota_max_file_bytes),
        max_network_requests=max(1, settings.agent_environment_quota_max_network_requests),
    )


def is_network_tool(tool_name: str) -> bool:
    return tool_name in NETWORK_TOOL_NAMES


def is_file_tool(tool_name: str) -> bool:
    return tool_name.startswith(FILE_TOOL_PREFIX)


@dataclass
class RunResourceBudget:
    """Mutable per-run ledger; owned by one run, checked before side effects."""

    quota: EnvironmentQuota
    file_operations: int = 0
    file_bytes: int = 0
    network_requests: int = 0

    def snapshot(self) -> dict[str, int]:
        return {
            "fileOperations": self.file_operations,
            "fileBytes": self.file_bytes,
            "networkRequests": self.network_requests,
        }

    def usage(self) -> dict:
        """Public observability payload: consumption plus the enforced limits.

        Counts and limits only — never tool arguments, paths or credentials.
        """
        return {
            **self.snapshot(),
            "limits": {
                "maxFileOperations": self.quota.max_file_operations,
                "maxFileBytes": self.quota.max_file_bytes,
                "maxNetworkRequests": self.quota.max_network_requests,
            },
        }

    def check_and_reserve(self, tool_name: str, payload: dict) -> AgentToolExecutionResult | None:
        """Reserve the operation synchronously; a rejection must precede any side effect."""
        if is_network_tool(tool_name):
            if self.network_requests >= self.quota.max_network_requests:
                return AgentToolExecutionResult(ok=False, summary=_QUOTA_EXHAUSTED_SUMMARY)
            self.network_requests += 1
            return None
        if is_file_tool(tool_name):
            if self.file_operations >= self.quota.max_file_operations:
                return AgentToolExecutionResult(ok=False, summary=_QUOTA_EXHAUSTED_SUMMARY)
            if tool_name in FILE_WRITE_TOOLS:
                incoming = len(str(payload.get("content") or "").encode("utf-8"))
                if self.file_bytes + incoming > self.quota.max_file_bytes:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary=(
                            f"环境写入额度不足：本次约 {incoming} 字节，"
                            f"已用 {self.file_bytes}/{self.quota.max_file_bytes} 字节。"
                        ),
                    )
                self.file_bytes += incoming
            self.file_operations += 1
        return None

    def account_read_bytes(self, tool_name: str, result: AgentToolExecutionResult) -> None:
        """Complement the ledger with the size a read tool actually returned."""
        if not is_file_tool(tool_name) or tool_name in FILE_WRITE_TOOLS:
            return
        if isinstance(result.data, dict) and isinstance(result.data.get("size"), int):
            self.file_bytes += int(result.data["size"])
