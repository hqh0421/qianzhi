# Agent Harness 当前架构与 V2 演进边界

> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

版本：1.1

更新时间：2026-08-24

状态：Phase 1 内部预览已实现；不属于 V1 超级智能体生产基线

产品来源：[V2 Agent SDK、Harness 与高码开发](../../prd/v2/09-agent-code-development.md)

事实来源：[代码事实基线](../../CODE_SYNC_BASELINE.md)、`backend/app/core/agent/harness/`、
`backend/tests/test_agent_harness.py`

## 1. 决策

千智采用三层 Agent 架构：

| 层级 | 职责 | 当前实现 | 版本边界 |
| :--- | :--- | :--- | :--- |
| Framework | Tool、子智能体和 Registry 抽象 | `AgentToolDefinition`、`AgentToolRegistry`、`SubAgentDefinition`、`SubAgentRegistry` | V1 已冻结 |
| Runtime | 多轮模型、工具、委派、审批与状态执行 | `AgentRuntime.run()`、`run_subagent()` | V1 主链已冻结，生产治理进入 V2 |
| Harness | 面向开发者的组装和场景验证 | `create_agent()`、`MockBackend`、场景 loader/runner | Phase 1 内部预览；正式产品属于 V2 |

Harness 必须复用 Runtime，不重写 tool loop，不改变 V1 八入口、领域工具所有权、
审核路径和子智能体默认不递归等不变量。

## 2. 当前代码结构

```text
backend/app/core/agent/harness/
├── create_agent.py
├── state.py
├── subagent_spec.py
├── backends/
│   ├── protocol.py
│   └── mock.py
├── middleware/
│   ├── base.py
│   ├── filesystem.py
│   ├── mock_backend.py
│   ├── patch_tool_calls.py
│   └── subagents.py
└── scenarios/
    ├── loader.py
    └── runner.py
```

配套入口：

- `agent-scenarios/forex-assistant/`：当前唯一仓库内示例；
- `scripts/run-scenario.py`：加载并运行场景；
- `backend/tests/test_agent_harness.py`：场景加载与工具/一级子智能体注入回归。

不存在 `profiles/`、Workspace/Filesystem/Sandbox backend、Skills/Memory/Permissions middleware；
文档和调用方不得把这些 V2 目标写成当前能力。

## 3. 当前执行契约

### 3.1 `create_agent()`

`create_agent()` 返回 `HarnessAgent`，而不是裸 `AgentRuntime`。包装器负责：

1. 收集调用方工具、MockBackend 工具和一级子智能体；
2. 构造 `AgentRuntimeRunRequest`；
3. 通过 `extra_tools` / `extra_subagents` 注入现有 Runtime；
4. 调用 `AgentRuntime.run()`。

`model`、`system_prompt`、`max_steps` 和 `execution_mode` 已参与请求。`skills`、`memory`、
`permissions`、`interrupt_on`、`state_schema` 当前仅保留接口位置，不能作为已执行治理规则。

### 3.2 Runtime 注入

Runtime 在请求级 registry 中注册 `extra_tools` 和 `extra_subagents`。注入只影响当前运行，
不会持久化为工作区 Agent，也不会修改系统六领域子智能体定义。

一级子智能体仍通过 Runtime 既有 function-tool 委派执行。子智能体只获得自己声明的工具，
不会获得父级子智能体 registry，因此保持默认不递归。

### 3.3 Middleware

`AgentMiddleware` 定义了 `before_agent`、model request/response、tool execution 和
`after_agent` 接口，但当前 `HarnessAgent.run()` 只调用 `before_agent`。其余 hook 尚未接入
Runtime 循环；权限、trace、摘要等能力不能仅通过声明 middleware 获得。

### 3.4 MockBackend

`MockBackend` 将 `mock-routes.yaml` 或 mock-server 发现结果转换为 `AgentToolDefinition`，
并通过 HTTP 执行。当前安全边界是内部受控演示：

- 场景包和 base URL 来自仓库或受信配置；
- 它不是面向任意用户 URL 的通用 HTTP 工具；
- 写路由的 `write` 元数据尚未自动转化为 Runtime 审批策略；
- 生产使用前必须接入统一 URL 安全、权限、凭据和审计策略。

### 3.5 场景包与 Runner

当前 loader 支持：

- `agent.yaml`；
- `prompts/system.md`；
- `mock-routes.yaml`；
- `demo.yaml`；
- 可选 `evals/*.yaml` 读取。

Runner 当前只校验工具是否调用、回复是否包含指定文本和场景级工具断言。
`run_eval()` 复用 demo 结果，不是独立 rubric、质量评分或生产准入评测。

## 4. 与 V1 正式架构的边界

正式 Agent 架构以 [Agent 总体架构](AGENT_ARCHITECTURE.md)为准。
Harness Phase 1：

- 不进入首页统一超级智能体主链；
- 不改变确定性保守路由；
- 不扩大主智能体八入口；
- 不改变领域工具所有权；
- 不提供公共 Agent Package、CLI 或市场；
- 不作为 V1 封板退出条件。

任何让 Harness 配置影响正式工作区权限、审批或持久化 Agent Definition 的变化，都必须进入
V2 设计和架构评审。

## 5. V2 实现顺序

1. 定义统一 `AgentDefinition`、`AgentExecutionContext`、事件和结果契约；
2. 把 Runtime 的 model/tool/after 生命周期开放为类型化 hook；
3. 实现默认固定顺序的 permissions、trace、memory、summarization middleware；
4. 实现 Workspace、Filesystem、Sandbox backend，并复用平台鉴权和审计；
5. 将 V1 Draft Spec 与 Phase 1 场景包迁移到同一 Agent Package schema；
6. 提供 CLI、机器可读 eval、版本、签名、发布和回滚；
7. 演示中心消费正式 Package，不建立平行配置模型。

## 6. V2 验收门禁

- Phase 1 场景包可通过迁移器无损升级；
- middleware 顺序、短路、异常和权限交集有自动化测试；
- 写操作不能因 mock、tool 注入或自定义 middleware 绕过审批；
- 场景 eval 输出稳定的机器可读结果和非零失败退出码；
- 自定义代码只能在 Sandbox backend 执行；
- 主 Agent、子智能体和工具形成可检索 trace；
- 包版本不可变，可 diff、审批和回滚。

## 7. 维护规则

- 当前实现变化先更新代码和测试，再更新本文与代码事实基线；
- 产品范围和分期只维护在 V2 统一规划，不在本文复制用户故事和竞品表；
- 框架对比与行业调研维护在 `AGENT_FRAMEWORK_COMPARISON.md` 和 `doc/reference/`；
- 不用目标代码示例代替真实文件索引；不存在的类、目录和 hook 必须明确标为 V2。
