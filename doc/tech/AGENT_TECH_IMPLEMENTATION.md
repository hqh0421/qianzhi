# Agent 技术实现与通用化对齐方案

更新时间：2026-07-02

## 1. 结论摘要

当前千智后端已经具备一套**可复用的 AgentRuntime 内核**，包括：
- 多步 tool calling loop
- 主智能体 + 子智能体调度
- workflow / knowledge 子智能体
- 进度事件与首版 trace

但当前**对外入口层仍然偏工作流 Copilot 专用**，主要通过：
- `POST /api/v1/workflows/generate/stream`
- `POST /api/v1/workflows/{workflow_id}/copilot/edit`
- `POST /api/v1/workflows/{workflow_id}/copilot/edit/stream`

来承接多智能体能力。

这意味着：
- **内核是通用的**
- **入口不是通用的**
- 现阶段多智能体能力基本绑定在“生成/编辑工作流”场景上

对齐 Sim 的下一阶段目标，不是重写 runtime，而是把它上提为一套**通用 agent session / lifecycle / trace / resource context** 架构，再把 workflow copilot 作为其中一个 branch。

---

## 1.1 2026-07-02 最新状态修正

以上结论需要更新一部分：

- 统一入口已经补上第一版：`POST /api/v1/agents/chat`
- 流式入口已经补上第一版：`POST /api/v1/agents/chat/stream`
- 通用 session resolve 入口也已补上：`/api/v1/agent/sessions/resolve`
- 通用 conversation API 已支持 `surface/scope_type/scope_id`，`workspace_agent` 新对话可以独立落库、列表、回放
- 会话消息读取已修复同时间戳下的 user/assistant 展示顺序问题
- 当前已经不是“只有 workflow 专用入口”，而是：
  - `workflow` 旧入口继续保留为兼容 facade
  - `agents/chat` 作为新的统一主入口
  - `agents/chat/stream` 作为前端无感流式入口

### 已落地的统一层

| 能力 | 文件/接口 | 当前状态 |
| :--- | :--- | :--- |
| 通用 Agent Chat | `backend/app/api/v1/agent.py` `POST /agents/chat` | 已落地 |
| 通用 Agent Chat Stream | `backend/app/api/v1/agent.py` `POST /agents/chat/stream` | 已落地首版，provider token 级流式待补 |
| 通用 Session Resolve | `backend/app/api/v1/agent_session.py` | 已落地 |
| 通用 Conversation API | `backend/app/api/v1/conversation.py` | 已支持 workflow/workspace 等 surface |
| Branch Resolver | `backend/app/services/agent_branch_resolver.py` | 已落地首版 |
| Chat Dispatcher | `backend/app/services/agent_chat_service.py` | 已落地首版 |
| Branch Handlers | `backend/app/services/agent_chat_handlers/*` | 已落地首版 |

### 当前已接入的 surface

- `workflow_copilot`
- `workspace_agent`
- `file_agent`
- `knowledge_agent`

### 仍未完全对齐 Sim 的关键点

- lifecycle 只有首版，没有完整 abort / resume / checkpoint
- `/agents/chat/stream` 当前是最终结果分块输出，不是 provider token 级真实流式
- trace 只有 workflow run 侧较完整，agent 独立 trace 仍偏弱
- 前端 workspace chat 已接通通用 session/history 首版，resource context 与 agent trace 仍需继续收口
- message governance 与企业级审计链路还没补完

## 2. 当前实现梳理

### 2.1 当前总体结构

```mermaid
flowchart LR
  User["用户"] --> WorkflowCopilot["Workflow Copilot API"]
  WorkflowCopilot --> CopilotService["copilot_service.py"]
  CopilotService --> Runtime["AgentRuntime"]
  Runtime --> Planner["主智能体 LLM"]
  Planner -->|"tool_call: workflow"| WorkflowAgent["workflow 子智能体"]
  Planner -->|"tool_call: knowledge"| KnowledgeAgent["knowledge 子智能体"]
  Planner -->|"tool_call: browser_*"| BrowserTools["浏览器工具"]
  WorkflowAgent --> WorkflowTools["workflow 只读/编辑工具"]
  KnowledgeAgent --> KnowledgeTools["知识库工具"]
  WorkflowTools --> Runtime
  KnowledgeTools --> Runtime
  BrowserTools --> Runtime
  Runtime --> CopilotService
```

### 2.2 模块职责

| 模块 | 文件 | 当前职责 |
| :--- | :--- | :--- |
| 主智能体运行时 | `backend/app/core/agent/runtime.py` | 多轮 tool calling、工具执行、子智能体委派、结果回灌 |
| 子智能体框架 | `backend/app/core/agent/subagent.py` | `SubAgentDefinition`、`SubAgentRegistry`、`run_subagent()` |
| 子智能体注册 | `backend/app/core/agent/agents/__init__.py` | 注册默认子智能体 |
| workflow 子智能体 | `backend/app/core/agent/agents/workflow_agent.py` | 工作流感知与编辑 |
| knowledge 子智能体 | `backend/app/core/agent/agents/knowledge_agent.py` | 知识库任务封装 |
| 工具注册中心 | `backend/app/core/agent/tools/registry.py` | schema、执行、结果协议、参数防御 |
| workflow 查询工具 | `backend/app/core/agent/tools/workflow.py` | get/list/search/schema/run options/upstream refs |
| workflow 编辑工具 | `backend/app/core/agent/tools/edit_workflow.py` | 批量 add/edit/delete + 自动连线/布局 |
| Copilot payload | `backend/app/core/agent/copilot_payload.py` | workflow 专用 system prompt / user message / tool schema |
| Copilot 服务编排 | `backend/app/services/copilot_service.py` | 历史消息、runtime 调用、监督重试、落消息 |
| 工作流流式入口 | `backend/app/api/v1/workflow_generate_stream.py` | SSE 包装、活动事件转发 |

### 2.3 当前主智能体可见能力

主智能体当前可直接看到两类能力：

1. 普通工具
- `browser_use_run_task`
- `browser_use_extract`
- `browser_use_screenshot`

2. 子智能体委派工具
- `workflow`
- `knowledge`

其中 workflow 子智能体内部再持有：
- `get_workflow`
- `list_nodes`
- `search_nodes`
- `get_workflow_run_options`
- `get_node_upstream_references`
- `get_block_type_metadata`
- `edit_workflow`

### 2.4 当前真实入口

虽然 `AgentRuntime` 是通用内核，但对外入口当前主要还是 workflow 场景：

| 入口 | 作用 | 是否通用 |
| :--- | :--- | :--- |
| `POST /api/v1/workflows/generate/stream` | 新建工作流并用 Copilot 填充 | 否 |
| `POST /api/v1/workflows/{workflow_id}/copilot/edit` | 非流式修改现有工作流 | 否 |
| `POST /api/v1/workflows/{workflow_id}/copilot/edit/stream` | 流式修改现有工作流 | 否 |
| `POST /api/v1/agents/{agent_id}/run` | Agent 原型运行 | 部分，但目前不是主路径 |

结论：
- 当前“多智能体系统”的主入口仍然是 **workflow copilot**
- 还没有一条**面向任意场景的统一 agent session/chat/lifecycle 入口**

---

## 3. 与 Sim 的架构对比

### 3.1 Sim 的分层方式

通过参考 `reference-projects/sim`，可以把 Sim 的 Copilot / Mothership 理解为三层：

#### 第一层：通用会话与生命周期层

核心入口：
- `apps/sim/lib/copilot/request/lifecycle/run.ts`
- `runCopilotLifecycle(...)`

这层负责：
- 发起统一 agent 请求
- 处理流式事件
- 执行工具
- 管理 resume / abort / async continuation
- 汇总 trace / usage / content / toolCalls

这才是 Sim 真正的“通用 agent 编排入口”。

#### 第二层：场景分支层

核心分流：
- `apps/sim/lib/copilot/chat/post.ts`
- `resolveBranch(...)`

它会判断当前请求属于：
- workflow copilot
- workspace mothership
- 其他上下文分支

然后决定：
- chat 类型
- 资源上下文
- workspace / workflow scope
- 走哪个 Go route

#### 第三层：具体业务面

例如：
- workflow builder 右侧 Copilot
- workspace 级 mothership chat
- 文件上下文
- 资源附件
- A2A / file generation / logs / tables 等能力

### 3.2 Sim 的关键特征

| 能力 | Sim | 千智当前 |
| :--- | :--- | :--- |
| 通用 agent lifecycle | 有 | 无统一外部入口 |
| workflow / workspace 双分支 | 有 | 基本只有 workflow 分支 |
| chat/session 抽象 | 通用 copilot chat | conversation 仍偏 workflow |
| 资源附件上下文 | 文件/资源分离建模 | `attachments` 刚接入 schema，尚未深入消费 |
| 统一 trace 生命周期 | 有独立 request/stream/trace 体系 | workflow run 首版 trace，agent 独立 trace 未完整统一 |
| resume / abort / pending stream 管理 | 有 | 仅基本 streaming，无完整 checkpoint/resume |
| tool 执行上下文 | 完整 request context | 目前主要靠 tool registry + workflowId 注入 |
| 入口语义 | 通用 chat / execute | generate / workflow copilot 偏场景化 |

### 3.3 差距的本质

千智当前不是“没有多智能体”。

真正的差距是：
- **Sim 把多智能体能力产品化成了通用入口**
- **千智目前只把多智能体能力嵌入到了 workflow copilot**

因此后续对齐重点应该是：
- 抽象统一入口
- 抽象统一 session
- 抽象统一 context / trace / attachment / resource 模型
- 让 workflow copilot 成为一个 branch，而不是唯一主路径

---

## 4. 当前问题定义

### 4.1 当前设计为什么不够通用

#### 问题 1：入口绑定 workflow 场景

当前 `copilot_service.py` 的 prompt 构建、监督规则、工具暴露都假设任务目标是：
- 查看当前工作流
- 编辑当前工作流
- 输出 workflowDiff

这使它天然不适合作为：
- 通用企业助理
- 文件分析助理
- 知识库助手
- workspace 级运维助理
- 数据查询 / 资源编排助理

#### 问题 2：session 绑定 workflow conversation

当前 conversation 更像是：
- 某个 workflow 下的对话历史

还不是：
- 一个带资源上下文、附件、trace、abort/resume 能力的通用 agent session

#### 问题 3：payload 构造是 workflow 专用

`copilot_payload.py` 当前产出的是 workflow 专用 payload：
- 节点目录
- workflow snapshot
- edit_workflow 工具规则

缺少：
- workspace context payload
- file/resource context payload
- 可插拔 surface payload builder

#### 问题 4：trace 还没有完全沉到统一生命周期

当前 trace 已经能落到 workflow run 并做前端展示，这是重要基础。

但离 Sim 的统一架构仍有差距：
- workflow run trace 与 copilot stream progress 还未完全统一成同一条通用 request trace
- agent 独立运行缺少完整 trace tree
- 会话级 message governance 快照还未沉淀
- attachment/resource 的来源、脱敏、引用链路还不完整

---

## 5. 通用化目标架构

### 5.1 目标分层

建议按下面四层重构：

```mermaid
flowchart TD
  A["Agent API / Chat API / Execute API"] --> B["Agent Session Lifecycle"]
  B --> C["Branch Resolver"]
  C --> D1["Workflow Copilot Branch"]
  C --> D2["Workspace Agent Branch"]
  C --> D3["File / Knowledge / Ops Branch"]
  D1 --> E["AgentRuntime"]
  D2 --> E
  D3 --> E
  E --> F["Tool Registry / SubAgent Registry / Trace"]
```

#### 第一层：统一入口层

新增或抽象一个通用入口，形态应类似：
- `POST /api/v1/agent/sessions`
- `POST /api/v1/agent/chat`
- `POST /api/v1/agent/execute`

它不应该只表达“生成工作流”，而应该表达：
- 向某个 agent surface 发送一条消息
- 携带上下文 / 附件 / 资源 / scope
- 返回流式事件 / 非流式结果 / trace 元数据

#### 第二层：session lifecycle 层

这一层负责：
- resolve or create session
- 读取历史消息
- 处理附件与资源上下文
- 统一 trace / request_id / stream_id
- stop / abort / resume / checkpoint

#### 第三层：branch resolver 层

按请求上下文分流：
- workflow branch
- workspace branch
- file branch
- knowledge branch
- future: ops / search / table / browser heavy branch

#### 第四层：runtime 层

这一层尽量复用现有 `AgentRuntime`，不重写。

---

## 6. 推荐改造路线

### 6.1 Phase 1：先抽象，不改大逻辑

目标：把“workflow 专用 Copilot 编排”拆出一个通用壳层。

建议新增抽象：

| 新模块 | 目标 |
| :--- | :--- |
| `agent_session_service.py` | 统一 session 创建、历史读取、消息落库 |
| `agent_branch_resolver.py` | 根据 workflowId / workspaceId / mode / attachments 决定 branch |
| `agent_payload_builder.py` | 根据 branch 构造 system prompt / user context |
| `agent_trace_service.py` | 统一 runtime progress / stream event / persisted trace 映射 |

此阶段先做到：
- workflow copilot 仍然是唯一 branch
- 但 API 不再直接绑定 generate/edit 语义

### Phase 1 成功标准

- runtime 仍然复用现有实现
- `copilot_service.py` 不再同时承担“session + payload + supervise + branch”的所有责任
- 为新 branch 预留稳定扩展点
- 旧的 workflow generate/edit/edit-stream 路由继续保留，只作为统一 agent chat 入口的兼容 facade

### 6.2 Phase 2：补通用 session

目标：把 conversation 升级成通用 agent session。

session 需要统一承载：
- `session_id`
- `scope_type`：workflow / workspace / global
- `scope_id`
- `surface`：workflow_copilot / workspace_agent / file_agent / knowledge_agent
- `messages`
- `attachments`
- `resource_refs`
- `active_stream_id`
- `trace_summary`

此阶段的结果是：
- workflow 不再是唯一一等公民
- 同一套 agent UI / API 可以挂多种 surface

### 6.3 Phase 3：补 branch 与资源模型

至少建议扩出这几个 branch：

| Branch | 说明 |
| :--- | :--- |
| `workflow_copilot` | 当前主路径，负责生成/编辑工作流 |
| `workspace_agent` | 面向企业空间内的通用问题、资源导航、任务编排 |
| `knowledge_agent` | 以 KB 为主上下文的问答 / 检索 / 摘要 |
| `file_agent` | 以附件和文件解析为主的提取 / 摘要 / 结构化处理 |

这里要统一：
- `attachments`
- `resource_refs`
- `contexts`
- `citations`

避免附件字段只停留在“兼容接收，不实际消费”。

### 6.4 Phase 4：补完整生产能力

目标对齐 Sim 的企业级可用性：
- abort / resume / checkpoint
- session 并发保护
- 更细粒度 trace store
- message governance snapshot
- PII 脱敏
- trace 导出与检索
- 工具执行上下文隔离

---

## 7. 当前建议的 API 方向

以下是建议方向，不代表本轮已实现。

### 7.1 通用发送消息

```text
POST /api/v1/agent/chat
```

请求体建议包含：
- `sessionId?`
- `workflowId?`
- `workspaceId?`
- `surface`
- `message`
- `attachments`
- `resourceRefs`
- `stream`

### 7.2 workflow 专用入口保留为 branch alias

现有接口可保留，但语义降级为 branch alias：
- `POST /api/v1/workflows/generate/stream`
- `POST /api/v1/workflows/{workflow_id}/copilot/edit`
- `POST /api/v1/workflows/{workflow_id}/copilot/edit/stream`

它们内部转发到统一 agent lifecycle，而不是继续自己维护完整编排。

### 7.3 通用 session 管理

```text
POST   /api/v1/agent/sessions
GET    /api/v1/agent/sessions/{session_id}
GET    /api/v1/agent/sessions/{session_id}/messages
POST   /api/v1/agent/sessions/{session_id}/abort
POST   /api/v1/agent/sessions/{session_id}/resume
```

---

## 8. 对现有代码的影响评估

### 8.1 可以复用的部分

这些不用推翻：

| 模块 | 处理建议 |
| :--- | :--- |
| `core/agent/runtime.py` | 继续作为通用 runtime 内核 |
| `core/agent/subagent.py` | 保留并继续扩子智能体体系 |
| `core/agent/tools/registry.py` | 保留为统一工具层 |
| `core/agent/tools/edit_workflow.py` | 保留为 workflow branch 专属核心工具 |
| `core/agent/tools/workflow.py` | 保留为 workflow branch 查询工具 |
| `workflow_trace_service.py` | 继续演进成更通用 trace 映射层 |

### 8.2 需要下沉/拆分的部分

| 当前模块 | 问题 | 目标 |
| :--- | :--- | :--- |
| `services/copilot_service.py` | 承担过多：session、payload、监督、workflow branch 编排 | 拆成 session / branch / payload / supervise 多层 |
| `core/agent/copilot_payload.py` | workflow 专用命名过重 | 抽成通用 payload builder + workflow branch payload |
| `api/v1/workflow_generate_stream.py` | 既做 SSE 包装又挂业务兼容逻辑 | 后续只做 workflow branch facade |
| `schemas/copilot.py` | 偏 workflow edit 请求/响应 | 追加通用 agent session schema |

---

## 9. 当前状态判断

### 已完成

- 主从进程内多智能体框架
- workflow / knowledge 子智能体
- 主智能体多步 tool loop
- workflow Copilot 历史消息闭环
- workflow run 首版 trace 可视化与持久化

### 部分完成

- agent trace 生产化
- attachments 接口兼容
- agent 原型 API
- workflow 右侧 Copilot 会话体验

### 未完成但必须补

- 通用 agent lifecycle 入口
- workflow / workspace branch resolver
- 通用 session 抽象
- 资源上下文与附件消费
- resume / abort / checkpoint
- agent 独立 trace tree
- message governance / PII / export

---

## 10. 下一步建议顺序

建议按下面顺序推进，而不是继续在 `generate/stream` 上堆能力：

1. 抽 `agent session` 服务层
2. 抽 `branch resolver`
3. 抽 `payload builder`
4. 让 workflow copilot 改为 branch
5. 新增 workspace 级通用入口
6. 补 attachment / resource context 真正消费
7. 补统一 trace lifecycle
8. 再扩更多子智能体

如果跳过前 4 步直接继续加子智能体，只会让当前 workflow 专用入口越来越臃肿，后续迁移成本更高。

---

## 11. 关键文件索引

### 当前千智代码

| 文件 | 说明 |
| :--- | :--- |
| `backend/app/core/agent/runtime.py` | 通用 agent runtime 内核 |
| `backend/app/core/agent/subagent.py` | 子智能体框架 |
| `backend/app/core/agent/agents/workflow_agent.py` | workflow 子智能体 |
| `backend/app/core/agent/agents/knowledge_agent.py` | knowledge 子智能体 |
| `backend/app/core/agent/tools/registry.py` | 工具注册/执行 |
| `backend/app/core/agent/tools/workflow.py` | workflow 查询工具 |
| `backend/app/core/agent/tools/edit_workflow.py` | workflow 编辑工具 |
| `backend/app/core/agent/copilot_payload.py` | workflow 专用 payload 构造 |
| `backend/app/services/copilot_service.py` | workflow copilot 编排主入口 |
| `backend/app/services/copilot/session_service.py` | workflow copilot 会话解析与历史注入 |
| `backend/app/services/copilot/runtime_service.py` | workflow copilot 对 AgentRuntime 的调用封装 |
| `backend/app/services/copilot/supervision_service.py` | workflow diff 收集、监督、自动重试判定 |
| `backend/app/services/copilot/response_service.py` | workflow copilot assistant 内容整形 |
| `backend/app/services/agent_branch_resolver.py` | 通用 agent branch 解析骨架（当前先落 workflow_copilot） |
| `backend/app/services/agent_session_service.py` | 通用 agent session 解析；会话 scope 已泛化为 `surface/scope_type/scope_id` |
| `backend/app/services/agent_chat_service.py` | 通用 agent chat 主链；当前已切到 dispatcher + handler registry 结构 |
| `backend/app/services/agent_chat_handlers/workflow_copilot_handler.py` | workflow_copilot branch handler，复用旧 copilot facade 保持前端无感 |
| `backend/app/services/agent_chat_handlers/workspace_agent_handler.py` | workspace_agent branch handler，先提供工作区级通用对话闭环 |
| `backend/app/services/agent_chat_handlers/file_agent_handler.py` | file_agent branch handler，首版真实消费附件并解析文件内容 |
| `backend/app/services/agent_chat_handlers/knowledge_agent_handler.py` | knowledge_agent branch handler，首版真实调用知识库检索 |
| `backend/app/services/agent_chat_handlers/common.py` | 通用 turn 日志、资源摘要、模型调用辅助层 |
| `backend/app/api/v1/agent_session.py` | 通用 agent session resolve API |
| `backend/app/api/v1/agent.py` `POST /agents/chat` | 通用 agent chat API |
| `backend/app/api/v1/workflow_generate_stream.py` | workflow 生成/编辑 SSE 入口 |

### 参考 Sim 代码

| 文件 | 说明 |
| :--- | :--- |
| `reference-projects/sim/apps/sim/lib/copilot/request/lifecycle/run.ts` | 通用 copilot lifecycle |
| `reference-projects/sim/apps/sim/lib/copilot/chat/post.ts` | 统一消息入口与 branch 分流 |
| `reference-projects/sim/apps/sim/lib/copilot/chat/lifecycle.ts` | 通用 chat/session 生命周期 |
| `reference-projects/sim/apps/sim/app/api/mothership/execute/route.ts` | workspace/mothership 通用执行入口 |
| `reference-projects/sim/apps/sim/app/api/mothership/chats/route.ts` | workspace 级 chat 会话 |
| `reference-projects/sim/apps/sim/app/workspace/[workspaceId]/w/[workflowId]/components/panel/panel.tsx` | workflow 右侧 copilot 面板 |
