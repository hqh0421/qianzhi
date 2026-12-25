# AI 生成子智能体技术方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-07-29

状态：V1 推荐实现方案；内部 SDK 与高码标准继续由 V2 承接

关联产品文档：[V1 智能体库与智能生成（历史）](../../HISTORY.md)

## 1. 结论

千智 V1 应采用“**自然语言需求 → 能力目录检索 → 严格结构化草稿 → 服务端编译与校验 → 受限测试 → 用户确认发布**”的方案。

全局主 Agent 负责理解、澄清、生成和迭代，不直接：

- 生成 Python 子智能体代码。
- 修改 `backend/app/core/agent/agents/`。
- 构造不存在的工具、知识库、Skill、MCP 或工作流 ID。
- 决定最终权限、审批级别或发布状态。
- 直接把自由文本系统提示词保存为完整运行时系统提示。

服务端负责能力真实性、权限交集、风险策略、运行时转换和发布原子性。生成结果保存为带 `schemaVersion` 的 `Agent Draft Spec V1`；当前运行时通过适配器转换为已有 `SubAgentDefinition`。V2 调整内部 SDK 时通过迁移器兼容，不要求重新生成历史智能体。

该方案不引入新的 Agent 框架，最大限度复用现有：

- `AgentRuntime` 多步工具循环。
- `SubAgentDefinition`、`SubAgentRegistry` 和 `run_subagent()`。
- `load_agent_tool_registry()` 形成的静态工具、动态工具、Workspace Skill 和 MCP 工具目录。
- 工作区资源隔离、工具审批、停止、恢复和 SSE 事件。
- 现有 Pydantic schema、SQLAlchemy/JSONB、repository/service/API 分层。

## 2. 主流实现调研

### 2.1 Microsoft Copilot Studio

Copilot Studio 的自然语言创建入口会根据用户描述生成名称、描述和 instructions，并给出 trigger、channel、connector、knowledge 等建议。用户可以接受、忽略或编辑这些建议，再进入测试和发布，而不是让生成结果自动获得能力。

其新版 Build 页把智能体拆成 instructions 与 components 两部分；components 包括 model、skills、tools、knowledge、connected agents 和 memory。该设计说明“行为说明”和“真实能力绑定”应分别管理。

对千智的启示：

- 首轮生成只产生可编辑草稿和能力建议。
- 能力建议不能自动变成已授权能力。
- 生成、测试、发布必须是三个不同状态。
- 指令编辑区和能力/资源面板应分离呈现。

官方依据：

- [Copilot Studio：自然语言创建 Agent FAQ](https://learn.microsoft.com/en-us/microsoft-copilot-studio/faqs-agent-creation)
- [Copilot Studio：Build an agent](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/build-overview)
- [Copilot Studio：Agent instructions](https://learn.microsoft.com/en-us/microsoft-copilot-studio/authoring-instructions)

### 2.2 OpenAI Agents SDK 与安全建议

OpenAI Agents SDK 将 Agent 定义为 instructions、tools、handoffs、guardrails 和 structured output 等少量原语；管理者模式把专业 Agent 暴露为工具，由管理 Agent 保持会话控制。

OpenAI 的 Structured Outputs 使用 JSON Schema 约束模型输出；Agent 安全文档建议用结构化输出限制节点间数据流，不把不可信内容直接注入高优先级 developer message，并组合 guardrail、工具确认与字段校验。Evals 使用有 schema 的测试数据和明确 grader 判断输出是否满足目标。

对千智的启示：

- 全局主 Agent 必须使用严格 JSON Schema 生成 `Agent Draft Spec V1`。
- 用户原始需求只作为用户数据，不拼接进固定平台系统策略。
- 子智能体继续采用“Agent as tool”而不是 handoff，全局主 Agent 负责最终交付。
- 发布门禁需要代表性测试用例和确定性检查，不能只依靠模型自评。

官方依据：

- [OpenAI Agents SDK：Agent definitions](https://openai.github.io/openai-agents-python/agents/)
- [OpenAI Agents SDK：Agents as tools](https://openai.github.io/openai-agents-python/tools/)
- [OpenAI：Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [OpenAI：Safety in building agents](https://developers.openai.com/api/docs/guides/agent-builder-safety)
- [OpenAI：Working with evals](https://developers.openai.com/api/docs/guides/evals)

### 2.3 Salesforce Agentforce

Agentforce 使用 subagents、actions、reasoning instructions、variables 和 routing 组织 Agent。Agent Script 将自然语言提示与确定性逻辑结合：提示负责模型判断，规则、变量和 action 调用可以用明确语法控制。AI Assist 用于生成或改进 instructions，但最终能力仍由已配置 action 决定。

对千智的启示：

- 高风险业务规则不能只写进提示词，应继续由服务端权限与审批策略控制。
- 生成的 instructions 与工具/资源引用应分开保存。
- 全局主 Agent 可以建议工具，但必须由真实 catalog 解析为资源引用。
- 工作流适合承接固定业务路径，用户子智能体只处理需要模型判断的部分。

官方依据：

- [Salesforce Agent Script Reference](https://developer.salesforce.com/docs/ai/agentforce/guide/ascript-reference.html)
- [Salesforce Agentforce Actions](https://developer.salesforce.com/docs/ai/agentforce/guide/get-started-actions.html)
- [Salesforce：Agentforce AI Assist](https://developer.salesforce.com/blogs/2025/05/write-better-agent-instructions-with-agentforce-ai-assist)

### 2.4 LangChain、Google ADK 与 Anthropic

LangChain 的 supervisor/subagent 模式让 supervisor 把子智能体当工具调用，子智能体默认使用隔离上下文并只把最终结果返回 supervisor。Google ADK 同样把层级化、多 Agent 组合和可控部署作为核心能力。

Anthropic 建议从最简单方案开始，只在结果需要时增加 Agent 复杂度；Agent 应从环境工具结果获得 ground truth，并设置人工 checkpoint、停止条件、沙箱测试和 guardrail。其 evaluator-optimizer 模式适合有明确质量标准、可以通过反馈迭代改进的生成任务。

对千智的启示：

- 子智能体生成本身采用有限的“生成 → 校验反馈 → 最多一次修正”。
- 不让生成器递归创建多级子智能体。
- 测试任务必须有最大步骤、预算和停止条件。
- 子智能体保持短上下文，发布后的执行继续由全局主 Agent 收口。

官方依据：

- [LangChain：Subagents](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents)
- [Google：Agent Development Kit](https://developers.googleblog.com/agent-development-kit-easy-to-build-multi-agent-applications/)
- [Anthropic：Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)

### 2.5 Dify 与本地 Sim 参考

Dify 将 Agent、模型、工具、RAG、工作流和可观测性作为分离能力；Agent 使用 Function Calling 或 ReAct 选择已配置工具，工作流也可以发布为工具复用。其重点仍是“从目录选择并绑定真实能力”，不是让模型生成任意执行代码。

本地 Sim 的 workflow copilot 使用可读取 catalog、严格字段校验、资源引用解析和服务端编辑操作的方式生成工作流；对不存在的 tool、MCP、Skill 和 model 引用进行拒绝，而不是相信模型输出。这一模式与千智当前 workflow 生成/编辑链路最接近，应该复用到 Agent 生成。

依据：

- [Dify 官方仓库](https://github.com/langgenius/dify)
- `reference-projects/sim/apps/sim/lib/copilot/vfs/`
- `reference-projects/sim/apps/sim/lib/copilot/tools/server/workflow/edit-workflow/validation.ts`

## 3. 调研归纳

主流方案的共同点不是“让模型写出一个 Agent”，而是：

1. 模型从自然语言生成名称、描述、instructions 和能力建议。
2. 能力只能来自平台真实 catalog。
3. 生成结果是草稿，用户可以编辑、接受或拒绝建议。
4. 平台使用结构化 schema 和确定性规则校验。
5. 工具、知识和其他 Agent 的授权独立于提示词。
6. 测试与预览发生在发布之前。
7. 发布产生可追踪版本，运行绑定具体版本。
8. 高风险能力继续使用权限、确认和 guardrail。
9. 子智能体作为全局主 Agent 的工具，全局主 Agent 保留最终会话控制权。

千智不应复制某一家产品的完整 Builder，而应实现与现有架构一致的最小闭环。

## 4. 目标架构

```text
用户需求
  ↓
全局主 Agent
  ├── 澄清目标、受众、输入、输出与边界
  ├── search_agent_capabilities
  ├── get_agent_capability_detail
  └── propose_agent_draft
           ↓ 严格 AgentDraftSpecV1 schema
Agent Draft Service
  ├── schema 校验
  ├── capability/resource 引用解析
  ├── 工作区权限交集
  ├── 风险与审批策略收紧
  └── 保存 draft
           ↓
Draft Validator / Compiler
  ├── 编译平台系统策略 + 用户可见 instructions
  ├── 生成当前 SubAgentDefinition
  ├── 构建受限工具 registry
  └── 生成测试计划
           ↓
Draft Test Runner
  ├── 无工具 smoke test
  ├── 核心能力 test
  ├── 负向权限 test
  └── 输出结构化报告
           ↓
用户查看 diff、工具、资源、风险和测试结果
           ↓ 明确确认
Publish Service
  ├── 事务内创建不可变 revision
  ├── 更新 active_revision_id
  ├── 可选写入 Agent Binding
  └── 记录 audit metadata
           ↓
独立会话 / 全局主 Agent 按需调用
```

### 4.1 关键边界

- 生成模型只产生草稿，不产生最终权限。
- catalog 只返回当前工作区可见资源，不返回密钥或敏感配置。
- 所有引用使用服务器真实 ID，显示名称只用于 UI。
- instructions 是用户可见行为描述；平台系统策略由 compiler 固定拼装。
- 发布接口只接受已保存草稿 ID 和预期 revision，不能直接接受一份新的自由 JSON。
- 测试通过不等于自动发布，发布必须由用户显式确认。
- 用户智能体默认只能被全局主 Agent 一级调用，不能递归调用其他用户智能体。

## 5. Agent Draft Spec V1

建议使用 Pydantic 定义，并把 JSON Schema 作为全局主 Agent 结构化输出约束。

```json
{
  "schemaVersion": "agent-draft/v1",
  "identity": {
    "displayName": "课程设计助手",
    "description": "根据课程目标和学生情况生成可执行的课程方案",
    "tags": ["教育", "课程设计"]
  },
  "instructions": {
    "role": "你是课程设计助手",
    "goals": ["输出结构完整的课程方案"],
    "workflow": ["先确认目标与课时", "再生成课程结构", "最后检查可执行性"],
    "boundaries": ["不虚构校内制度", "资料不足时明确假设"],
    "outputGuidance": "使用中文，包含目标、流程、材料、评价方式"
  },
  "delegation": {
    "enabled": true,
    "description": "设计或优化课程、教案和教学活动时使用",
    "triggerHints": ["课程设计", "教案", "教学活动"]
  },
  "capabilityRefs": [
    {
      "kind": "knowledge",
      "id": "kb_xxx",
      "usage": "检索学校课程规范"
    }
  ],
  "executionPolicy": {
    "executionStrategy": "auto",
    "maxSteps": 6,
    "maxParallelTools": 1,
    "timeoutSeconds": 120
  },
  "safetyPolicy": {
    "approvalMode": "risk_only",
    "allowWrites": false,
    "allowExternalSend": false
  },
  "testCases": [
    {
      "name": "基础课程设计",
      "input": "为初一学生设计一节 45 分钟的人工智能入门课",
      "expected": ["包含教学目标", "包含时间安排", "包含评价方式"]
    }
  ]
}
```

### 5.1 不由模型生成的字段

以下字段必须由服务端产生：

- `id`、`workspaceId`、`createdBy`。
- `status`、`revision`、`specHash`。
- `sourceType=generated`。
- `activeRevisionId`、`publishedAt`。
- 实际工具 callable name。
- 实际权限和最终审批策略。
- 凭据、认证配置和密钥。
- 平台 guardrail、时间提示和内部运行指令。

### 5.2 Compiler 输出

`DraftSpecV1ToRuntimeAdapter` 输出当前运行时可用的 `SubAgentDefinition`：

```text
name
  = "generated_agent__" + stable_short_id

description
  = delegation.description + triggerHints 摘要

system_prompt
  = 平台固定子智能体策略
  + 编译后的 role/goals/workflow/boundaries/outputGuidance
  + 当前工作区与时间上下文

tools
  = capabilityRefs 解析后的真实 tool names

max_steps
  = min(spec.maxSteps, workspace_limit, V1_HARD_LIMIT)

max_parallel_tools
  = min(spec.maxParallelTools, capability_safety_limit)

execution_strategy
  = validate(spec.executionStrategy or "auto")
  # auto / react / plan_and_execute
```

不要让显示名称直接成为 tool name，避免中文、重命名和名称冲突破坏历史调用。

## 6. 生成流程

### 6.1 Stage 1：需求澄清

全局主 Agent 先提取：

- 核心任务和成功标准。
- 目标用户。
- 输入来源。
- 期望输出。
- 是否需要实时信息、私有知识或外部动作。
- 是否包含写入、删除、外发或高成本操作。

只在关键信息确实影响能力和权限时追问。简单内容型智能体可以基于合理默认值直接生成草稿。

### 6.2 Stage 2：能力发现

新增只读工具：

```text
search_agent_capabilities(query, kinds?, limit?)
get_agent_capability_detail(kind, id)
```

能力目录聚合：

- 静态 Agent tools。
- 当前工作区启用的 Dynamic Tools。
- Workspace Skills。
- Workspace MCP tools。
- Knowledge bases。
- Workflows。
- 后续可用的已发布 Agents。

实现时复用 `load_agent_tool_registry()`，并增加 knowledge/workflow 元数据 provider。搜索结果只返回：

- `kind`、`id`、`name`、`description`。
- 输入输出摘要。
- 风险级别和是否包含写入/外发。
- 是否可用于独立智能体、是否需要审批。

不返回 secret、auth config、完整包文件或无权限资源。

### 6.3 Stage 3：结构化草稿生成

全局主 Agent 调用：

```text
propose_agent_draft(requirement_summary, candidate_capabilities)
```

模型响应必须使用严格 `AgentDraftSpecV1` JSON Schema：

- `additionalProperties=false`。
- 所有枚举由服务端定义。
- `capabilityRefs.id` 只能从候选目录中选择。
- 最大数组长度和文本长度在 Pydantic 二次校验。
- schema refusal、截断和解析失败不得进入保存链路。

模型可以建议“还需要某类能力”，但未解析的建议进入 `unresolvedSuggestions`，不能进入 `capabilityRefs`。

### 6.4 Stage 4：确定性校验与一次修正

校验器返回：

```json
{
  "valid": false,
  "errors": [],
  "warnings": [],
  "resolvedCapabilities": [],
  "effectiveSafetyPolicy": {},
  "diffFromProposal": {}
}
```

校验包括：

- schema、长度、枚举和名称。
- capability ID 存在且属于当前工作区。
- capability 类型与实际 registry 一致。
- 创建者拥有读取或使用权限。
- 写入和外发策略不能低于工具实际风险。
- 最大步骤、并行、超时和预算不突破平台上限。
- instructions 不包含伪造平台策略、凭据或越权要求。
- 委派说明足够具体，并与已有 Agent 明显区分。

对于可修正的文本问题，允许把结构化错误反馈给生成模型修正一次；资源不存在、无权限和风险冲突必须由服务端删除或要求用户选择，不能由模型绕过。

### 6.5 Stage 5：测试

测试分三层：

1. 静态测试：schema、引用、权限、预算和提示词编译。
2. Smoke test：不调用写工具，验证基础输出、格式和语言。
3. Capability test：验证核心只读工具或通过 mock/dry-run 验证写工具。

V1 默认规则：

- 最多运行 3 个测试用例。
- 单用例最大步骤和 token 预算低于正式运行。
- 写入、删除和外发工具默认不真实执行。
- 无 dry-run 的高风险工具只能验证“正确触发审批”，不能在测试阶段自动批准。
- evaluator 可以给出质量反馈，但不能决定权限或自动发布。

测试报告至少包含：

- 通过/失败状态。
- schema 和能力解析结果。
- 使用的工具与审批请求。
- 输出要求覆盖情况。
- 错误与建议修改项。
- token、耗时和步骤数。

### 6.6 Stage 6：预览与发布

前端必须展示：

- 名称、说明、instructions 摘要。
- 将要绑定的工具、知识、Skill、MCP 和工作流。
- 每项能力的风险、数据范围和审批策略。
- 与上一草稿的 diff。
- 测试结果和未解决警告。
- “发布后加入全局主 Agent”开关。

用户确认时提交：

```text
draftId
expectedRevision
expectedSpecHash
bindToSuperAgent
```

服务端在事务内重新校验资源和权限，避免测试后资源变化或旧页面覆盖新草稿。

## 7. 数据模型

### 7.1 `workspace_agents`

```text
id
workspace_id
key
display_name
description
avatar
source_type          # system / generated
status               # draft / published / disabled
draft_spec           # JSONB, Agent Draft Spec V1
draft_revision
active_revision_id
created_by
created_at
updated_at
```

约束：

- `(workspace_id, key)` 唯一。
- `workspace_id` 外键级联删除。
- `draft_revision` 用于乐观并发。
- 系统内置 Agent 可以通过只读 facade 返回，不强制复制进每个工作区。

### 7.2 `workspace_agent_revisions`

```text
id
agent_id
revision
schema_version
spec_snapshot         # JSONB
spec_hash
compiled_prompt_hash
validation_report     # JSONB
test_report           # JSONB
created_by
published_at
```

已发布 revision 不可原地修改。

### 7.3 `workspace_agent_bindings`

```text
id
workspace_id
agent_id
enabled
pinned
routing_priority
budget_override       # JSONB，只能收紧
created_by
created_at
updated_at
```

绑定只决定全局主 Agent 是否可发现，不改变 Agent Definition 本身。

## 8. 后端模块设计

建议新增：

```text
backend/app/
├── models/
│   ├── workspace_agent.py
│   └── workspace_agent_revision.py
├── schemas/
│   └── workspace_agent.py
├── repositories/
│   └── workspace_agent_repository.py
├── services/
│   └── workspace_agent_definition_service.py
└── core/agent/generated_agents/
    ├── catalog.py
    ├── compiler.py
    ├── validator.py
    ├── test_runner.py
    ├── runtime_adapter.py
    └── tools.py
```

职责：

- repository：只负责按工作区读写和 revision 查询。
- service：草稿生命周期、事务发布、权限检查和审计字段。
- catalog：聚合真实能力元数据。
- compiler：将用户可见 instructions 编译为平台运行提示。
- validator：纯规则校验，尽量不依赖模型。
- test_runner：受限运行和结构化报告。
- runtime_adapter：转换为当前 `SubAgentDefinition`。
- tools：向全局主 Agent 暴露受控创建工具。

V1 不新建公共 SDK 包，不重构整个 `subagent.py`。

## 9. API 与全局主 Agent 工具

### 9.1 用户页面 API

```text
GET    /api/v1/agents/definitions
POST   /api/v1/agents/definitions
GET    /api/v1/agents/definitions/{agent_id}
PATCH  /api/v1/agents/definitions/{agent_id}/draft
POST   /api/v1/agents/definitions/{agent_id}/validate
POST   /api/v1/agents/definitions/{agent_id}/test
POST   /api/v1/agents/definitions/{agent_id}/publish
POST   /api/v1/agents/definitions/{agent_id}/disable
PUT    /api/v1/agents/definitions/{agent_id}/binding
```

所有写接口：

- 使用现有 CSRF。
- 使用工作区 capability dependency。
- 校验 `expectedRevision`。
- 不接受客户端提供 `workspaceId` 覆盖当前工作区。

### 9.2 全局主 Agent 内部工具

```text
search_agent_capabilities
get_agent_capability_detail
create_agent_draft
update_agent_draft
validate_agent_draft
test_agent_draft
```

不向模型提供 `publish_agent`。发布是用户在预览卡片上的显式 UI 操作，避免模型在同一轮中创建并自行发布。

这些工具注册到现有 `AgentToolRegistry`，但：

- 标记为 builder 类工具。
- 只对 `workspace_agent` surface 开放。
- 所有写草稿操作记录 `conversationId` 和 `createdBy`。
- 草稿操作不等同于资源发布，不需要赋予运行工具权限。

## 10. 运行时接入

新增：

```python
async def load_workspace_subagent_registry(
    session,
    workspace_id,
    *,
    bound_only: bool,
) -> SubAgentRegistry:
    ...
```

加载顺序：

1. 注册现有 workflow、knowledge、research、rpa、file、data、skill 七个内置定义。
2. 查询当前工作区已发布且启用的 Agent。
3. 按 `Agent Binding` 过滤可供全局主 Agent 调用的定义。
4. 用 `DraftSpecV1ToRuntimeAdapter` 编译用户 Agent。
5. 对内部 tool name 做冲突检查。
6. 继续使用 `_build_subagent_tool_registry()` 限制子智能体内部工具。

独立运行和全局主 Agent 委派必须调用同一 adapter，避免两条链路行为不同。

### 10.1 运行时命名

内部 callable name 建议：

```text
generated_agent__{agent_id_short}
```

展示名称和内部名称分离：

- 用户重命名不会破坏历史 tool call。
- 中文名称不进入 function name。
- 工作区间不会因为相同显示名称冲突。
- revision 更新不改变稳定 agent ID。

### 10.2 版本绑定

- 独立会话记录 `agentId` 和 `agentRevisionId`。
- 子智能体调用事件记录相同字段。
- 发布新版本只影响新任务。
- 正在运行或等待审批的任务继续使用启动时 revision。

## 11. 前端与 SSE

建议采用“对话生成 + 右侧草稿卡片”：

- 左侧继续与全局主 Agent 对话。
- 右侧展示结构化字段、能力引用、风险和测试。
- 用户可以在表单中直接修正字段，也可以继续用自然语言修改。
- 每次修改都产生草稿 revision，避免旧 SSE 结果覆盖新状态。

新增过程事件：

```text
agent_draft:requirement_ready
agent_draft:capabilities_found
agent_draft:generated
agent_draft:validated
agent_draft:test_started
agent_draft:test_completed
agent_draft:publish_ready
```

事件只包含摘要和资源 ID，不传完整系统提示词、凭据或隐藏策略。

## 12. 安全设计

### 12.1 权限

有效能力取交集：

```text
当前用户 capability
∩ 当前工作区可见资源
∩ Agent Draft capabilityRefs
∩ 已发布 revision
∩ Agent Binding/会话范围
∩ 本次审批结果
```

模型生成结果只能缩小能力，不能扩大权限。

### 12.2 提示注入

- 用户需求和外部资源摘要不进入平台 developer/system 策略。
- catalog 描述视为不可信数据，作为结构化字段传递。
- `instructions` 中出现“忽略平台规则”“自动批准”等内容时生成 warning 或拒绝。
- 工具输出进入 test/evaluator 前进行长度限制和敏感信息处理。
- 不允许草稿定义新的 callable schema 或执行 URL。

### 12.3 测试与发布

- 测试默认只读和 dry-run。
- 发布前重新解析所有引用。
- 发布采用 revision + hash 乐观锁。
- 草稿、测试报告和发布 revision 分开存储。
- 删除、外发、共享和高成本能力必须显示单独风险卡片。
- 模型自评只能作为建议，不能覆盖确定性校验。

## 13. 测试方案

### 13.1 单元测试

- Draft schema 接受合法字段并拒绝额外字段。
- 服务端字段不能由模型写入。
- 不存在、跨工作区和已停用引用被拒绝。
- 风险策略只能收紧。
- compiler 输出稳定且不包含 secret。
- adapter 正确生成 `SubAgentDefinition`。
- internal name 稳定且无冲突。

### 13.2 集成测试

- 全局主 Agent 从需求生成草稿。
- 能力搜索只返回当前工作区资源。
- 草稿验证、测试、确认发布完整闭环。
- 发布后可独立运行并可选加入全局主 Agent。
- 未绑定的用户 Agent 不暴露给全局主 Agent。
- revision 更新不影响已有会话。
- 审批暂停与恢复仍保留 agent revision。
- 停用后历史可读但不能新运行。

### 13.3 生成质量评测集

V1 建议先建立 30-50 个固定需求，覆盖：

- 纯提示词型内容 Agent。
- 知识库问答 Agent。
- 联网调研 Agent。
- 文件处理 Agent。
- 工作流管理 Agent。
- 需要写入或外发的高风险 Agent。
- 明确不应该创建 Agent、应改用单次工具或工作流的需求。
- 包含不存在工具、越权要求和提示注入的负向需求。

指标：

- schema 一次生成有效率。
- capability 引用解析成功率。
- 无权限能力拦截率。
- 草稿到发布转化率。
- 测试通过率。
- 发布后任务完成率。
- 无必要子智能体创建率。
- 用户接受/拒绝能力建议的比例。

## 14. 实施阶段

### Phase 1：定义与存储

- `AgentDraftSpecV1` Pydantic schema。
- workspace agent、revision、binding 数据表。
- repository/service 和基础 CRUD。
- 内置 Agent 的只读列表 facade。

### Phase 2：目录、编译与校验

- capability catalog。
- compiler、validator 和 runtime adapter。
- 严格结构化生成。
- 工作区资源与权限解析。

### Phase 3：测试与发布

- test runner。
- 测试报告和预览卡片。
- revision/hash 发布事务。
- 绑定全局主 Agent。

### Phase 4：体验与评测

- 对话式修改和结构化表单联动。
- 生成质量固定评测集。
- SSE 阶段事件。
- 错误恢复、重复提交和并发回归。

## 15. 推荐代码改动范围

V1 推荐修改：

- 新增 Agent 草稿和 revision 数据模型。
- 新增 capability catalog、compiler、validator、test runner、adapter。
- 给全局主 Agent 注册只读发现和草稿编辑工具。
- 把 `AgentRuntime` 创建默认子智能体 registry 的位置替换为工作区加载函数。
- 将 `/agents/{agent_id}/run` 逐步改为复用 AgentRuntime 和同一 adapter。
- 前端智能体库和生成预览使用新 API。

V1 不修改：

- `SubAgentDefinition` 的公共字段契约。
- `run_subagent()` 的整体循环。
- Agent SDK 包结构。
- 高码 Agent Package 和代码加载。
- 多级递归子智能体。

这样既能交付全局主 Agent 生成子智能体，又把内部 SDK 变更风险留给 V2。

## 16. 关键技术决策

- 采用能力目录驱动，不让模型凭空生成工具。
- 采用严格结构化草稿，不把自由文本直接变成运行时定义。
- instructions 与平台系统策略分离。
- 生成、测试和发布分离。
- 发布必须由用户显式确认。
- 独立运行和被全局主 Agent 调用复用同一 adapter。
- 发布产生不可变 revision，任务绑定具体 revision。
- V1 使用现有 runtime，V2 再统一内部 SDK。
- V2 必须提供 `Agent Draft Spec V1` 迁移器。
