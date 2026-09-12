"""Platform environment backend: a unified, quota-enforced agent environment.

H06 的第一批：把已有平台能力（工作区文件工具、代码沙箱、出站防护的联网工具）
统一为 Harness 的环境后端。设计约束：

- 只复用已注册的宿主工具（reuse-only）：后端不打开任何新的本机路径、URL 或
  数据库入口；缺工具即构造失败（fail closed）。
- 代码执行只经既有 `QianzhiCodeSandbox` 服务，禁用沙箱时显式拒绝。
- 所有资源消耗按运行（per run）记账，超限返回确定性 Observation，不抛异常
  打断运行；审批与工具所有权语义完全继承被包装的原始定义。

并发边界：配额计数属于后端实例。严格按运行隔离时，每次并发运行应构造独立
后端实例；顺序复用同一实例时，配额随每次新运行重置（恢复运行保留余量）。

装配边界：环境后端面向宿主显式提供工具的原生高码路径（`create_langgraph_agent`）
或不含同名工具的独立注册表。legacy 运行时会自动装载平台静态注册表并向其注入
Harness 工具，同名包装工具会触发"工具替换冲突"保护（这是有意的安全边界，
防止宿主静默替换平台工具定义）；legacy 场景请仅注入平台注册表没有的新能力。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.config import settings
from app.core.agent.harness.backends.protocol import BackendProtocol
from app.core.agent.harness.middleware.mock_backend import MockBackendMiddleware
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry

DEFAULT_FILE_TOOLS: tuple[str, ...] = (
    "file_read",
    "file_list",
    "file_get_content",
    "file_write",
    "file_append",
    "file_create_folder",
)
FILE_WRITE_TOOLS: frozenset[str] = frozenset({"file_write", "file_append"})
NETWORK_TOOLS: frozenset[str] = frozenset({"web_fetch", "web_search"})
CODE_TOOL_NAME = "run_code"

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


@dataclass
class _RunBudget:
    file_operations: int = 0
    file_bytes: int = 0
    network_requests: int = 0
    code_executions: int = 0

    def snapshot(self) -> dict[str, int]:
        return {
            "fileOperations": self.file_operations,
            "fileBytes": self.file_bytes,
            "networkRequests": self.network_requests,
            "codeExecutions": self.code_executions,
        }


class RunCodeInput(BaseModel):
    """Sandboxed code execution; the runtime is the existing platform sandbox."""

    model_config = ConfigDict(extra="forbid")

    language: Literal["python", "javascript"] = Field(description="执行语言：python 或 javascript")
    code: str = Field(min_length=1, description="代码正文；需定义 main 入口或以表达式返回结果")
    input_data: dict[str, Any] = Field(default_factory=dict, description="传给 main 的输入对象")


class PlatformEnvironmentBackend(BackendProtocol):
    """Expose registered platform capabilities as one quota-bounded environment."""

    def __init__(
        self,
        registry: AgentToolRegistry,
        *,
        quota: EnvironmentQuota | None = None,
        file_tool_names: tuple[str, ...] = DEFAULT_FILE_TOOLS,
        network_tool_names: tuple[str, ...] = ("web_fetch",),
        include_code_execution: bool = True,
        code_sandbox=None,
        code_enable_network: bool | None = None,
    ) -> None:
        self.quota = quota or EnvironmentQuota()
        # The backend may only tighten the platform network policy for sandbox
        # code, never widen it: None follows settings, False forces it off.
        self._code_enable_network = (
            settings.code_execution_enable_network
            if code_enable_network is None
            else (settings.code_execution_enable_network and code_enable_network)
        )
        self._budget = _RunBudget()
        self._tool_names: tuple[str, ...] = tuple(file_tool_names) + tuple(network_tool_names)
        missing = [name for name in self._tool_names if registry.get(name) is None]
        if missing:
            raise ValueError(f"Environment backend requires registered tools that are missing: {sorted(missing)}")
        self._registry = registry
        self._code_sandbox = code_sandbox
        if include_code_execution:
            if not settings.code_sandbox_enabled:
                raise ValueError("Code execution requested but settings.code_sandbox_enabled is disabled")
            if self._code_sandbox is None:
                from app.services.code_sandbox import QianzhiCodeSandbox

                self._code_sandbox = QianzhiCodeSandbox()
        self._tools: list[AgentToolDefinition] = [
            self._wrap_tool(registry.get(name)) for name in self._tool_names
        ]
        if include_code_execution:
            self._tools.append(self._build_code_tool())

    # ── BackendProtocol ─────────────────────────────────────────────────────

    def list_tools(self) -> list[AgentToolDefinition]:
        return list(self._tools)

    def reset(self) -> None:
        """Fresh per-run budget; the middleware calls this before new runs."""
        self._budget = _RunBudget()

    async def execute_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Direct host entry; wrapped tool executors share the same accounting."""
        context = context or {}
        result = await self._run_shared_tool(
            tool_name,
            dict(params or {}),
            session=context.get("session"),
            runtime_context={
                key: context[key]
                for key in ("workspace_id", "conversation_id", "trusted_actor_id")
                if context.get(key)
            },
        )
        return result.to_dict()

    # ── internals ───────────────────────────────────────────────────────────

    def _wrap_tool(self, definition: AgentToolDefinition) -> AgentToolDefinition:
        async def executor(payload: dict[str, Any], session: Any) -> AgentToolExecutionResult:
            return await self._run_shared_tool(definition.name, dict(payload or {}), session=session)

        return replace(definition, executor=executor)

    def _is_network_tool(self, name: str) -> bool:
        return name in NETWORK_TOOLS

    def _is_file_tool(self, name: str) -> bool:
        return name not in NETWORK_TOOLS and name != CODE_TOOL_NAME

    def _reject_over_budget(self, tool_name: str, payload: dict[str, Any]) -> AgentToolExecutionResult | None:
        budget = self._budget
        if self._is_file_tool(tool_name):
            if budget.file_operations >= self.quota.max_file_operations:
                return AgentToolExecutionResult(ok=False, summary=_QUOTA_EXHAUSTED_SUMMARY)
            if tool_name in FILE_WRITE_TOOLS:
                incoming = len(str(payload.get("content") or "").encode("utf-8"))
                if budget.file_bytes + incoming > self.quota.max_file_bytes:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary=(
                            f"环境写入额度不足：本次约 {incoming} 字节，"
                            f"已用 {budget.file_bytes}/{self.quota.max_file_bytes} 字节。"
                        ),
                    )
        elif self._is_network_tool(tool_name):
            if budget.network_requests >= self.quota.max_network_requests:
                return AgentToolExecutionResult(ok=False, summary=_QUOTA_EXHAUSTED_SUMMARY)
        else:
            if budget.code_executions >= self.quota.max_code_executions:
                return AgentToolExecutionResult(ok=False, summary=_QUOTA_EXHAUSTED_SUMMARY)
        return None

    def _account_call(self, tool_name: str, payload: dict[str, Any], result: AgentToolExecutionResult) -> None:
        budget = self._budget
        if self._is_file_tool(tool_name):
            budget.file_operations += 1
            if tool_name in FILE_WRITE_TOOLS:
                budget.file_bytes += len(str(payload.get("content") or "").encode("utf-8"))
            elif isinstance(result.data, dict) and isinstance(result.data.get("size"), int):
                budget.file_bytes += int(result.data["size"])
        elif self._is_network_tool(tool_name):
            budget.network_requests += 1
        else:
            budget.code_executions += 1

    async def _run_shared_tool(
        self,
        tool_name: str,
        payload: dict[str, Any],
        *,
        session: Any = None,
        runtime_context: dict[str, Any] | None = None,
    ) -> AgentToolExecutionResult:
        if tool_name == CODE_TOOL_NAME:
            return await self._run_code(payload)
        definition = self._registry.get(tool_name)
        if definition is None:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"环境工具 {tool_name} 不在当前注册表中",
            )
        rejection = self._reject_over_budget(tool_name, payload)
        if rejection is not None:
            return rejection
        if runtime_context:
            payload = {**payload, **runtime_context}
        try:
            result = await definition.executor(payload, session)
        except Exception as exc:  # deterministic observation; never break the run
            return AgentToolExecutionResult(
                ok=False,
                summary=f"环境工具 {tool_name} 执行失败：{str(exc)[:200]}",
                errors=[str(exc)[:200]],
            )
        self._account_call(tool_name, payload, result)
        return result

    async def _run_code(self, payload: dict[str, Any]) -> AgentToolExecutionResult:
        if self._code_sandbox is None:
            return AgentToolExecutionResult(ok=False, summary="代码执行环境未启用")
        budget = self._budget
        if budget.code_executions >= self.quota.max_code_executions:
            return AgentToolExecutionResult(ok=False, summary=_QUOTA_EXHAUSTED_SUMMARY)
        code = str(payload.get("code") or "")
        if len(code) > self.quota.code_max_source_chars:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"代码超过环境长度上限 {self.quota.code_max_source_chars} 字符。",
            )
        try:
            validated = RunCodeInput.model_validate(
                {
                    "language": payload.get("language"),
                    "code": code,
                    "input_data": payload.get("input_data") or {},
                }
            )
        except Exception as exc:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"代码执行参数无效：{str(exc)[:200]}",
                errors=[str(exc)[:200]],
            )
        try:
            sandbox_result = await self._code_sandbox.run(
                language=validated.language,
                code=validated.code,
                input_data=dict(validated.input_data),
                timeout_seconds=self.quota.code_timeout_seconds,
                enable_network=self._code_enable_network,
            )
        except Exception as exc:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"代码沙箱调用失败：{str(exc)[:200]}",
                errors=[str(exc)[:200]],
            )
        budget.code_executions += 1
        stdout = str(sandbox_result.stdout or "")[: self.quota.code_output_char_limit]
        result_payload: Any = sandbox_result.result
        rendered = json.dumps(result_payload, ensure_ascii=False, default=str) if result_payload is not None else ""
        oversized = len(rendered) > self.quota.code_output_char_limit
        # An oversized result object is dropped entirely so the model context
        # can never be flooded; only the bounded preview survives.
        data = {
            "stdout": stdout,
            "result": None if oversized else result_payload,
            "resultPreview": rendered[: self.quota.code_output_char_limit],
            "resultTruncated": oversized,
        }
        return AgentToolExecutionResult(
            ok=bool(sandbox_result.ok),
            summary=(
                f"代码执行{'成功' if sandbox_result.ok else '失败'}"
                + (f"：{str(sandbox_result.error or '')[:200]}" if sandbox_result.error else "")
            ),
            data=data,
            errors=[str(sandbox_result.error)[:200]] if sandbox_result.error else None,
        )

    def _build_code_tool(self) -> AgentToolDefinition:
        async def executor(payload: dict[str, Any], session: Any) -> AgentToolExecutionResult:
            return await self._run_code(dict(payload or {}))

        return AgentToolDefinition(
            name=CODE_TOOL_NAME,
            title="Run Code",
            description=(
                "在平台隔离代码沙箱中执行 python/javascript 代码并返回 stdout 与结果对象；"
                "每次运行有执行次数与超时预算。"
            ),
            category="environment",
            input_model=RunCodeInput,
            executor=executor,
            execute_locally=False,
            defer_loading=False,
        )

    def budget_snapshot(self) -> dict[str, int]:
        return self._budget.snapshot()


class PlatformEnvironmentMiddleware(MockBackendMiddleware):
    """环境后端中间件：贡献平台工具，并在每次新运行前重置资源预算。"""

    name = "platform_environment"
