# Agent 技术实现与通用化对齐方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-10｜上级入口 [技术架构总入口](../README.md)

> 文档职责：当前代码映射、兼容路径、迁移记录和实现缺口。规范性 Core/Profile 边界以[Agent 总体架构](AGENT_ARCHITECTURE.md)为准；本文中的历史目标图不得覆盖主架构。

更新时间：2026-09-01

AI 生成子智能体专项方案见 [AI_AGENT_GENERATION_ARCHITECTURE.md](AI_AGENT_GENERATION_ARCHITECTURE.md)。

V1 当前规范性拓扑、工具所有权与变更门禁以
[Agent 总体架构](AGENT_ARCHITECTURE.md)为准。本文保留早期演进分析；
带日期的旧阶段记录只用于追溯，不得覆盖该基线和本文“当前”章节。

## 1. 结论摘要

2026-09-03 增量：三层职责、已接通生命周期、高码入口和恢复边界见[三层方案](AGENT_THREE_LAYER_ARCHITECTURE.md)与[Harness 当前实现](AGENT_HARNESS_ARCHITECTURE.md)。下文早期“待补 lifecycle”描述不覆盖本次已实现范围；完整生产 trace、队列和跨实例恢复仍待治理专项。

当前千智后端已经具备一套**可复用的 AgentRuntime 内核**，包括：
- 多步 tool calling loop
- 全局主 Agent + 子智能体调度
- workflow / knowledge / research / file / data / skill 子智能体
- 进度事件与首版 trace

当前对外已经形成通用入口：

- `POST /api/v1/agents/chat`
- `POST /api/v1/agents/chat/stream`
- `workspace_agent` 作为统一产品入口，`workflow_copilot` 作为兼容的专业 surface

因此当前结论是：

- **内核和主入口已经通用化**
- **六个领域能力已收口为子智能体**
- **下一阶段重点是 lifecycle、trace、resource context、结果质量与外部集成治理**

---

## 1.1 统一入口演进记录

2026-07-02 首次完成以下统一入口能力，现继续保留：

- 统一入口已经补上第一版：`POST /api/v1/agents/chat`
- 流式入口已经补上第一版：`POST /api/v1/agents/chat/stream`
- 通用 session resolve 入口也已补上：`/api/v1/agent/sessions/resolve`
- 通用 conversation API 已支持 `surface/scope_type/scope_id`，`workspace_agent` 新对话可以独立落库、列表、回放
- 前端 conversation store 已按 `workspace:{workspaceId}:chat` / `workspace:{workspaceId}:workflow:{workflowId}` 做 context cache 隔离，避免跨工作区、主页面和工作流 Copilot 的显示层历史串台
- 会话消息读取已修复同时间戳下的 user/assistant 展示顺序问题
- 当前已经不是“只有 workflow 专用入口”，而是：
  - `workflow` 旧入口继续保留为兼容 facade
  - `agents/chat` 作为新的统一主入口
  - `agents/chat/stream` 作为前端无感流式入口

### 已落地的统一层

| 能力 | 文件/接口 | 当前状态 |
| :--- | :--- | :--- |
| 通用 Agent Chat | `backend/app/api/v1/agent.py` `POST /agents/chat` | 已落地 |
| 通用 Agent Chat Stream | `backend/app/api/v1/agent.py` `POST /agents/chat/stream` | 已落地步骤/活动/子智能体事件流，provider token 级流式待补 |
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

### 1.1.1 会话隔离边界

- 后端 conversation 按 `workspace_id/surface/scope_type/scope_id` 隔离：主页面新对话为 `workspace_agent + workspace/{currentWorkspaceId}`，工作流右侧助手为 `workflow_copilot + workflow/{workflowId}`。`default` 仅可能是旧数据兼容工作区，不是固定 scope。
- `resolve_agent_session()` 会校验传入 `conversationId` 是否属于当前 agent branch，避免跨 surface 或跨 scope 的 conversation 被用于模型上下文。
- 前端显示层也必须按 context 隔离：`useConversationStore` 当前使用 `workspace:{workspaceId}:chat` 与 `workspace:{workspaceId}:workflow:{workflowId}` 作为 context key，切换工作区或模块时保存/恢复各自消息快照。
- 点击工作流时只在 `activeModule === 'workflow'` 时加载该 workflow 的 conversation messages；主页面聊天不会再被 workflow 历史加载覆盖。

### 1.1.2 Workflow Copilot 人工确认与 checkpoint

- 当前代码已经具备 checkpoint 兜底：`copilot_service.py` 在非 dryRun 编辑前会调用 `WorkflowCheckpointService.create_checkpoint()`，保存编辑前 workflow 快照。
- 当前代码也具备首版人工确认链路：工作流编辑可走 `dryRun=true` / `apply=false`，后端生成 `workflowPreviewId`，前端展示预览卡片，用户确认后再调用 confirm 接口落库。
- 二者职责不同：preview/confirm 是“应用前审批”，checkpoint 是“应用后回滚”。企业落地应优先默认打开人工确认，但不能用 preview 替代 checkpoint。
- 后续建议增加 `manualReviewRequired` 策略字段，放在 workspace 或 workflow 配置上。开启时固定 dryRun + confirm；关闭时允许直接应用，但仍必须自动 checkpoint，并限制为有权限用户或低风险变更。

### 1.2 2026-07-06 关于 `workspace_agent` 的定位修正

需要进一步修正此前文档里对 `workspace_agent` 的描述。

当前代码事实是：

- 新对话页默认走 `surface=workspace_agent`
- 前端新对话是工作区级 conversation 入口，不再直接绑某个 workflow
- 后端 `workspace_agent` 已接入 `AgentRuntime`，不再是普通单轮 completion handler
- `workspace_agent` 与工作流 `agent` 节点已经开始共享默认监督型 Agent profile
- 当前全局主 Agent 只保留 `workflow`、`knowledge`、`research`、`file`、`data`、`skill`
  六个专业子智能体入口，以及 `search_tools` / `load_tool_detail` 两个动态工具发现入口
- 文件、数据表、Skill 和开放网络工具全部由对应子智能体独占，不能通过全局主 Agent 白名单
  或动态工具发现绕过边界
- 子智能体采用“高频核心 schema 常驻 + 其余内部工具先摘要搜索、再按需加载详情”的渐进式注入策略

目标定位则应明确为：

- `workspace_agent` 不是一个简单的“工作区聊天助手”
- 它应该成为**统一面向用户的全局主 Agent 入口**
- workflow、knowledge、research、file、data、skill 已成为其可调度的领域子智能体；
  未覆盖的 workspace MCP 和第三方集成通过受控 discovery 扩展
- 用户只面对一个统一入口，不需要先自己判断应该去工作流、知识库、文件库还是数据库页面

因此，后续架构方向不是继续把 `workspace_agent` 做成轻量问答分支，而是把它升级为：

- 统一用户入口
- 白名单控制的工具/子智能体编排层
- 意图识别 + 任务规划 + 多步执行的全局主 Agent 入口

这一定位与当前主流多智能体编排架构方向一致：

- 统一入口接收用户任务
- 平台先做保守的简单任务路由，全局主 Agent 再处理监督路径中的上下文判断和规划
- 按需搜索/加载具体工具
- 必要时委派给更专业的子智能体
- 最终把多步执行结果统一收口给用户

### 仍未完全对齐 Sim 的关键点

- lifecycle 只有首版，没有完整 abort / resume / checkpoint
- `/agents/chat/stream` 已能实时转发 `steps:init`、`step:*`、`activity`、`heartbeat`、`subagent:*`、`chunk`、`done`，但仍不是 provider token 级真实流式
- trace 只有 workflow run 侧较完整，agent 独立 trace 仍偏弱
- 前端 workspace chat 已接通通用 session/history + 进度流首版，resource context 与 agent trace 仍需继续收口
- message governance 与企业级审计链路还没补完

## 2. 当前实现梳理

### 2.1 当前总体结构

```mermaid
flowchart LR
  User["用户"] --> WorkspaceAgent["workspace_agent 统一入口"]
  WorkspaceAgent --> Router["确定性保守路由"]
  Router -->|"supervisor"| Runtime["AgentRuntime"]
  Router -->|"read-only fast path"| FastSpecialists["knowledge / research / file / data"]
  FastSpecialists -->|"knowledge / research 固定审核"| Planner
  FastSpecialists -->|"file / data 完整直返"| WorkspaceAgent
  FastSpecialists -->|"失败 / 续传 / 审批"| Runtime
  Runtime --> Planner["全局主 Agent LLM"]
  Planner -->|"tool_call: workflow"| WorkflowAgent["workflow 子智能体"]
  Planner -->|"tool_call: knowledge"| KnowledgeAgent["knowledge 子智能体"]
  Planner -->|"tool_call: research"| ResearchAgent["research 子智能体"]
  Planner -->|"tool_call: file"| FileAgent["file 子智能体"]
  Planner -->|"tool_call: data"| DataAgent["data 子智能体"]
  Planner -->|"tool_call: skill"| SkillAgent["skill 子智能体"]
  Planner --> Discovery["动态 MCP / 集成工具发现"]
  WorkflowAgent --> WorkflowTools["workflow 只读/编辑工具"]
  KnowledgeAgent --> KnowledgeTools["知识库工具"]
  ResearchAgent --> ResearchTools["开放网络与只读浏览器工具"]
  FileAgent --> FileTools["文件工具 (14个)"]
  DataAgent --> DataTools["数据表工具"]
  SkillAgent --> SkillTools["Skill 生命周期工具"]
  Runtime --> WorkspaceAgent
```

### 2.2 模块职责

| 模块 | 文件 | 当前职责 |
| :--- | :--- | :--- |
| 全局主 Agent 运行时 | `backend/app/core/agent/runtime.py` | 多轮 tool calling、工具执行、子智能体委派、结果回灌 |
| 子智能体框架 | `backend/app/core/agent/subagent.py` | `SubAgentDefinition`、`SubAgentRegistry`、`run_subagent()` |
| 子智能体注册 | `backend/app/core/agent/agents/__init__.py` | 注册默认子智能体 |
| workflow 子智能体 | `backend/app/core/agent/agents/workflow_agent.py` | 工作流感知与编辑 |
| knowledge 子智能体 | `backend/app/core/agent/agents/knowledge_agent.py` | 知识库任务封装 |
| research 子智能体 | `backend/app/core/agent/agents/research_agent.py` | 开放网络调研、动态页面升级与证据整理 |
| file 子智能体 | `backend/app/core/agent/agents/file_agent.py` | 工作区文件和文件夹生命周期 |
| data 子智能体 | `backend/app/core/agent/agents/data_agent.py` | 工作区数据表查询与写入 |
| skill 子智能体 | `backend/app/core/agent/agents/skill_agent.py` | Skill 创建、检查、更新、加载与执行 |
| 工具注册中心 | `backend/app/core/agent/tools/registry.py` | schema、执行、结果协议、参数防御 |
| workflow 查询工具 | `backend/app/core/agent/tools/workflow.py` | get/list/search/schema/run options/upstream refs |
| workflow 编辑工具 | `backend/app/core/agent/tools/edit_workflow/` | 批量 operation 引擎：add/edit/delete/insert/extract + params.connections；代码自动建边、校验、恢复挂起边、lint、targeted autolayout 与持久化 |
| Copilot payload | `backend/app/core/agent/copilot_payload.py` | workflow 专用 system prompt / user message / tool schema |
| Copilot 服务编排 | `backend/app/services/copilot_service.py` | 历史消息、runtime 调用、监督重试、落消息 |
| 工作流流式入口 | `backend/app/api/v1/workflow_generate_stream.py` | SSE 包装、活动事件转发 |

### 2.3 当前全局主 Agent 可见能力

当前共享默认监督型 Agent profile 已从“全局主 Agent 直接持有领域工具”收敛为“专业子智能体入口 +
动态工具发现入口”。默认白名单固定为：

1. 子智能体委派工具
- `workflow`
- `knowledge`
- `research`
- `file`
- `data`
- `skill`

2. 主控编排工具
- `search_tools`
- `load_tool_detail`

全局主 Agent 不再直接持有文件、数据表、Skill、开放网络或浏览器工具。workspace MCP、第三方集成和
其他运行时动态工具仍通过两段式发现/加载进入主控，但不能重新加载任何子智能体内部工具。

说明：
- 所有子智能体内部工具在运行时先按完整默认子智能体注册表计算 ownership，再筛选本轮可见
  子智能体；因此即使调用方定制白名单或隐藏某个子智能体，也不能把其内部工具暴露给全局主 Agent。
- 工作流名称和 `description` 由 `workflow_service.save_workflow_db()` 的固定元数据逻辑自动维护，`description` 用于后续智能体选择工作流工具，不再依赖 Agent 调用重命名工具。
- 会话标题由 `conversation_title_service.py` 作为固定生命周期维护：首轮 assistant 回复落库后生成短标题，写回 `conversations.title`，并在 `memory.autoTitleGenerated` 标记，避免后续轮次或用户自定义标题被覆盖。
- `SubAgentDefinition.upfront_tools` 只常驻每个领域最高频的核心 schema；其余内部工具继续通过
  子智能体自己的摘要搜索与详情加载链路按需注入。
- `workspace_agent` 的代码优先路由可让高置信、单领域、只读的 knowledge / research / file /
  data 请求直接进入对应子智能体；写操作、跨领域、多轮、附件/资源和审批恢复仍进入主控。
- knowledge / research 的预执行结果固定交给主控审核证据；file / data 的完整只读结果可以直返，
  从而控制简单任务的额外延迟。

补充说明：

- 以上全局监督、运行时与工具治理规则适用于 `workspace_agent` 默认链路，也适用于未显式覆写工具
  配置的工作流 `agent` 节点；后者仍是工作流内联子智能体，不因此成为全局主 Agent。
- `workflow_copilot` 是工作流局部编排器，保留自己的工作流编辑链路和监督重试逻辑；它复用
  `AgentRuntime` 和工具治理能力，但不称为全局主 Agent，也不承担跨领域最终交付。
- 因此“统一全局主 Agent 入口”已覆盖工作流、知识库、开放网络、文件、数据表和 Skill；
  下一步工具收口重点是为运行时未知的 MCP/第三方集成增加按类别授权的专业子智能体机制。

### 2.4 当前真实入口

虽然 `AgentRuntime` 是通用内核，但对外入口当前主要还是 workflow 场景：

| 入口 | 作用 | 是否通用 |
| :--- | :--- | :--- |
| `POST /api/v1/workflows/generate/stream` | 新建工作流并用 Copilot 填充 | 否 |
| `POST /api/v1/workflows/{workflow_id}/copilot/edit` | 非流式修改现有工作流 | 否 |
| `POST /api/v1/workflows/{workflow_id}/copilot/edit/stream` | 流式修改现有工作流 | 否 |
| `POST /api/v1/agents/{agent_id}/run` | Agent 原型运行 | 部分，但目前不是主路径 |

结论：
- 当前工作流编辑场景最成熟的入口仍然是 **workflow copilot**
- 但 `workspace_agent` 已经具备受白名单控制的多步工具编排能力，不再是纯聊天入口
- 更准确的判断是：统一全局主 Agent 入口已经起步，但默认工具面和跨资源能力仍在继续收敛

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

### 3.2 Sim / Codex / Claude Code 这类主流架构的关键特征

从当前主流多智能体产品实现看，核心共同点不是“页面长得像聊天框”，而是下面这些后端能力：

- 一个统一入口承接用户任务，而不是按能力拆很多独立入口让用户自己判断
- 全局主 Agent 承担意图识别、任务规划、工具选择、结果收口
- 专业能力以工具或子智能体暴露，例如工作流、文件、知识库、浏览器、数据库
- 默认不注入全部工具细节，而是通过工具发现/延迟加载控制上下文成本
- 用白名单或 allow-list 控制不同入口可见的工具集合

对应到千智，可对比如下：

| 能力 | 主流多智能体产品 | 千智当前 |
| :--- | :--- | :--- |
| 统一用户入口 | 有 | 新对话页已有入口，`workspace_agent` 已接入 `AgentRuntime` |
| 编排器规划 + 多步执行 | 有 | 工作流局部编排器与全局主 Agent 都已具备基础能力 |
| 工作流能力作为可调度工具/子智能体 | 有 | 已有 `workflow` 子智能体，`workspace_agent` 可直接委派 |
| 工具白名单/受控暴露 | 有 | 已具备，默认监督型 Agent profile 已开始收敛 |
| 工具 discovery / deferred loading | 有 | 全局主 Agent 与子智能体都已接入 |
| 并行工具执行 | 有（Sim 所有 provider 原生 Promise.allSettled） | 已对齐：全局主 Agent `return_exceptions=True` + 子智能体 `asyncio.gather + Semaphore` |
| 主 Agent 并发委派 | Orchestrator–Worker / parallel fan-out | 首批落地：同批 `read_only` 的 `research`、`knowledge` 可有界并发；独立 Session、失败隔离、按调用顺序聚合；其他批次串行 |
| Native supervisor 子智能体 | LangChain subagents as tools | 首批落地：一级只读专业 Agent 作为 StructuredTool，父子 checkpoint scope 隔离、工具精确白名单、结果回主 Agent 综合 |
| chat/session 抽象 | 通用 | conversation 已泛化，但各 branch 行为仍有差异 |
| 统一 trace / lifecycle | 有 | 首版已具备，仍未完整统一 |

### 3.3 工具注入策略对齐情况

当前与 Sim 的差异已经明确：

- Sim 对大量 integration / workspace 工具采用 deferred loading。
- Sim 提供类似 `list_integration_tools` / `load_integration_tool` 的两段式发现与加载链路。
- 千智此前是“全局主 Agent upfront 注入全部可见工具完整 schema + prompt 内再重复一份工具目录文本”。

当前代码落地后的对齐状态：

- 已对齐的方向：
  - `workspace_agent` 已切到 `AgentRuntime`
  - `workspace_agent` 与工作流 `agent` 节点开始共享默认监督型 Agent profile
  - 默认 upfront 能力固定为 `workflow` / `knowledge` / `research` / `file` / `data` /
    `skill` 六个子智能体入口和两个 discovery 工具；
    `web_search` / `web_fetch` / 动态网页工具不再直接暴露给全局主 Agent
  - `workspace_agent` 入口已增加保守的 code-first router：高置信、单领域、只读的
    `research` / `knowledge` / `file` / `data` 请求直接进入对应子智能体；写操作、跨领域、多轮会话、
    附件/资源上下文、审批恢复和低置信请求继续进入全局主 Agent
  - `research` / `knowledge` 预执行结果固定交给全局主 Agent 审核；`file` / `data` 的完整只读
    结果可以直返；失败、需续传或需审批时自动升级，预执行结果、引用和 token 消耗合并到最终 trace
  - 全局主 Agent 增加 `search_tools` / `load_tool_detail`
  - workspace MCP / 第三方集成等未被领域子智能体覆盖的动态工具改为默认延迟加载；
    Skill 生命周期工具归 `skill` 子智能体
  - 全局主 Agent prompt 中的工具目录不再展开全部 deferred 工具参数
  - 六个领域子智能体均采用 `upfront_tools` + discovery/load 模式，默认不一次注入全部内部工具 schema
  - 全局主 Agent 和子智能体都已采用“先摘要、后详情”的渐进式工具注入策略
  - 主 Runtime 的子智能体定义增加 `concurrency_mode`；默认 `serial`，仅显式声明 `read_only` 才能参与并发
  - `AgentRuntime.run(..., tool_session_factory=...)` 为每个并发 Worker 创建独立 Session，结束时回滚只读事务并关闭连接
  - 默认 `workspace_agent` 与 Workflow Copilot 已统一注入 `tool_session_factory`；普通工具和串行子智能体也采用每调用独立事务，成功提交，失败/异常/审批暂停回滚并关闭
  - 同一模型轮次只有全部调用均为并发安全子智能体时才 fan-out；`max_parallel_tools` 限制并发数，`asyncio.gather(return_exceptions=True)` 隔离失败并保持原调用顺序
  - Native Harness 通过 `build_native_subagent_specs()` 将一级 `read_only` 定义编译为子 Agent 工具；每次调用只传有界 `task`，从父 run/call 派生独立 `thread_scope_id`
  - Native 父子仍共享认证宿主和真实 `conversation_id`，因此事件归属与租户外键保持一致；带副作用子工具在子 checkpoint 中暂停，父线程以绑定全部子审批键的聚合 interrupt 精确恢复

- 仍未完全对齐的点：
  - 目前没有做到像 Sim 那样更细粒度的 integration 级 `list_*` / `load_*` 专用协议
  - 运行时仍使用 OpenAI `tools` 整包注入已加载工具，而不是更复杂的 server-side tool surface 管理

### 3.2.1 当前固定架构基线

从 2026-07-30 起，“前置确定性路由 + 专业快速路径 + 全局主 Agent 监督路径”是
`workspace_agent` 的正式架构，不再作为临时过渡方案：

- 路由器负责判断是否简单，不先调用全局主 Agent 模型分类。
- 快速路径当前只开放首轮、高置信、单领域、只读的 research / knowledge / file / data。
- 全局主 Agent 处理普通回答、多轮上下文、模糊任务、跨领域任务、副作用操作和升级审核。
- 开放网络工具归 research，全局主 Agent 不能通过显式配置或动态发现绕过委派。
- research / knowledge 固定升级审核；file / data 通过完整性门禁后可直返，未通过时自动升级，
  并保留完整审计和成本数据。

未来优化优先在该框架内替换路由算法、阈值和专业子智能体实现。只有固定评测证明其他拓扑在
完成率、误路由、延迟和成本上整体更优时，才允许修改该架构，并同步更新 PRD、代码事实与测试。

### 3.3 差距的本质

千智当前不是“没有多智能体”。

真正的差距是：
- **主流多智能体产品把多能力系统产品化成了统一入口**
- **千智已经把六个通用领域能力收口为子智能体，全局主 Agent 能力面刻意保持窄而稳定**
- **当前主要差距转为 trace、lifecycle、资源上下文和外部集成治理**

因此后续对齐重点应该是：
- 让 `workspace_agent` 成为统一全局主 Agent 入口
- 抽象统一 session
- 抽象统一 context / trace / attachment / resource 模型
- 让 `workflow_copilot` 从“唯一主路径”降级为“一个专业 branch / tool 能力”
- 在不扩大全局主 Agent 领域工具面的前提下，继续完善子智能体、外部集成和治理能力

---

## 4. 当前问题定义

### 4.1 当前设计为什么不够通用

#### 问题 1：统一入口已落地，生产化治理仍需补齐

当前新对话页已经统一到 `workspace_agent` surface，且后端已接入 `AgentRuntime` 与前置路由，
默认直接暴露的能力已按冻结基线收口：

- 全局主 Agent 白名单只包含六个专业子智能体入口和两个 discovery 编排工具；
  文件、数据表、Skill 和开放网络内部工具不直接暴露
- file、data 和 skill 已作为领域子智能体纳入统一入口；未覆盖的 workspace MCP 与第三方
  集成通过受控 discovery 扩展
- trace、resume、资源上下文消费等生产化能力仍未完全补齐

这意味着后续重点不是继续给全局主 Agent 堆工具，而是提高以下场景的完整度：

- 通用企业助理
- 文件分析助理
- 知识库助手
- workflow 编排入口
- 数据查询 / 资源编排助理
- 全局主 Agent 统一入口

它已经不是单纯“能落库的聊天分支”，但离完整全局主 Agent 入口还有一段距离。

#### 问题 2：`workflow_copilot` 仍然是最成熟的专业工作流主链

当前真正具备下面能力的，是 `workflow_copilot`：

- 多步 tool calling
- 子智能体委派
- discovery / load tool detail
- workflow 结果监督与重试

但它的问题是语义过窄，天然绑定“工作流编辑”场景，不适合直接拿来作为统一用户入口。

#### 问题 3：session 已泛化，但各入口的上下文构造和能力边界还没完全统一

当前 conversation/session 数据模型已经支持 `surface/scope_type/scope_id`，这一层已经比以前通用。

虽然 runtime 调度能力已经同步到 `workspace_agent`，但仍存在：

- session 是统一的
- 页面入口是统一的
- 但 prompt/profile/上下文注入/监督逻辑还没有完全统一成一套

#### 问题 4：领域能力已子智能体化，外部能力治理仍需完善

你的目标里明确提到：知识库、数据库、文件库、工作流等都应做成工具能力。

当前边界如下：

- workflow、knowledge、research、file、data、skill 已成为六个领域子智能体
- 领域内部工具由对应子智能体独占，不再沉到全局主 Agent 默认工具面
- workspace MCP、第三方集成和更多资源能力仍需完善 discovery、权限和审批治理
- `workspace_agent` 已成为监督、审核和整合层，而不是所有领域工具的直接执行层

---

## 5. 通用化目标架构

### 5.1 目标分层

建议按下面四层重构：

```mermaid
flowchart TD
  A["Agent API / Chat API / Execute API"] --> B["Agent Session Lifecycle"]
  B --> C["Branch Resolver"]
  C --> D1["Workflow Copilot Branch"]
  C --> D2["Workspace Super Agent"]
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

对前端新对话页来说，这一层对应的目标应该明确是：

- `workspace_agent` = 统一用户入口
- 不是“工作区问答”
- 而是“全局主 Agent 入口”

#### 第二层：session lifecycle 层

这一层负责：
- resolve or create session
- 读取历史消息
- 处理附件与资源上下文
- 统一 trace / request_id / stream_id
- stop / abort / resume / checkpoint

#### 第三层：branch resolver / planner 层

按请求上下文分流：
- workflow branch
- workspace branch
- file branch
- knowledge branch
- future: ops / search / table / browser heavy branch

这里要补一个非常关键的定位：

- `workspace_agent` 不应只是被动分到某个 branch
- 它本身应该是更高一层的 orchestrator / planner
- 它先理解用户意图，再决定调用哪个工具、哪个专业子智能体、或执行哪条多步链路
- `workflow_copilot` 后续更适合作为它的一个专业能力分支，而不是并列的人类主入口

#### 第四层：runtime 层

这一层尽量复用现有 `AgentRuntime`，不重写。

---

## 6. 推荐改造路线

### 6.1 Phase 1：先把 `workspace_agent` 升级为全局主 Agent 入口

目标：不一次性推翻现有实现，先让新对话页后端从“普通 completion”升级成“统一全局主 Agent 入口”。

当前该阶段已基本完成首版落地：

1. `workspace_agent` 已复用 `AgentRuntime`
2. 已有独立工具白名单和默认全局主 Agent prompt
3. 默认只注入少量白名单工具 + `search_tools` / `load_tool_detail`
4. 已可委派 `workflow`、`knowledge`
5. `web_search` 已收敛为 `research` 子智能体内部工具，全局主 Agent 通过委派执行联网调研
6. 与工作流 `agent` 节点已开始共享默认监督型 Agent profile
7. 新对话页 `/agents/chat/stream` 已补齐步骤、活动、工具、子智能体进度事件，前端 `ChatView` 可直接展示实时执行过程
8. `workspace_agent` 已显式使用 `executionMode="react"`，由全局主 Agent 按 ReAct 循环完成“决策 -> 工具调用 -> Observation -> 最终回答”
9. `workspace_agent` 已接入动态步数预算：简单任务 5 步，搜索/行情/新闻类任务 10 步，复杂分析/工作流/排查类任务 12 步，显式 `maxSteps` 上限 20
10. `AgentRuntime` 已补最终综合回答保护：最后一轮仍为工具调用且无错误时，会追加一次无工具模型调用，避免把 `Agent executed tools...` 暴露给用户
11. `web_search` 的检索轮数和来源覆盖由 Agent 根据任务复杂度与证据充分性自主决定；平台仅保留单轮最多 15 次的安全硬上限，重复参数继续复用缓存
12. 历史上下文已过滤低价值 runtime fallback，避免 `Agent executed tools...` 继续污染后续模型输入
13. `web_search` 已返回轻量质量评分，区分工具执行成功与结果相关性/可信度；时效任务会额外计算 `timeSensitive`、`recentResults`、`staleResults`，并按时间信号 + 可信来源重排候选结果
14. `web_search` 已支持动态召回计划：不显式传 `max_results` 时，根据查询类型选择 focused/balanced/broad/time-sensitive 返回规模，并从候选池中按相关性、时效、可信域名和域名多样性重排后返回，避免固定条数造成来源不稳定
15. Agent 回复已支持自动来源引用：runtime 从 `web_search` / `web_fetch` / `knowledge_search` 等工具结果抽取统一 `citations`，写入 response 与 assistant message metadata，前端通过“查看来源”按钮展开引用卡片
16. `web_fetch` 已升级为结构化静态正文读取，返回正文、Markdown、章节、元数据和质量信号；默认不启动浏览器
17. 工作流 `search` 节点采用 `search_only` / `static` / `enhanced` 三层确定性查询；完整字段、输出、兼容和同步约束见 [联网查询工作流节点技术契约](../workflow/WORKFLOW_SEARCH_NODE.md)
18. `tool_completed` progress 事件已透出搜索质量和预算信息，SSE activity 可展示质量分与剩余调用预算

### 6.1.1 统一意图确认协议

全局主 Agent、工作流局部编排器和全部子智能体的意图确认规则集中在
`backend/app/core/agent/prompt_policies.py`，避免各领域提示词各自解释“什么时候应该问用户”。

- 全局主 Agent 在任何执行、委派或写入前检查目标、对象、范围、约束、输出和完成标准；模糊请求必须二次确认。
- 只读查询只用于发现资源和核实客观技术事实，不得替用户决定偏好、目标、范围或风险取舍。
- 子智能体无法取得完整任务契约时返回机器可识别的 `[需要澄清]` 契约，不调用执行型工具。
- `create_default_subagent_registry()` 为七个内置定义注入协议；发布智能体与内联 Agent 在 resolver 层注入；
  `run_subagent()` 再做幂等兜底，保证其他调用路径也不会遗漏。
- `workspace_agent/runtime_service.py` 将快速路径的澄清结果升级给全局主 Agent，并明确要求先问用户、
  不得重新委派；工作流局部编排器复用相同的意图确认协议，但不因此成为全局主 Agent。
- Agent Draft Spec 生成器继续只生成领域指令，并按角色、边界、流程、工具、证据、验收和输出格式组织，
  不复制平台统一协议，避免上下文冗余与规则漂移。

该设计把平台恒定规则与领域提示词分层：平台策略集中注入，领域 Prompt 只描述专业完成标准；
同时使用清晰任务契约、边界情况、结构化交接和最小必要上下文，提高可测试性与多 Agent 交接稳定性。

设计依据采用主流 Agent 的共同原则，并按千智“模糊意图必须确认”的产品要求收紧：

- [OpenAI《A practical guide to building agents》](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)：
  指令应清晰、步骤应映射到具体动作或输出，并显式处理信息不完整等边界情况。
- [Anthropic《Trustworthy agents in practice》](https://www.anthropic.com/research/trustworthy-agents)：
  不确定性涉及用户意图或偏好时应停止并请求澄清，同时避免无意义地过度打断。
- [Anthropic《Building effective agents》](https://www.anthropic.com/engineering/building-effective-agents)：
  优先使用简单、可组合、可验证的模式，不用复杂提示词掩盖工具和交接边界。
- [LangChain Context engineering](https://docs.langchain.com/oss/python/langchain/context-engineering)：
  将 system prompt、消息、工具和输出结构作为独立上下文组件管理，并按执行阶段提供最小必要信息。

建议最先完成的事情：

1. `workspace_agent` 改为复用 `AgentRuntime`
2. 给 `workspace_agent` 注入受白名单控制的 upfront tools
3. 默认只注入少量常驻工具 + `search_tools` / `load_tool_detail`
4. 允许它委派 `workflow`、`knowledge` 等专业子智能体
5. 保留 conversation / stream / history 现有前端交互不变

建议新增或补齐的抽象：

| 新模块 | 目标 |
| :--- | :--- |
| `agent_session_service.py` | 统一 session 创建、历史读取、消息落库 |
| `agent_branch_resolver.py` | 根据 workflowId / workspaceId / mode / attachments 决定 branch |
| `agent_payload_builder.py` | 根据 branch 构造 system prompt / user context |
| `workspace_agent_payload.py` | 全局主 Agent 入口专用 prompt / 白名单 / planner 规则 |
| `workspace_agent_tool_policy.py` | `workspace_agent` 工具白名单与 allow-list 策略 |
| `agent_trace_service.py` | 统一 runtime progress / stream event / persisted trace 映射 |

此阶段目标（历史记录，已由 2026-07-31 六领域架构替代）：
- `workflow_copilot` 继续保留原有能力
- `workspace_agent` 当时先接入 `workflow` / `knowledge`
- API 仍维持现有统一入口，不要求前端重写
- 先把新对话真正变成“工具型入口”

### 6.1.2 子智能体 ReAct / Plan-and-Execute 自适应执行

子智能体运行内核在 `backend/app/core/agent/subagent.py`，策略选择和计划契约集中在
`backend/app/core/agent/subagent_strategy.py`。

```text
委派任务
  ↓ executionStrategy 显式覆盖？
  ├── react / plan_and_execute → 直接采用
  └── auto → 确定性复杂度评分
        ├── score < 3  → ReAct 工具循环
        └── score >= 3 → 无工具规划调用
                           ↓ 最多 8 步结构化计划
                         工具执行循环
                           ↓ 工具失败/计划失效信号
                         最多一次重规划
```

实现约束：

- `runtimeMode=react` 表示底层仍是多步 tool-calling loop；`executionStrategy` 是其上的执行编排策略，
  两个字段不能混用。
- `resolve_subagent_execution_strategy()` 只使用请求长度、子句数量、阶段表达、复杂关键词等确定性
  signals，不额外调用分类模型；显式覆盖优先。
- 简单任务直接进入原 ReAct 循环，不增加模型调用，因此相对“所有任务先规划”降低延迟和 token。
- 复杂任务通过 `_request_subagent_plan()` 做独立无工具规划；模型未返回合法 JSON 时使用单步有界
  fallback，不因规划格式失败阻断任务。
- 规划阶段若发现意图不清，直接返回 `[需要澄清]`，执行工具数保持 0。
- 工具失败或明确的计划失效数据触发一次重规划；`replanCount < 1` 是运行时硬门禁。
- 审批快照保存 `executionStrategy / activePlan / planSource / replanCount / replanReasons`。批准时重放
  原工具调用，不重新规划；拒绝时服务端向每个待执行调用写入 `rejected=true / requiresReplan=true`
  Observation，禁止执行原调用，并把必填 `approvalFeedback` 作为新约束交给全局主 Agent 重新规划。
- 审批请求使用 `approvalDecision=approve|reject`。批准必须携带完整 `approvedToolCallKeys`；拒绝不接受
  批准凭证替代建议，必须携带不超过 2000 字符的 `approvalFeedback`。状态所有权、30 分钟有效期和
  单次消费继续在服务端校验；最终 runtime state 写入 `approvalAudit`。
- 前端实现位于 `features/conversations/model|hooks|components`；卡片 UI、拒绝弹窗和动作状态由
  conversation feature controller 管理，`app/page.tsx` 仅向 `ChatWorkspace` 装配统一 `onSend`。
- progress 新增 `subagent_strategy_selected`、`subagent_plan_created`、`subagent_replanned`；最终
  `executionReport` 保留策略决策、计划、来源和重规划信息。
- 七个内置定义由 registry 统一设为 `auto`；自定义/内联 Agent 在 resolver 层读取
  `executionStrategy`，缺失时默认 `auto`。全局主 Agent 委派 schema 允许显式覆盖。

这是当前主流的“按复杂度逐步增加编排”路线，而不是所有请求统一套重型规划：

- [OpenAI Agent 实践指南](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/)
  建议从简单单 Agent 循环开始，仅在复杂度确有需要时增加编排。
- [Anthropic Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
  强调简单、可组合模式，并把 orchestrator-workers 用于无法预先固定子任务的复杂任务。
- [LangGraph Workflows and agents](https://langchain-ai.github.io/langgraph/agents/tools/)
  将动态 Agent 与显式 workflow/规划作为可组合模式，并要求用状态和事件保持可观察性。

V1 当前实现是独立规划调用、执行循环和一次重规划，不具备计划步骤级持久 checkpoint；完整可插拔
`AgentStrategy`、时间旅行、跨实例恢复和 evaluator-optimizer 仍属于 V2，文档不得提前宣称完成。

#### 6.1.2.1 通用规划引擎目标架构（2026-09-01）

Plan-and-Execute 是复杂智能体任务的通用执行模式，不属于 RPA 专用能力。规划权分为两层：全局主
Agent 是全局计划的 owner，负责跨领域任务图、委派、审批和最终交付；领域子智能体只拥有其被委派
步骤内部的局部计划。Planner 是无工具、无状态的结构化计划生成组件，不直接执行动作、推进状态或
宣布完成。

```text
Super Agent / Global Plan Owner
  -> Global Planner（按需、无工具、结构化输出）
  -> Plan Runtime（唯一状态权威）
       -> Domain Sub-agent / Local Planner
       -> Step Executor
       -> Domain Verifier
       -> Stall / Loop Detector
       -> Local Repair or Bounded Replan
  -> Final Judge
```

核心约束：

- 模型只能提出或修订计划，不能直接修改`pending/ready/running/verifying/done/blocked/failed/skipped`
  状态；状态由Plan Runtime持有并持久化。
- 工具`ok=true`只代表调用成功，不能直接推进计划。领域Verifier必须返回统一Observation：
  `outcome/stateChanged/evidence/failureCode/retryable/requiresReplan`；只有`outcome=passed`才能推进。
- 全局计划步骤声明`owner/dependencies/successCriteria`；局部计划不得修改其他领域步骤或全局目标。
- 失败优先修复当前步骤，只能修改当前及后续pending步骤；已验证步骤冻结。整体重规划有硬上限。
- Runtime根据动作指纹、URL/资源版本、Observation和状态摘要检测无进展与循环，不能只依赖工具报错。
- 长任务上下文只保留目标、当前步骤、最近动作、已确认事实、失败路径、阻塞点和下一目标；完整轨迹
  写入trace/checkpoint，不反复灌入模型上下文。
- 全部步骤完成后仍需Final Judge按整体成功条件检查证据覆盖；Judge不通过时返回缺口，不从头重跑。

首期通用协议位于`backend/app/core/agent/plan_runtime.py`。迁移顺序为：通用PlanState与Observation
协议 -> 子智能体执行循环接入 -> 局部重规划和停滞检测 -> RPA/Workflow等领域Verifier -> 全局计划
与Final Judge。现有`_request_subagent_plan()`保留为局部Planner，后续全局Planner由`AgentRuntime`
按跨领域复杂度按需调用。

当前实现状态（2026-09-01）：

- `PlanRuntimeState`已经统一维护计划版本、当前步骤、步骤状态、尝试次数、Observation、动作指纹和
  轻量上下文账本；审批快照、步骤checkpoint和结束状态均持久化完整Plan Runtime。
- 子智能体Plan-and-Execute已经接入通用Runtime；每轮只收到当前步骤，Verifier通过后才推进，失败
  优先停留当前步骤并最多局部重规划一次。已验证步骤在修订计划中冻结。
- 工作区超级智能体按确定性复杂度选择ReAct或Plan-and-Execute。复杂监督任务先做无工具全局规划，
  全局Runtime调度领域owner；简单任务不增加规划调用。
- 已接入默认领域Verifier注册表：RPA显式识别`partial/waiting_login/verification`，Workflow识别
  DAG Validation和子任务Final Judge；其他领域先使用统一工具Observation适配器。
- 已接入动作指纹与无状态变化计数，重复动作或连续无进展触发有界重规划；旧工具正文只在模型输入
  副本中压缩，持久trace仍保留完整记录。
- 子任务和全局任务结束均经过确定性Final Judge，只有全部必需步骤存在`passed`证据才返回计划成功。
  后续可在评测证明有收益时叠加独立模型Judge，但不能替代确定性门禁。

### 6.1.3 2026-07-07 主页面 Agent 运行验证

本轮排查主页面连续对话，确认当前运行路径如下：

```text
POST /api/v1/agents/chat/stream
  -> service.agent_chat
  -> workspace_agent handler
  -> services/workspace_agent/runtime_service.py
  -> code-first route decision
     -> high-confidence read-only research / knowledge / file / data: run_subagent
     -> otherwise: AgentRuntime.run
     -> incomplete specialist result: escalate to AgentRuntime.run
```

验证结论：

- 主页面新对话使用 `surface=workspace_agent`，工作流右侧助手使用 `workflow_copilot`；二者不是同一个 surface，但底层逐步收敛到同一套 runtime 和工具协议。
- 同一主页面会话内，conversation id 保持不变，历史消息会带入模型。
- 上下文压缩阈值当前为 15 轮；未达到阈值时，历史直接进入模型，不走摘要压缩。
- 股票行情、A 股大盘、板块强弱等联网问题统一委派 `research`；后续增加行情专业子智能体时，
  再由全局主 Agent 按领域路由，不直接调用底层联网工具。
- 旧逻辑下固定 5 步容易在多轮搜索后耗尽，暴露 fallback；动态步数 + 最终 synthesis + 搜索预算后，主页面行情类问题能在 3 次搜索后正常总结。
- 当前检索链路由 `research` 子智能体执行 `web_search -> web_fetch -> dynamic fallback`；
  明确且只读的联网请求可以前置执行，但结果固定回到全局主 Agent，由其审核来源覆盖、时效、
  冲突和证据缺口后整合输出。
- 工作流画布中的 `search` 节点已升级为三层确定性查询结构；它复用底层联网工具，但不继承 Research Agent 的自主规划与完成判定。
- “今天/最新/实时/价格/行情/新闻/政策/版本”等时效任务已采用时间优先评分，但时间不是唯一因子，仍会同时比较相关性和来源可信度。

与主流 agent 的差距：

- message governance 仍不完整：失败 fallback 已过滤，但过期工具结果摘要、敏感信息治理、失败原因结构化还没做。
- Observation 质量评分仍是首版：`web_search` 已有启发式 relevance/confidence/recency 信号，但 runtime 尚未自动消费评分做 query rewrite、来源升级或降级回答。
- `web_fetch` 仍是轻量静态抽取，不等于浏览器级 `open_page`；遇到 JS 渲染、反爬、登录态、复杂表格时还需要 browser fallback 或专用结构化 API。
- 缺统一 tool budget policy：目前只对 `web_search` / `web_fetch` 做了专用上限，尚未覆盖动态工具、文件工具、浏览器工具和子智能体委派。
- 缺完整 agent trace tree：质量/预算元数据已通过 progress 事件透出，但前端还不能像主流 agent 产品一样展示模型步骤、工具调用、子智能体 handoff、Observation 和最终回答的完整树。
- 路由置信度使用确定性信号与保守兜底，作为当前固定基线；轻量模型分类器、可学习路由或
  历史成功率动态阈值不是当前架构的必需项，只有评测证明收益后才考虑替换。

### Phase 1 成功标准

- `workspace_agent` 不再走单轮纯文本 completion
- `workspace_agent` 能通过工具或子智能体完成任务
- `workflow` 已成为 `workspace_agent` 可调度能力之一
- runtime 仍然复用现有实现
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

### 6.3 Phase 3：补工具白名单、branch 与资源模型

至少建议扩出这几个 branch：

| Branch | 说明 |
| :--- | :--- |
| `workflow_copilot` | 专业工作流编辑 branch；后续可逐步降级为 `workspace_agent` 的专业能力 |
| `workspace_agent` | 统一全局主 Agent 入口，负责意图识别、任务规划、工具/子智能体调度 |
| `knowledge_agent` | 以 KB 为主上下文的问答 / 检索 / 摘要 |
| `file_agent` | 以附件和文件解析为主的提取 / 摘要 / 结构化处理 |

这里要统一：
- `attachments`
- `resource_refs`
- `contexts`
- `citations`

同时补齐一层明确的工具治理：

- `workspace_agent` 有独立工具白名单
- 不同租户/工作区/页面可有不同 allow-list
- 全局主 Agent 只默认拿少量常驻能力
- 更多工具通过 discovery/load 按需进入上下文
- workflow / knowledge / file / database / browser / MCP / skill 都逐步纳入统一工具目录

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
| `core/agent/tools/edit_workflow/` | 保留为 workflow branch 专属核心工具模块 |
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
- workflow / knowledge / research / file / data / skill 六个子智能体
- 全局主 Agent 多步 tool loop
- 全局主 Agent 和子智能体并行工具执行（对齐 Sim 的 Promise.allSettled 模式：asyncio.gather + Semaphore + return_exceptions=True）
- 默认 Runtime 工具级独立 Session 与事务边界（成功提交；失败、异常和审批暂停回滚；所有路径关闭连接）
- Native LangGraph 已支持平台动态工具 JSON Schema override，覆盖工作区 MCP、动态 HTTP/Skill 和用户工作流工具；模型可见 schema 保真，call ID 与宿主身份继续隐藏注入
- Native `GraphRunResult` 已可投影为现有 `AgentRuntimeRunResponse`：正文、工具调用、引用、Token、错误和审批卡片保持公共协议，原生 checkpoint state 不向产品层泄露
- Workspace Agent 入口统一注入默认 600 秒请求 deadline；Legacy 与 Native 的主 Agent、一级子智能体、规划/复核模型和工具等待都复用同一个 `AbortSignal`。到期返回 `aborted` 与稳定 `deadline_exceeded`，事件存储只保留剩余毫秒和终止原因白名单；部署可通过 `AGENT_RUN_TIMEOUT_SECONDS` 收紧或调整上限
- Native 持久层以 PostgreSQL advisory lock 同时占用 thread 锁和跨实例容量槽，每次接管通过 sequence 生成单调 fencing token；模型/工具/最终成功前核验 owner + token，工具账本完成更新绑定 token。容量、重复运行和失权分别映射为稳定公共错误；`AGENT_NATIVE_MAX_CONCURRENT_RUNS` 默认 32，`AGENT_NATIVE_CAPACITY_WAIT_SECONDS` 默认 1 秒且服从请求 deadline，所有 API 实例必须一致
- `backend/evals/benchmark_agent_capacity.py` 提供硬边界固定负载基准，机器报告写入 `backend/evals/upstream_alignment/capacity-benchmark-report.json`；它记录准入/拒绝等待、完成吞吐、峰值活动租约与 PostgreSQL 连接占用，只以容量不变量作为门禁，不把开发机延迟冒充生产 SLA
- `backend/app/core/agent/postgres_admission_queue.py` 定义持久 admission ticket 原语：活动 thread 唯一约束、租户当前 claimed 数最少优先、同负载按创建时间 FIFO、调用方只能领取自己的公平队首票据、短事务 claim token、取消/过期、失效 claim 重领及旧 token 拒绝；`20260911_0062` 落地表与调度索引
- Native Runtime 通过 `admitted_lease()` 消费票据：进程内短连接池承载队列事务，等待本身不持有租约连接；claim 在有界 handoff 槽中取得 thread/容量锁和 fencing lease 后才完成，失败则退回或取消。公共响应仍保持容量超时拒绝，尚未开放用户排队 API/UI
- Native 公共审批恢复已兼容 `approvalId/approvalKeys/decision/feedback`：认证 thread 与当前 pending keys 双重匹配，拒绝反馈回灌模型且不执行工具
- Native supervisor 已支持一级专业 Agent 作为工具：父子上下文/checkpoint scope 隔离，子工具白名单精确解析，结果只回主 Agent；写工具的批准/拒绝通过父线程聚合 interrupt 映射回子 checkpoint
- `workspace_agent` 监督路径以 `AGENT_RUNTIME_BACKEND=native` 为 V2 默认；Native 请求复用固定 Profile、PostgreSQL saver、独立工具 Session、持久事件和公共审批/响应；显式 `legacy` 启动不连接 Native 存储，作为独立回滚路径
- Native 主 Agent 已通过 LangChain `awrap_model_call + request.override(tools=...)` 对齐两阶段 deferred loading；初始隐藏动态工具，加载成功后从 checkpoint ToolMessage 重建精确可见集合，审批恢复不依赖进程内状态
- Native Harness 已支持 LangChain middleware-owned tools，并在 `plan_and_execute` 下装配固定 `RequiredPlanMiddleware`：新任务先计划后开放执行工具，完成步骤要求当前轮成功 Observation，错误结果不能冒充证据，已完成步骤冻结，结构性重规划最多一次，未完成计划不能成功收尾；计划与审批恢复共用 checkpoint，新用户轮次不复用旧证据
- workflow Copilot 历史消息闭环
- workflow run 首版 trace 可视化与持久化
- workflow 主链已完成 discovery / load tool detail 基础改造
- `workspace_agent` 已接入 `AgentRuntime`
- `workspace_agent` 默认工具白名单已落地
- `workspace_agent` 与工作流 `agent` 节点已开始共享默认监督型 Agent profile
- 全局主 Agent 与子智能体都已采用"先摘要、后详情"的工具注入策略
- `workspace_agent` 已显式启用 ReAct 执行模式
- 搜索/行情/新闻类主页面问题已支持动态步数预算
- `AgentRuntime` 已具备最后一轮工具调用后的最终综合回答兜底
- `web_search` 已具备首版单轮工具预算与重复调用缓存
- 低价值 fallback 历史已在模型输入前过滤
- `web_search` 已具备首版搜索质量评分
- `web_fetch` 仅对 `research` 子智能体开放，用于读取搜索候选 URL 正文；全局主 Agent 不直接加载
- 工具完成事件已透出质量/预算 trace 元数据
- 14 个文件工具全面对齐 Sim Copilot 服务端文件操作（read/get_content/write/append/fetch+headers/compress/decompress/manage_sharing/rename/delete/move/list/create_folder/patch search_replace+anchored）
- 文件工具已全部收口到 `file` 子智能体，全局主 Agent 白名单不再直接开放
- 文件工具 executor 接口已修复（与 registry 的 `(payload, session)` 签名对齐）

### 部分完成

- agent trace 生产化
- attachments 接口兼容
- agent 原型 API
- workflow 右侧 Copilot 会话体验
- `workspace_agent` 新对话页入口与 conversation 闭环
- `workspace_agent` 作为全局主 Agent 入口的产品定位已经明确，但可调度能力范围仍在扩展中
- message governance / 历史污染清理
- 工具结果质量评分与低相关 Observation 处理
- 前端工具质量/预算展示
- 静态网页正文抽取与浏览器级抽取的 fallback 策略
- 前置确定性路由、专业快速路径、结果门禁和全局主 Agent 升级兜底

### 未完成但必须补

- `workspace_agent` 对 future `database` / 更多 workspace 资源的统一调度
- 通用 agent lifecycle 入口持续收口
- workflow / workspace branch resolver
- 通用 session 抽象
- 资源上下文与附件的查询相关检索、缓存和多轮自动复用
- resume / abort / checkpoint
- agent 独立 trace tree
- message governance / PII / export
- 统一 tool budget policy
- 路由评测集、误直达监控、快速路径升级率与历史成功率统计
- runtime 基于工具质量评分的自动重试、query rewrite、降级回答策略
- 面向财经行情、公告、研报等场景的结构化抽取和来源优先级策略

### 文件工具待用户决策的困难项

以下 Sim Copilot 文件能力因架构复杂度较高，暂未对齐，需用户决策优先级：

| 困难项 | Sim 实现 | 千智现状 | 困难原因 | 建议优先级 |
| :--- | :--- | :--- | :--- | :--- |
| 文档编译引擎 (doc-compile) | E2B 沙箱执行 pptxgenjs/docx/reportlab/openpyxl 代码生成 PPTX/DOCX/PDF/XLSX | 无 | 需要沙箱基础设施、内容寻址缓存、LibreOffice 重算，是一个完整子系统 | P2 - 按需实现 |
| 两步意图模式 (intent store) | Redis 存储文件编辑意图，防止并发子代理交叉写入 | 直接写入模式 | 架构级改造，需要 Redis 集成、channelId 隔离、TTL 管理 | P2 - 当前单代理直接写入模式足够 |
| 完整分享系统 | public/password/email/sso 4 种访问模式 + 持久公开链接 | presigned URL（有过期时间） | 需要新建 DB 表存储分享配置、认证中间件、前端分享管理页面 | P1 - presigned URL 可满足基本需求 |
| 嵌入图片引用校验 | 检测内容中 `/api/files/view/<id>` 引用并验证归属 | 无 | 需要前端渲染一致性保证和引用检测逻辑 | P2 - 优先级较低 |

---

## 10. 下一步建议顺序

建议按下面顺序推进，而不是继续在 `generate/stream` 上堆能力：

1. 继续扩展 message governance，对过期工具结果做摘要，对失败 assistant 消息写入结构化 metadata，并补 PII/敏感信息治理。
2. 让 runtime 消费 `web_search.quality` 与 `web_fetch` 抽取质量，低质量结果触发 query rewrite、可信来源限定搜索、浏览器 fallback 或降级回答。
3. 把 `web_search` 专用预算抽成统一 tool budget policy，覆盖高成本工具、子智能体委派和动态工具。
4. 保持 `workspace_agent` 八入口工具面不扩张；下一步优先补附件检索、缓存、页码引用和
   子智能体结果质量门禁。
5. 把 `workspace_agent` / 工作流 `agent` 节点 / 子智能体的共享 profile 继续下沉。
6. 抽更清晰的 tool policy / payload / planner 公共层。
7. 让 `workflow_copilot` 逐步收敛为专业 branch / tool 能力。
8. 再接入 `database`、更多 workspace 工具。
9. 补 attachment / resource context 真正消费。
10. 补统一 trace lifecycle 和前端 agent trace tree。

如果跳过前 4 步，继续把更多能力堆到 `workflow_copilot`，或者继续让不同入口各自维护独立 profile / prompt / tool policy，上层产品形态会继续分裂，后续迁移成本只会更高。

---

## 11. 关键文件索引

### 当前千智代码

| 文件 | 说明 |
| :--- | :--- |
| `backend/app/core/agent/runtime.py` | 通用 agent runtime 内核 |
| `backend/app/core/agent/subagent.py` | 子智能体框架 |
| `backend/app/core/agent/framework/native_subagents.py` | Native 一级只读子智能体定义解析与 Agent-as-tool 适配 |
| `backend/app/core/agent/framework/deferred_tools.py` | Native 主 Agent deferred tool 模型可见性 middleware |
| `backend/app/core/agent/subagent_tooling.py` | 子智能体 discovery/load 渐进注入公共层 |
| `backend/app/core/agent/agents/workflow_agent.py` | workflow 子智能体 |
| `backend/app/core/agent/agents/knowledge_agent.py` | knowledge 子智能体 |
| `backend/app/core/agent/tools/registry.py` | 工具注册/执行 |
| `backend/app/core/agent/tools/workflow.py` | workflow 查询工具 |
| `backend/app/core/agent/tools/edit_workflow/` | workflow 编辑工具模块 |
| `backend/app/core/agent/copilot_payload.py` | workflow 专用 payload 构造 |
| `backend/app/services/copilot_service.py` | workflow copilot 编排主入口 |
| `backend/app/services/copilot/session_service.py` | workflow copilot 会话解析与历史注入 |
| `backend/app/services/copilot/runtime_service.py` | workflow copilot 对 AgentRuntime 的调用封装 |
| `backend/app/services/copilot/supervision_service.py` | workflow diff 收集、监督、自动重试判定 |
| `backend/app/services/copilot/response_service.py` | workflow copilot assistant 内容整形 |
| `backend/app/services/agent_branch_resolver.py` | 通用 agent branch 解析，覆盖 workflow_copilot / workspace_agent / file_agent / knowledge_agent |
| `backend/app/services/agent_session_service.py` | 通用 agent session 解析；会话 scope 已泛化为 `surface/scope_type/scope_id` |
| `backend/app/services/agent_chat_service.py` | 通用 agent chat 主链；当前已切到 dispatcher + handler registry 结构 |
| `backend/app/services/agent_chat_handlers/workflow_copilot_handler.py` | workflow_copilot branch handler，复用旧 copilot facade 保持前端无感 |
| `backend/app/services/agent_chat_handlers/workspace_agent_handler.py` | workspace_agent branch handler，包含附件预解析、历史上下文和 AgentRuntime 调用 |
| `backend/app/services/agent_profiles/super_agent_profile.py` | 默认监督型 Agent 共享 profile，统一工具白名单与系统提示词骨架 |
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

## 12. 工具失败与主控续传策略（2026-07-12）

### 目标

- 单个全局主 Agent 工具、子智能体工具或子智能体模型调用失败，不得直接中断用户本轮对话。
- 失败必须作为结构化 Observation 回传主控智能体，由主控选择重试、替代工具、跳过不可恢复步骤或给出降级结论。
- 前端将失败展示为执行过程中的告警；只在模型/传输层不可恢复错误或用户主动取消时结束 SSE 流。

### 当前实现

1. `AgentToolRegistry.execute()` 将参数校验和执行异常规范化为 `{ok:false, summary, errors}`，不向上抛出普通工具异常。
2. 全局主 Agent 把每个工具结果写回 `messages` 的 `tool` Observation；`ok=false` 的失败信息也会进入下一轮模型上下文。
3. 子智能体使用同一协议；子工具异常和子模型调用异常被封装进 `SubAgentResult.errors/executionReport`，再作为子智能体工具结果回传主控。
4. 主控将工具失败视为告警而非 terminal error，仍执行最终综合并发出 SSE `done`；连续三轮全部工具失败时会提示模型改用替代方案或总结已有信息，但不直接中断本轮。
5. 只有模型调用失败、HTTP/SSE 传输失败、guardrail 拒绝或用户取消才会标记整轮为 `failed/aborted`。

### 与主流 Agent 对齐

| 框架/产品 | 主流行为 | 千智对齐方式 |
| :--- | :--- | :--- |
| OpenAI Agents SDK | 默认可用错误格式化函数把 function tool 失败回传模型；`tool_not_found_behavior=return_error_to_model` 可让模型恢复执行 | 统一 `{ok:false, errors}` Observation，并继续 ReAct 循环 |
| LangGraph | `ToolNode` 将工具输出作为 `ToolMessage` 回写状态，支持并行执行与错误处理 | 主/子 Agent 均将工具结果回写 `messages`，并行调用通过 `gather(return_exceptions=True)` 隔离 |
| Sim 风格编排 | 并行任务按 settled result 聚合，失败项交由上层规划器处理 | 子智能体返回 `executionReport.failures`，主控能继续委派或调整计划 |

官方参考：

- https://openai.github.io/openai-agents-python/tools/
- https://openai.github.io/openai-agents-python/running_agents/
- https://langchain-ai.github.io/langgraph/agents/tools/
## 13. 系统提示词工程专项

系统提示词是 Agent 产品的核心运行时技术，决定角色边界、工具选择、执行状态、权限处理、验证和最终交付。
本专题已经从本文拆分为独立的[系统提示词工程、运行时装配与评测架构](SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)。

专项文档基于 CL4R1T4S 中 Codex、Claude、Cursor、Cline、Devin、Manus、Replit、Windsurf、Bolt、Lovable
和 ZCode 等样本，详细定义 Prompt 分层、PromptBlock/Composer/Manifest、标准写作规范、主 Agent 与
子智能体模板、工具契约、执行状态机、上下文生命周期、安全与隐私、明鉴评测、版本治理和分阶段实施方案。

本文只保留以下总架构约束：

- Agent Runtime 负责执行、状态、审批、预算和 verifier，不能把硬门禁下放给自然语言提示词；
- Prompt 通过确定性的 profile 和 block 装配，不再在 Runtime 中零散拼接；
- Prompt 变更必须经过 golden suite、明鉴 Experiment、人工审阅、灰度和可回滚版本治理；
- 生产实现进展继续在本文和项目总览维护，Prompt 规范与研究结论只在专项文档维护。
# V2 职责模型与漏斗式验收（2026-09-02 增量）

Agent Runtime 在原有 supervisor/subagent 链路上增加工作区级 `agent_model_policy`，不改变一级委派边界。运行开始时解析四个逻辑模型角色：

```text
main      → 主循环、工具选择、最终答复
planner   → Plan-and-Execute 的隔离规划调用
executor  → 专业子智能体 ReAct / Plan-and-Execute 执行
reviewer  → 主智能体名义下的压缩三态验收调用
```

角色绑定只引用 `model_configs.id`。解析时必须同时满足同工作区、`llm` 类型和启用状态；否则继承工作区默认 LLM。这样模型配置中心负责可用模型与逻辑角色绑定，运行时负责解析，不把供应商参数复制进 Agent 定义。

子智能体完成后的结果链路如下：

```text
SubAgentResult（结构化 JSON 包络）
  → hard gate：字段/类型/状态/空结果/错误标记 + 领域确定性校验
  → 失败：携带错误日志纠错，最多 2 次
  → 通过：压缩为目标、摘要、关键证据、失败项和状态
  → reviewer：passed / rejected / needs_information + confidence
  → confidence < 0.7 或 needs_information：交回统一入口请求用户确认
```

重试必须受幂等边界约束：结果中只要已有成功工具操作，就不得仅因输出格式错误而重放执行器，而是阻断交付并交回主智能体处理。验收结果写入 `executionReport.acceptanceHardGate` 和 `executionReport.cognitiveAcceptance`；职责解析通过 `agent_model_policy_resolved` 事件记录实际模型与继承状态。模型组合评测不在本服务实现。
