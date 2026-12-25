# Qianzhi-Harness · v0.2.0

千智启源统一自研的 **Python 3.12+ Agent Runtime & Harness SDK**，抽离自 `Qianzhi` V1/V2 已验证的零上游依赖执行内核（彻底摘除 LangChain / LangGraph）。

## 核心能力

- **自研线性执行内核（`engine/`）**：前缀缓存字节锁定报文（`wire.py`）、自有消息类型（`messages.py`）、`ChatModelBase`、`HostTool`、`HarnessHook`/`HookPatch`、`Middleware`/`finish_gate`、`SuspendApproval` 审批挂起与重放、时间旅行回放与 `AgentLoop`。
- **五层确定性装配（`harness/`）**：`repair → structure → context → summarization → memory`；内置悬空 `tool_calls` 自动修补、超长工具输出头尾确定性截断、CJK 感知 token 估算与边界安全压缩、任务分档软硬步数预算与停滞检测。
- **开箱即用 SDK 增强**：
  - `SqliteAgentStore`：零 Postgres 依赖的异步 SQLite（WAL）快照、审批挂起与时间旅行存储；
  - `OpenAICompatibleChatModel`：基于 `httpx.AsyncClient` 直连 Ollama / OpenAI 兼容 / 智枢 LiteLLM，内置可重试错误（`408/409/429/5xx`）退避重试；
  - `BudgetGuardMiddleware`：自动接入软限 `wrap_up_nudge` 与同参重复/振荡停滞熔断；
  - `profiles.py`：三档模型能力配置（`guarded` / `balanced` / `autonomous`），弱模型自动开启工具软报错、工具数上限（`ToolBudgetCapMiddleware`）与更高结构化自修次数；
  - `guardrails.py`：`GuardrailMiddleware` 输入/工具短路熔断器（`TripwireTriggered` / `abort_message`）；
  - `patterns.py`：统一内核之上的 4 大标准执行范式（`run_react`、`run_plan_and_execute` + `RequiredPlanMiddleware` / `DeferredToolMiddleware`、`run_structured_step` + `OutputSchemaMiddleware`、`run_verify_refine`）；
  - `create_harness_loop`：一键装配标准五层 Harness 栈与档位策略。

## 安装与测试

```powershell
# 从同步目录安装 Wheel
pip install dist/qianzhi_harness-0.2.0-py3-none-any.whl

# 本地测试
pytest tests -v
```
