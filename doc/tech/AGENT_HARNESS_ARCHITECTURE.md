# 千智 Agent Harness 技术架构方案

版本：V1.0

更新时间：2026-08-20

状态：Phase 1 骨架已实现（create_agent、MockBackend、场景包、run-scenario），待接入真实模型与 runtime hook

关联文档：

- [V2 高码子智能体开发与同步产品规划](../prd/v2/09-agent-code-development.md)
- [Mock 服务与演示中心产品规划](../prd/MOCK_DEMO_CENTER.md)
- [主流 Agent 框架架构对比与千智高码框架优化方向](AGENT_FRAMEWORK_COMPARISON.md)
- [Agent 技术实现与通用化对齐方案](AGENT_TECH_IMPLEMENTATION.md)
- [V1 超级智能体架构基线](AGENT_V1_ARCHITECTURE_BASELINE.md)

---

## 1. 结论摘要

千智当前已经具备 Agent **framework**（`SubAgentDefinition`、`AgentToolRegistry` 等抽象）和 **runtime**（`AgentRuntime`、`run_subagent`），但缺少面向开发者的一层 **harness**。本方案计划在现有 runtime 之上新增 `backend/app/core/agent/harness/`，提供类似 DeepAgents `create_agent()` 的组装层，使内部开发者和未来高码用户能够通过一个函数、一个场景包快速搭建可演示、可评测、可发布的智能体。

**核心设计原则：**

1. **不替换 runtime**：harness 是 `AgentRuntime` 的组装器和配置层，不重写循环。
2. **middleware 是主要扩展机制**：跨场景能力（mock 工具注入、子智能体、权限、上下文摘要、trace）通过可插拔 middleware 实现。
3. **backend 抽象隔离运行环境**：mock 服务、工作区资源、文件系统、skill runner 都通过统一 backend 协议接入。
4. **场景包即 Agent Package 雏形**：今天的演示场景包直接对齐 V2 高码标准的 `AgentDefinition`。
5. **SaaS 形态优先**：保持 HTTP + SSE + 状态落库，不学 CLI 长活进程形态。

---

## 2. 背景与问题

### 2.1 当前现状

千智后端已经具备可复用的 Agent 内核：

- `AgentRuntime`：多轮 tool-calling 循环
- `SubAgentDefinition` / `SubAgentRegistry`：子智能体定义与注册
- 6 个领域子智能体：`workflow`、`knowledge`、`research`、`file`、`data`、`skill`
- 统一入口：`workspace_agent` 已接入 `AgentRuntime`
- 工具注册中心：`AgentToolRegistry` + 渐进式工具发现
- Mock Server：独立 Express 服务，支持场景切换

但这些能力分散在不同模块，新增一个演示场景需要：

1. 写 Python 模块 → 导出 `DEFINITION` → 注册到 `SubAgentRegistry`
2. 或者在 UI 中用自然语言生成 Agent Draft Spec
3. 手动把工作流 HTTP 节点指向 mock-server
4. 手动准备演示数据、复位、断言

**缺少一个“把模型 + 工具 + mock + 子智能体 + 评测”快速组装起来的开发者层。**

### 2.2 参考：DeepAgents 的分层方式

DeepAgents（`reference-projects/langchain-ai_deepagents`）的分层非常清晰：

```text
Deep Agents      opinionated harness: defaults, middleware, backends, profiles
LangChain        agent abstraction: model + tools + middleware -> agent loop
LangGraph        runtime: state, checkpoints, streaming, interrupts
```

- `create_deep_agent()` 是组装入口
- middleware 通过 `wrap_model_call()` 拦截每次 LLM 请求，实现动态工具过滤、prompt 注入、上下文压缩
- backend 协议统一文件/执行/存储能力
- profile 针对不同模型/供应商调优
- 子智能体通过 `task` 工具委派

千智可以对齐这一分层思想，但 runtime 用现有 `AgentRuntime` 而不是 LangGraph。

---

## 3. 千智 Agent 三层映射

| 层级 | 职责 | LangChain 生态 | 千智当前 | 千智目标 |
| :--- | :--- | :--- | :--- | :--- |
| **Framework** | 抽象组件与协议 | `BaseTool`、`BaseChatModel`、`Runnable` | `SubAgentDefinition`、`AgentToolDefinition`、`AgentToolRegistry`、`SubAgentRegistry` | 扩展为 `AgentDefinition` 协议，支持声明式定义 |
| **Runtime** | 执行引擎 | `LangGraph.StateGraph`、`Pregel` | `AgentRuntime.run()`、`run_subagent()` | 继续复用并补齐 checkpoint / trace |
| **Harness** | 开发者组装层 | `deepagents.create_deep_agent()` | Phase 1 内部骨架：`create_agent()`、`MockBackend`、场景包 loader/runner | V2 补齐 runtime hooks、治理 middleware 与 Agent Package |

本方案聚焦 **Harness 层**。Phase 1 只作为 V1 验证期的内部开发工具，不属于 V1
超级智能体生产基线；V1 正式能力仍以 Framework + Runtime 和
`AGENT_V1_ARCHITECTURE_BASELINE.md` 为准。

---

## 4. Harness 层总体架构

### 4.1 位置

```text
backend/app/core/agent/
├── runtime.py              # 现有 runtime 内核
├── subagent.py             # 现有子智能体框架
├── tools/                  # 现有工具层
└── harness/                # 新增 harness 层
    ├── __init__.py
    ├── create_agent.py     # 主入口 create_agent()
    ├── state.py            # QianzhiAgentState
    ├── middleware/
    │   ├── base.py         # AgentMiddleware 协议
    │   ├── mock_backend.py # mock 服务工具注入
    │   ├── subagents.py    # 子智能体委派
    │   ├── skills.py       # skill 加载
    │   ├── memory.py       # prompt 片段/记忆注入
    │   ├── permissions.py  # 工具执行权限/审批
    │   ├── summarization.py# 上下文摘要
    │   ├── tool_exclusion.py
    │   └── trace.py        # trace 收集
    ├── backends/
    │   ├── protocol.py     # BackendProtocol
    │   ├── mock.py         # mock-server backend
    │   ├── workspace.py    # 工作区资源 backend
    │   ├── filesystem.py   # 文件系统 backend
    │   └── sandbox.py      # skill-runner / sandbox backend
    ├── profiles/
    │   ├── __init__.py
    │   └── harness_profiles.py
    └── scenarios/
        ├── loader.py       # 场景包加载
        └── runner.py       # 场景运行/评测
```

### 4.2 调用关系

```text
场景包 / 开发者代码
  ↓
create_agent(model, tools, backend=MockBackend(...), subagents=[...], ...)
  ↓
组装 middleware 栈 + backend + profile + subagents
  ↓
构造 SubAgentDefinition / AgentRuntime 配置
  ↓
AgentRuntime.run()  ← 复用现有 runtime
  ↓
调用 backend 提供的工具 / 子智能体
  ↓
Mock Server / 工作区资源 / Skill Runner
```

---

## 5. 核心抽象

### 5.1 `create_agent()` 入口

`create_agent()` 是 harness 的唯一主入口，语义参考 DeepAgents 的 `create_deep_agent()`，但返回千智的 `AgentRuntime` 实例或可调用对象。

```python
# backend/app/core/agent/harness/create_agent.py
from backend.app.core.agent.harness.middleware.base import AgentMiddleware
from backend.app.core.agent.harness.backends.protocol import BackendProtocol
from backend.app.core.agent.harness.state import QianzhiAgentState
from backend.app.core.agent.runtime import AgentRuntime


def create_agent(
    model: str | ModelConfig | None = None,
    tools: Sequence[AgentToolDefinition | dict] | None = None,
    *,
    system_prompt: str | None = None,
    middleware: Sequence[AgentMiddleware] = (),
    subagents: Sequence[SubAgentSpec | CompiledSubAgent] | None = None,
    skills: list[str] | None = None,
    memory: list[str] | None = None,
    permissions: list[ToolPermission] | None = None,
    backend: BackendProtocol | None = None,
    interrupt_on: dict[str, bool] | None = None,
    state_schema: type[QianzhiAgentState] | None = None,
    scenario: str | None = None,
    max_steps: int = 10,
    execution_mode: str = "react",
    name: str | None = None,
) -> AgentRuntime:
    """创建一个配置好的千智 Agent。

    Args:
        model: 模型标识或模型配置。为空时使用工作区默认 LLM。
        tools: 附加工具列表，与 backend/middleware 注入的工具合并。
        system_prompt: 系统提示词。
        middleware: 调用方自定义 middleware，插入在核心 middleware 之后、
            profile/tail middleware 之前。
        subagents: 子智能体声明。支持声明式 SubAgentSpec 或预编译的 CompiledSubAgent。
        skills: Skill 来源路径列表，由 SkillsMiddleware 加载。
        memory: 记忆文件路径列表，由 MemoryMiddleware 注入 system prompt。
        permissions: 工具执行权限规则。
        backend: 后端实现，默认 MockBackend 或 WorkspaceBackend。
        interrupt_on: 哪些工具需要人工审批。
        state_schema: 自定义 state schema，必须继承 QianzhiAgentState。
        scenario: 场景名称，等价于 backend=MockBackend(scenario=...)。
        max_steps: 最大步数。
        execution_mode: 执行策略，如 react / plan_and_execute。
        name: Agent 名称，用于 trace 和日志。
    """
```

**设计说明：**

- `model` 支持字符串（如 `"default-llm"`、 `"openai:gpt-5.5"`）或 `ModelConfig` 对象，由 `resolve_model()` 解析为千智内部模型标识。
- `backend` 和 `scenario` 是互斥便利参数；传 `scenario` 时自动构造 `MockBackend`。
- 返回 `AgentRuntime` 实例，调用方可以直接调用 `.run()`，或者由 harness 的 scenario runner 批量执行。

### 5.2 Middleware 协议

Middleware 是 harness 的核心扩展机制。每个 middleware 可以在 model 调用前/后、工具执行前后、agent 启动/结束时插入逻辑。

```python
# backend/app/core/agent/harness/middleware/base.py
from abc import ABC, abstractmethod
from typing import Any
from backend.app.core.agent.runtime import AgentRuntimeContext


class AgentMiddleware(ABC):
    """Agent Harness middleware 基类。"""

    name: str

    # 可选：本 middleware 贡献的工具
    tools: list[AgentToolDefinition] | None = None

    # 可选：本 middleware 贡献的 state 字段
    state_schema: type | None = None

    async def before_agent(
        self,
        context: AgentRuntimeContext,
        state: QianzhiAgentState,
    ) -> QianzhiAgentState:
        """Agent 启动前调用。"""
        return state

    async def on_model_request(
        self,
        context: AgentRuntimeContext,
        request: ModelRequest,
    ) -> ModelRequest:
        """调用 LLM 前调用，可修改 tools / system_prompt / messages。"""
        return request

    async def on_model_response(
        self,
        context: AgentRuntimeContext,
        response: ModelResponse,
    ) -> ModelResponse:
        """LLM 返回后调用。"""
        return response

    async def on_tool_execution(
        self,
        context: AgentRuntimeContext,
        tool_call: ToolCall,
        result: ToolResult,
    ) -> ToolResult:
        """工具执行后调用，可修改结果或触发审批。"""
        return result

    async def after_agent(
        self,
        context: AgentRuntimeContext,
        state: QianzhiAgentState,
        result: AgentResult,
    ) -> AgentResult:
        """Agent 结束后调用。"""
        return result
```

**关键设计点：**

- middleware 通过 `on_model_request` 动态修改模型请求，这是实现“工具渐进注入、prompt 注入、上下文压缩”的基础。
- middleware 可以贡献 `tools` 和 `state_schema`。
- 与 DeepAgents 不同，千智的 middleware 直接作用于 `AgentRuntime` 的每一步，而不是 LangGraph 的 graph node。

### 5.3 Middleware 默认栈

参考 DeepAgents 的默认栈，千智 harness 的默认 middleware 顺序如下：

```text
Base stack（核心脚手架）：
  - SkillsMiddleware            (if skills provided)
  - MockBackendMiddleware       (if backend is MockBackend or scenario provided)
  - WorkspaceBackendMiddleware  (if backend is WorkspaceBackend)
  - FilesystemMiddleware        (文件工具)
  - SubAgentMiddleware          (if subagents provided)
  - SummarizationMiddleware
  - PatchToolCallsMiddleware

  <-- user middleware inserted here -->

Tail stack：
  - profile extra_middleware
  - ToolExclusionMiddleware
  - TraceMiddleware
  - MemoryMiddleware              (if memory provided)
  - HumanInTheLoopMiddleware      (if interrupt_on or interrupt-mode permissions)
```

**受保护脚手架：** `MockBackendMiddleware`、`WorkspaceBackendMiddleware`、`FilesystemMiddleware`、`SubAgentMiddleware` 不能从默认栈中排除，否则核心能力会静默失效。

### 5.4 Backend 协议

Backend 抽象 agent 与外部运行环境的交互。千智的 backend 协议参考 DeepAgents 的 `BackendProtocol`，但针对 SaaS 平台场景裁剪。

```python
# backend/app/core/agent/harness/backends/protocol.py
from abc import ABC, abstractmethod
from typing import Any
from backend.app.core.agent.tools.registry import AgentToolDefinition


class BackendProtocol(ABC):
    """Agent Harness backend 协议。"""

    @abstractmethod
    def list_tools(self) -> list[AgentToolDefinition]:
        """返回本 backend 提供的工具列表。"""
        ...

    @abstractmethod
    async def execute_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        context: AgentRuntimeContext,
    ) -> ToolResult:
        """执行一个工具调用。"""
        ...

    @abstractmethod
    def reset(self) -> None:
        """复位 backend 状态（演示场景用）。"""
        ...
```

**首批 backend 实现：**

| Backend | 用途 | 对应外部服务 |
| :--- | :--- | :--- |
| `MockBackend` | 把 mock-server 路由转换为 agent 工具 | `mock-server:4100` |
| `WorkspaceBackend` | 把工作区资源（数据表、文件、知识库）暴露为工具 | 千智后端服务 |
| `FilesystemBackend` | 真实文件系统读写 | 宿主机/容器 |
| `SandboxBackend` | 受控代码/命令执行 | `qianzhi-skill-runner` / `qianzhi-sandbox` |

#### MockBackend 设计

`MockBackend` 是千智 harness 中最具平台特色的 backend，它让演示场景可以“零代码”获得一组业务工具。

```python
# backend/app/core/agent/harness/backends/mock.py
class MockBackend(BackendProtocol):
    def __init__(
        self,
        scenario: str,
        base_url: str = "http://mock-server:4100",
        routes: list[str] | None = None,
    ):
        self.scenario = scenario
        self.base_url = base_url
        self.routes = routes  # 可选白名单

    def list_tools(self) -> list[AgentToolDefinition]:
        # 1. 调用 GET /_mock/scenarios/{scenario}/routes
        # 2. 把每条路由转换为 AgentToolDefinition
        #    - HTTP method + path → tool name
        #    - path params / query / body → schema
        #    - scenario description → tool description
        ...

    async def execute_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        context: AgentRuntimeContext,
    ) -> ToolResult:
        # 1. 找到 tool_name 对应的 endpoint
        # 2. 构造 HTTP 请求，带上 X-Mock-Scenario: {scenario}
        # 3. 把 params 映射到 query / body / path
        # 4. 返回结构化 ToolResult
        ...

    def reset(self) -> None:
        # 调用 mock-server 的 reset endpoint（如果存在）
        ...
```

**示例：**

```python
from backend.app.core.agent.harness import create_agent
from backend.app.core.agent.harness.backends import MockBackend

agent = create_agent(
    model="default-llm",
    backend=MockBackend(scenario="nbyh_whxjfz"),
    system_prompt="你是外汇交易助手，帮助交易员完成询价、锁价、风控、成交。",
)
```

调用后，agent 自动获得 `forex_quote`、`forex_lock`、`forex_risk_check`、`forex_deal` 等工具，无需手动定义 schema。

### 5.5 子智能体模型

千智 harness 扩展现有 `SubAgentDefinition`，支持声明式子智能体规范。

```python
# backend/app/core/agent/harness/subagent_spec.py
class SubAgentSpec(TypedDict):
    name: str
    description: str
    system_prompt: str
    tools: NotRequired[Sequence[AgentToolDefinition | dict]]
    model: NotRequired[str | ModelConfig]
    middleware: NotRequired[list[AgentMiddleware]]
    permissions: NotRequired[list[ToolPermission]]
    skills: NotRequired[list[str]]
    memory: NotRequired[list[str]]
    max_steps: NotRequired[int]
    response_format: NotRequired[type | dict]


class CompiledSubAgent(TypedDict):
    name: str
    description: str
    runnable: AgentRuntime  # 预编译的 runtime 实例
```

**子智能体隔离规则：**

- 子智能体独立运行，不继承父 agent 的完整对话历史。
- 子智能体运行时拿到 `messages=[HumanMessage(task)]`。
- 子智能体默认继承父 agent 的 tools 和 permissions，但可以被覆盖。
- 子智能体有独立的 middleware 栈（filesystem + summarization + patch tool calls + 可选 skills/memory）。
- 子智能体返回最终 assistant 消息作为 `ToolMessage` 回灌父 agent。

**与 V1 不变量的关系：** 子智能体默认不递归，即子智能体的工具集中不再注入子智能体 schema。harness 继承这一门禁。

### 5.6 State 模型

```python
# backend/app/core/agent/harness/state.py
from typing import Any, Required, TypedDict


class QianzhiAgentState(TypedDict):
    """Harness 层统一 state 模型。"""

    messages: Required[list[Message]]
    """对话消息历史。"""

    step: int
    """当前步数。"""

    tools: list[AgentToolDefinition]
    """当前可见工具列表（由 middleware 动态计算）。"""

    extra: dict[str, Any]
    """middleware 私有状态；私有字段在传给子智能体前会被剥离。"""
```

**设计说明：**

- `QianzhiAgentState` 是 harness 层对 `AgentRuntimeState` 的包装。
- 不引入 `DeltaChannel`（千智没有 LangGraph 的 reducer 机制），但保留“middleware 私有字段”概念。
- middleware 私有字段通过 `private_state_field_names()` 收集，在子智能体边界剥离。

### 5.7 Profile 机制

Profile 用于针对不同模型/供应商调整 harness 行为。

```python
# backend/app/core/agent/harness/profiles/harness_profiles.py
@dataclass
class HarnessProfile:
    name: str
    base_system_prompt: str | None = None
    system_prompt_suffix: str | None = None
    tool_description_overrides: dict[str, str] | None = None
    excluded_tools: list[str] | None = None
    excluded_middleware: list[str] | None = None
    extra_middleware: list[AgentMiddleware] | None = None
    default_subagent: GeneralPurposeSubagentProfile | None = None
```

**首批 profile：**

- `default`：通用默认
- `openai`：OpenAI 模型适配
- `anthropic`：Anthropic 模型适配（prompt caching 等）
- `deepseek`：DeepSeek 模型适配
- `local`：本地/Ollama 模型适配

---

## 6. 场景包（Scenario Package）

### 6.1 场景包结构

场景包是 harness 层的核心交付物，也是 V2 Agent Package 的雏形。

```text
agent-scenarios/
└── forex-assistant/
    ├── agent.yaml              # Agent 定义
    ├── prompts/
    │   └── system.md           # 系统提示词
    ├── skills/                 # 可选 Skill
    ├── memory/
    │   └── AGENTS.md           # 可选记忆文件
    ├── evals/
    │   ├── smoke.yaml          # 冒烟测试
    │   └── scenario-1.yaml     # 场景评测用例
    ├── demo.yaml               # 演示脚本
    └── README.md
```

### 6.2 `agent.yaml` 示例

```yaml
id: forex-assistant
name: 外汇询价助手
version: 1.0.0
description: 辅助银行交易员完成外汇询价、锁价、风控审查与成交执行

model: default-llm
execution_mode: react
max_steps: 12

prompt:
  file: prompts/system.md

backend:
  type: mock
  scenario: nbyh_whxjfz
  base_url: http://mock-server:4100

subagents:
  - name: risk-reviewer
    description: 专门审查风控规则和高风险客户
    prompt: prompts/risk-reviewer.md
    max_steps: 5

skills:
  - ./skills/forex-report

memory:
  - ./memory/AGENTS.md

permissions:
  - tool: forex_deal
    mode: interrupt
```

### 6.3 `demo.yaml` 示例

```yaml
name: 外汇询价完整演示
description: 演示正常询价→锁价→风控→成交全流程

setup:
  - reset_backend

steps:
  - id: 1
    user: |
      我是初级交易员张伟，客户宁波海畅外贸要买入 200 万美元即期，
      请帮我询价并处理后续流程。
    expect:
      - tool_called: forex_quote
      - tool_called: forex_lock

  - id: 2
    user: |
      锁价通过了，请继续完成风控和成交。
    expect:
      - tool_called: forex_risk_check
      - tool_called: forex_deal
      - response_contains: 成交

assert:
  - type: tool_called
    tool: forex_deal
  - type: mock_state
    endpoint: GET /api/forex/trades
    jsonpath: $.data.length
    operator: gt
    value: 0
```

### 6.4 场景包加载器

```python
# backend/app/core/agent/harness/scenarios/loader.py
class ScenarioLoader:
    def load(self, path: str) -> ScenarioPackage:
        ...

    def to_agent_definition(self, package: ScenarioPackage) -> AgentDefinition:
        """把场景包转换为 AgentDefinition，供 create_agent 使用。"""
        ...
```

### 6.5 场景运行器

```python
# backend/app/core/agent/harness/scenarios/runner.py
class ScenarioRunner:
    def __init__(self, harness_factory: Callable[..., AgentRuntime]):
        self.harness_factory = harness_factory

    async def run_demo(
        self,
        package: ScenarioPackage,
        demo_name: str | None = None,
    ) -> DemoResult:
        ...

    async def run_eval(
        self,
        package: ScenarioPackage,
    ) -> EvalReport:
        ...
```

---

## 7. 与现有模块的集成

### 7.1 与 AgentRuntime 的集成

harness 不替换 `AgentRuntime`，而是：

1. `create_agent()` 组装出 `SubAgentDefinition` 和工具列表
2. 调用 `AgentRuntime(...)` 构造实例
3. `AgentRuntime.run()` 执行时，通过 hook 调用 harness middleware 的 `on_model_request` / `on_tool_execution`

如果现有 `AgentRuntime` 不支持 middleware hook，需要在其循环中增加 4 个调用点：

- model 调用前：`await middleware.on_model_request(context, request)`
- model 调用后：`await middleware.on_model_response(context, response)`
- 工具执行后：`await middleware.on_tool_execution(context, tool_call, result)`
- agent 启动/结束时：`before_agent` / `after_agent`

### 7.2 与 workspace_agent 的集成

`workspace_agent` 可以作为 harness 的一个调用方：

```text
用户请求 → workspace_agent handler → create_agent(...) → AgentRuntime.run()
```

这样 `workspace_agent` 既能享受 harness 的默认能力，又保持现有入口不变。

### 7.3 与 Mock Server 的集成

- mock-server 继续作为独立 Express 服务运行
- `MockBackend` 通过 HTTP 调用 mock-server
- 场景切换通过 `X-Mock-Scenario` header 或 `?_scenario=` query
- 演示复位调用 mock-server 的 `reset` endpoint（如果存在）

### 7.4 与 Skill Runner 的集成

- `SkillsMiddleware` 加载纯提示词 Skill：调用 `load_user_skill`
- 可执行 Skill：通过 `SandboxBackend` 调用 `qianzhi-skill-runner`
- 不破坏现有 Skill 的信任状态和沙箱隔离

### 7.5 与 V2 Agent Package 的集成

场景包的 `agent.yaml` 字段直接向 V2 的 `AgentDefinition` 对齐：

| 场景包字段 | V2 AgentDefinition 字段 |
| :--- | :--- |
| `id` | `agent_id` |
| `name` | `name` |
| `version` | `version` |
| `model` | `model` |
| `execution_mode` | `strategy` |
| `max_steps` | `max_steps` |
| `prompt` | `system_prompt_path` |
| `backend` | `resources` |
| `subagents` | `subagents` |
| `skills` | `skills` |
| `permissions` | `permissions` |
| `evals/` | `evals/` |

---

## 8. 实现阶段

### 第一阶段：Harness 骨架 + MockBackend（2-3 周）

目标：内部开发者可用 `create_agent()` 快速搭建 mock 演示场景。

交付物：

- `backend/app/core/agent/harness/` 目录结构
- `create_agent()` 基础实现
- `AgentMiddleware` 协议
- `BackendProtocol` + `MockBackend`
- 核心 middleware：`MockBackendMiddleware`、`FilesystemMiddleware`、`SubAgentMiddleware`、`PatchToolCallsMiddleware`
- `QianzhiAgentState`
- `ScenarioLoader` / `ScenarioRunner` 基础版
- 用 `nbyh_whxjfz` 重写的示例场景包 `agent-scenarios/forex-assistant/`
- `scripts/run-scenario.py` 自动运行 + 断言

### 第二阶段：完整 middleware 栈 + 评测（3-4 周）

目标：支持更复杂的演示场景和自动化评测。

交付物：

- `SkillsMiddleware`、`MemoryMiddleware`、`SummarizationMiddleware`
- `PermissionsMiddleware`、`HumanInTheLoopMiddleware`
- `TraceMiddleware`
- `WorkspaceBackend`、`FilesystemBackend`、`SandboxBackend`
- 完整 `demo.yaml` / `evals/*.yaml` 支持
- 2-3 个新场景：CRM、OA、ERP
- 与 `workspace_agent` 的集成

### 第三阶段：V2 Agent Package 对齐（1-2 个月）

目标：场景包成为正式高码开发标准的一部分。

交付物：

- `agent.yaml` schema 与 V2 `AgentDefinition` 完全对齐
- CLI/SDK：`qianzhi agent init/test/push`
- 演示中心消费场景包
- 版本、回滚、签名（跟随 V2 高码专项）

---

## 9. 风险与应对

| 风险 | 影响 | 应对 |
| :--- | :--- | :--- |
| `AgentRuntime` 缺少 middleware hook 点 | 高 | 在 runtime 中增加 4 个 hook 点；保持向后兼容 |
| middleware 栈顺序错误导致工具可见性或权限失效 | 高 | 写死默认栈顺序，单元测试覆盖；`ToolExclusionMiddleware` 必须最后 |
| 子智能体递归失控 | 中 | 继承 V1 门禁：子智能体 tools 不再注入子智能体 schema |
| MockBackend 自动生成的 tool schema 不准确 | 中 | 场景包可覆盖 schema；mock-server 路由定义补充参数类型 |
| 与 V2 AgentDefinition 设计冲突 | 中 | 场景包字段直接向 V2 对齐；必要时通过迁移器兼容 |
| 过度设计导致 V1 演示进度受影响 | 高 | 分阶段实施；第一期只服务内部演示，不进生产 |

---

## 10. 关键文件索引

| 文件 | 说明 |
| :--- | :--- |
| `backend/app/core/agent/runtime.py` | 现有 AgentRuntime 内核 |
| `backend/app/core/agent/subagent.py` | 现有子智能体框架 |
| `backend/app/core/agent/tools/registry.py` | 工具注册中心 |
| `backend/app/services/workspace_agent_catalog_service.py` | Agent Draft Spec V1 / 工作区 agent 目录 |
| `backend/app/services/agent_definition_resolver.py` | Draft Spec → SubAgentDefinition 转换 |
| `mock-server/src/router.ts` | mock-server 路由加载器 |
| `mock-server/scenarios/nbyh_whxjfz/` | 外汇演示场景 |
| `doc/prd/v2/09-agent-code-development.md` | V2 高码 Agent Package 规划 |
| `doc/prd/MOCK_DEMO_CENTER.md` | 演示中心产品规划 |
| `reference-projects/langchain-ai_deepagents/libs/ARCHITECTURE.md` | DeepAgents 架构参考 |
| `reference-projects/langchain-ai_deepagents/libs/deepagents/deepagents/graph.py` | DeepAgents create_deep_agent 实现 |

---

## 11. 验收标准

1. 开发者可以通过 `create_agent(backend=MockBackend(scenario="nbyh_whxjfz"))` 在 10 行代码内获得一个可运行的外汇演示 agent。
2. `scripts/run-scenario.py agent-scenarios/forex-assistant` 可以自动跑通 `demo.yaml` 并输出 pass/fail。
3. 新增场景只需要：创建场景目录 → 写 `agent.yaml` → 放 mock 路由/数据 → 写 `demo.yaml`。
4. 不修改 `AgentRuntime` 核心逻辑即可接入（仅增加 hook 点）。
5. 场景包字段与 V2 `AgentDefinition` 规划无冲突。
