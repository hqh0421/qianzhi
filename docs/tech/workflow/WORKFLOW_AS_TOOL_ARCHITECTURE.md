# 流程应用（Workflow App）技术架构方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-04

状态：V1 从 Workflow-as-Tool 升级为 Workflow App；保留既有物理表与 Tool 兼容入口，新增流程助手与 External API surface 控制。

产品依据：[V1 工作流自动化产品规划（历史）](../../HISTORY.md)、[V1 智能体库与智能生成（历史）](../../HISTORY.md)

实现事实依据：[代码事实基线](../../CODE_SYNC_BASELINE.md)、[Agent 总体架构](../agent/AGENT_ARCHITECTURE.md)、[工作流执行引擎](WORKFLOW_EXECUTION_ENGINE.md)

## 1. 结论摘要

千智 V1 应把工作流发布实现为“**发布快照编译出的流程应用**”，而不是继续扩大当前通用
`run_workflow(workflow_id, input_text)` 的用途。Workflow Tool、流程助手和 External API 不是三个独立发布物，而是同一 Workflow App 的三个可独立启停的调用 surface。

当前实现已包含：`workflow_tools` / `workflow_tool_revisions` 数据模型与 Alembic 迁移、当前 hash
发布/停用/解除发布/版本激活 API、不可变快照执行、统一工具注册、workflow
子智能体归属、调用确认、循环与深度保护，以及画布“发布为工具”入口。Agent Builder 的
`workflowRefs` 配置界面、完整版本管理界面和跨层 trace 展示仍属于后续联调项。

工具发现采用兼容增强：只有当前工作区存在已发布 Workflow Tool 时，才向请求级 `workflow`
子智能体注入轻量目录（名称、描述、输入字段）和“检索 → 加载 Schema → 调用”的选择规则；没有
已发布工具时保持原提示词和 `run_workflow` 路径不变。内置子智能体定义按请求复制，禁止动态
工具名在工作区或请求之间残留。

核心决策：

1. 只有已发布的不可变工作流版本可以成为 Workflow App；草稿不能被任何入口调用。
2. 开始节点变量编译为工具输入 schema，结束节点输出编译为输出 schema。
3. 模型只传业务参数；工作流 ID、版本、工作区、actor、调用链和 trace 由服务端可信注入。
4. Workflow Tool surface 复用统一 `AgentToolRegistry`、渐进工具加载、审批、停止、SSE 和 trace，不新建第二套 Agent 工具协议。
5. 全局主 Agent 默认工具面保持不变；工作流领域仍先委派 `workflow` 子智能体。
6. 用户智能体通过 `workflowRefs` 显式获得 Workflow Tool；系统 `workflow` 子智能体可在自己的领域目录中渐进发现。
7. 流程助手不进入 `AgentRuntime`：它没有 ReAct、动态工具发现或自主路由，只校验输入并执行绑定的发布快照。
8. External API 是 Workflow App 的私有 API Key surface；公开 MCP 与匿名调用仍不在 V1 范围。

目标调用链：

```text
Workflow App（active revision）
  ├── Workflow Tool surface
  │     → 已授权 Agent → WorkflowToolExecutor → Tool Observation
  ├── 流程助手 surface
  │     → inputSchema 校验 → WorkflowSnapshotRunner → 结构化结果
  └── External API surface
        → API Key + inputSchema 校验 → WorkflowSnapshotRunner → HTTP 结果

所有 surface：权限、审批、预算、调用链、child workflow run 与 trace 共享同一执行内核。
```

## 2. 当前基线与缺口

### 2.1 可以复用的现有能力

千智当前已经具备以下骨架：

- `AgentRuntime` 将六个领域子智能体包装为 function tool，并负责委派、续传、审批恢复和结果审核。
- `workflow` 子智能体拥有 `list_workflows`、`edit_workflow`、`run_workflow`、运行历史和 trace 工具。
- `AgentToolRegistry` 提供统一定义、Pydantic 参数校验、执行和结果协议。
- 工作区动态工具、MCP、Skill 已经通过 `load_agent_tool_registry()` 汇入统一注册表。
- 工作流引擎已有 DAG 校验、运行记录、节点级步骤、并发限制和工作区读取边界。
- 开始节点已有变量定义，结束节点已有 `outputs` 配置，可作为 schema 编译来源。

### 2.2 当前 `run_workflow` 不是完整 Workflow-as-Tool

现状仍是一个通用内部工具：

```json
{
  "name": "run_workflow",
  "arguments": {
    "workflow_id": "内部资源 ID",
    "input_text": "单一字符串",
    "target_node_id": "可选内部节点 ID"
  }
}
```

缺口包括：

- 每条工作流没有独立工具身份、稳定名称和描述。
- 没有从开始/结束节点生成强类型输入输出 schema。
- 执行读取当前工作流定义，而不是不可变发布快照。
- Agent 需要知道或猜测 `workflow_id`，资源发现与 callable 契约混在一起。
- 没有 Workflow Tool 发布、停用、版本切换、回滚和引用治理。
- 没有 Agent `workflowRefs` 到运行时工具定义的适配链路。
- 工作流嵌套缺少统一调用链、循环检测和最大深度策略。
- 工作流 Agent 节点当前没有完整传递可信 `workspace_id` / actor 上下文，不能作为正式嵌套调用入口。

因此，现有 `run_workflow` 应保留为工作流领域内部的管理/试运行工具，但不能直接充当最终产品协议。

## 3. Dify 与 Sim 参考结论

### 3.1 Dify：平台原生 Workflow Tool Provider

Dify 的关键做法：

- 使用独立 Workflow Tool Provider，把工作流注册进统一 Tool Manager。
- 工具绑定已发布工作流版本，不执行任意草稿。
- 从工作流图读取输入变量并映射为工具参数。
- 从结束节点读取输出并生成 `output_schema`。
- Workflow Tool 执行器负责参数转换、文件输入、工作流运行和结果消息转换。
- 运行时携带 `workflow_call_depth` 和父级 trace 上下文。

参考代码：

- `reference-projects/dify/api/core/tools/workflow_as_tool/provider.py`
- `reference-projects/dify/api/core/tools/workflow_as_tool/tool.py`
- `reference-projects/dify/api/core/workflow/node_runtime.py`

适合千智采用的部分：独立工具身份、版本绑定、输入输出 schema 编译、统一 Tool Registry、调用深度和 trace。

不直接照搬的部分：Dify App/Provider 数据模型、插件运行时消息类型、租户和文件对象协议。

### 3.2 Sim：部署快照、内部工作流工具与 MCP surface

Sim 的关键做法：

- 草稿与部署明确分离，所有外部调用执行 active deployment snapshot。
- 工作流输入格式自动生成工具 JSON Schema；参数说明允许按工具覆盖。
- Agent 工具选择器把可用工作流作为 workflow 类型工具展示。
- 内部执行复用统一 `workflow_executor`，工作流 ID 和 input mapping 是隐藏参数。
- 子工作流执行维护 call chain，在运行前检测循环与深度。
- 发布工作流还可以暴露到 MCP Server；同一部署版本供 API、Chat、MCP 等 surface 使用。

参考代码与文档：

- `reference-projects/sim/apps/sim/blocks/custom/build-config.ts`
- `reference-projects/sim/apps/sim/executor/handlers/workflow/workflow-handler.ts`
- `reference-projects/sim/apps/sim/lib/mcp/workflow-tool-schema.ts`
- `reference-projects/sim/apps/docs/content/docs/en/workflows/deployment/index.mdx`
- `reference-projects/sim/apps/docs/content/docs/en/workflows/deployment/mcp.mdx`

适合千智采用的部分：草稿/部署隔离、隐藏内部绑定参数、稳定字段 ID、调用链、schema 同步和多 surface 演进方向。

V1 暂不采用的部分：组织级自定义 Block、跨工作区 owner authority、公开 MCP Server 管理和多 surface 部署中心。

### 3.3 千智适配选择

| 设计问题 | Dify | Sim | 千智 V1 选择 |
| :--- | :--- | :--- | :--- |
| 工具来源 | Workflow Tool Provider | 部署工作流/自定义 Block/MCP | 统一 `WorkflowToolRegistryProvider` |
| 执行版本 | 已发布版本 | active deployment snapshot | 不可变 revision，工具原子指向 active revision |
| 输入 schema | 工作流变量 | Start input format | 开始节点 `variables` 确定性编译 |
| 输出 schema | 工作流结束输出 | curated outputs / result | 结束节点 `outputs`，无结构时使用标准 `output` |
| 内部参数 | Runtime 注入 | 隐藏 workflowId/inputMapping | 全部服务端可信注入 |
| Agent 接入 | 统一 Tool Manager | Agent tool input | 统一 `AgentToolRegistry` + 渐进加载 |
| 循环保护 | call depth | call chain + depth | workflow/tool 调用链去重 + 深度/次数预算 |
| 外部暴露 | 平台工具生态 | MCP/API/Chat | Workflow App 三 surface：Tool、流程助手、私有 API |

## 4. 术语与边界

### 4.1 Workflow Draft

画布正在编辑的工作流。可保存、预览和试运行，但不能作为 Workflow Tool 的正式执行目标。

### 4.2 Workflow App

用户可管理的稳定发布身份，包含应用 key、显示名、描述、各 surface 状态和当前 active revision。为保持 V1 存量兼容，物理表暂沿用 `workflow_tools`，主 ID 同时是 `workflowAppId`；Agent 的 Workflow Tool surface 仍可将其作为 `workflowToolId` 使用。

### 4.3 Workflow Tool Revision

一次发布产生的不可变版本，包含工作流 snapshot、schema snapshot、风险摘要和来源 hash。所有调用先解析到
确定 revision，再开始执行。

### 4.4 Tool Binding

Workflow App 的 Tool surface 与 Agent 的授权引用。用户智能体通过 `workflowRefs` 保存 Workflow App ID；系统 `workflow` 子智能体通过领域目录获得候选，但仍需当前用户权限允许。

### 4.5 Workflow Assistant Surface

流程助手是 Workflow App 的固定流程入口，不是 Agent 定义的别名。它直接调用 `WorkflowSnapshotRunner`，不会创建 AgentRuntime、加载动态工具，或让模型决定执行哪条工作流。自然语言辅助若后续引入，只能在输入校验之前生成候选参数，不能影响 snapshot 的节点、边或权限。

### 4.6 External API Surface

External API 是 Workflow App 的第三种调用入口，不是把内部 `run_workflow` 直接暴露到公网。每个 API Key 绑定一个工作区和一个 Workflow App；运行时只解析该应用的 active revision，并以服务身份写入审计和运行记录。调用路径使用全局唯一且不可猜测的 `workflowAppId`，不能使用仅在工作区内唯一的 `appKey` 或 `toolKey`，从而避免跨工作区同名应用被错误路由。密钥只保存 SHA-256 哈希和前缀，原文仅在创建响应中返回一次。

2026-12-13 本地实现（未发布）：当 `WORKFLOW_EXECUTION_MODE=queued`，对外 Webhook 与 Agent 顶层发布工具把所选 revision 的不可变快照与版本号持久入队；不再读取当前草稿作为执行内容。Webhook 的密钥使用、入队与受理审计同事务提交。已确认受理后，后置审计失败不会把响应改报为未受理。

- `WORKFLOW_PUBLISHED_WAIT_SECONDS` 默认 30 秒（大于 0、不超过 300）。若在时限内得到了终态结果，保留原业务输出结构。未终态时，Webhook 返回 HTTP 202 及 `runId/status/pending/waitTimedOut`，没有 `outputs`；顶层工具返回明确的待处理状态。等待超时不等于运行失败，不取消、不退回同步执行，也不自动重提。
- 当前未新增对外结果查询 API，也未承诺 Webhook 重复 POST 的幂等性。持原应用 API Key 不能调用内部运行详情作为轮询接口；按内部授权查看运行记录。普通外部 `/run`、固定流程助手及嵌套工具调用保持同步。默认 `inprocess` 不变。

## 5. 目标架构

```text
Workflow Editor
  └── Publish as Tool
        ├── WorkflowToolEligibilityValidator
        ├── WorkflowToolSchemaCompiler
        ├── WorkflowRiskAnalyzer
        └── WorkflowToolPublisher
              ├── workflow_tools
              └── workflow_tool_revisions (immutable snapshot)

AgentRuntime
  ├── Agent/SubAgent resource bindings
  ├── WorkflowToolRegistryProvider
  │     └── 构造 AgentToolDefinition
  ├── search_tools / load_tool_detail
  └── WorkflowToolExecutor
        ├── authorization + approval
        ├── input validation
        ├── call-chain / budget policy
        ├── WorkflowSnapshotRunner
        └── output adapter + trace
```

### 5.1 模块职责

#### WorkflowToolEligibilityValidator

- 校验源工作流属于当前工作区。
- 复用持久化 guardrails 和 DAG planner。
- 要求至少一个有效开始节点和结束节点。
- 校验开始变量 ID、名称和结束输出名称稳定且无重复。
- 阻止引用不存在的模型、知识库、文件、动态工具、MCP、Skill 或其他 Workflow Tool。
- 不查询工作流运行记录，也不把成功试运行作为发布条件；试运行只用于用户主动调试。

#### WorkflowToolSchemaCompiler

- 从开始节点变量生成 JSON Schema Draft 2020-12 兼容对象 schema。
- 从结束节点 `outputs` 生成输出 schema。
- 使用稳定字段 ID 作为内部映射键；工具参数名使用发布时确定的稳定 key。
- 保存 `sourceFieldId → parameterName` 映射，允许显示名变化而不破坏历史 revision。
- 只允许发布界面覆盖参数 description，不允许覆盖类型、required、enum 或内部映射。

#### WorkflowToolPublisher

- 在单个事务中创建 revision、更新 active revision 和记录审计事件。
- revision 保存完整 workflow snapshot，不在运行时重新读取草稿图。
- 工具名在工作区内唯一；更新发布不改变稳定 tool key。
- schema 破坏性变化必须在发布确认中展示，并检查受影响 Agent 绑定。

#### WorkflowToolRegistryProvider

- 从当前工作区加载 enabled Workflow Tools。
- 根据 active revision 构造 `AgentToolDefinition`。
- 工具 schema 直接使用 revision 的 `input_schema`，不在每轮重新解析工作流图。
- 全局主 Agent discovery 不能借此绕过领域隔离；候选按调用主体和资源绑定过滤。

#### WorkflowToolExternalApiService

- 从 `Authorization: Bearer` 或 `X-API-Key` 解析服务 API Key，并用常量时间比较校验哈希。
- 确认 API Key、Workflow Tool 和 active revision 都处于启用状态，再按 revision snapshot 执行。
- 复用 `WorkflowToolExecutor` 的参数校验、输出适配、深度保护和运行记录；外部入口不接受 `workspaceId`、`workflowId` 或 `revisionId` 等内部参数。
- 写入 key 创建、撤销、外部调用成功/失败审计；密钥撤销或工具停用对后续请求立即生效。

#### WorkflowToolExecutor

- 只接受业务参数和 runtime trusted context。
- 校验工具状态、revision、用户权限、Agent binding、schema、审批和预算。
- 调用 `WorkflowSnapshotRunner` 执行 revision snapshot。
- 将工作流结果转换为统一 `AgentToolExecutionResult`，保留结构化数据、产物和错误。

#### WorkflowCallChainPolicy

- 调用链元素至少包含 `workflowToolId`、`revisionId`、`workflowId` 和 `runId`。
- 同一链路出现重复 workflow ID 或 Workflow Tool ID 时，在子运行创建前拒绝。
- V1 建议默认 `maxDepth=4`、单次 Agent run 最多 `maxWorkflowToolCalls=8`；最终值配置化。
- 深度预算、Agent max steps、工具调用预算和工作流节点预算分别计算，任何一项不能互相绕过。

## 6. 数据模型

### 6.1 `workflow_tools`（Workflow App 兼容存储）

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | string | Workflow App ID；兼容旧调用时也作为 Workflow Tool ID |
| `workspace_id` | string | 工作区边界 |
| `source_workflow_id` | string | 源工作流，仅服务端可见 |
| `tool_key` | string | 工作区内稳定唯一的小写应用标识；兼容旧 Tool 名称 |
| `display_name` | string | 用户可见名称 |
| `description` | text | Agent 选择工具的主要语义依据 |
| `enabled` | boolean | 流程应用总开关 |
| `tool_enabled` | boolean | 是否向 Agent Registry 暴露 Tool surface |
| `assistant_enabled` | boolean | 是否允许固定流程助手入口 |
| `api_enabled` | boolean | 是否允许私有 External API 入口 |
| `assistant_welcome_message` | text | 流程助手欢迎语，不参与流程执行语义 |
| `active_revision_id` | string | 当前调用版本 |
| `created_by` / `updated_by` | string | 操作人 |
| `created_at` / `updated_at` | timestamp | 生命周期时间 |

约束：

- `unique(workspace_id, tool_key)`。
- `unique(workspace_id, source_workflow_id)`：V1 一个工作流最多发布成一个 Workflow App；后续如需多个应用视图再放开。
- `active_revision_id` 必须属于同一 `workflow_tool_id`。

### 6.2 `workflow_tool_revisions`（Workflow App Revision 兼容存储）

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | string | Revision ID |
| `workflow_tool_id` | string | 所属工具 |
| `version` | integer | 单调递增版本号 |
| `source_workflow_hash` | string | 发布来源 hash |
| `workflow_snapshot` | json | 不可变节点、边和执行设置 |
| `input_schema` | json | 编译后的工具输入 schema |
| `output_schema` | json | 编译后的输出 schema |
| `field_mapping` | json | 稳定字段 ID 与参数名映射 |
| `risk_summary` | json | 节点/底层工具推导风险 |
| `published_by` | string | 发布人 |
| `published_at` | timestamp | 发布时间 |

约束：

- `unique(workflow_tool_id, version)`。
- revision 创建后只读；回滚通过切换 `active_revision_id`，不得原地覆盖 snapshot。

### 6.3 Agent 引用

`Agent Draft Spec V1.workflowRefs` 保存 Workflow App ID 列表（兼容既有 Workflow Tool ID）。发布 Agent 时验证：

```text
Agent workspace
  == Workflow App workspace
  == active revision source workspace
```

运行时把引用解析为固定 revision 列表并写入本次 Agent run snapshot。运行中即使工具切换版本，也不改变已开始任务的工具定义。

### 6.4 `workflow_tool_api_keys`（Workflow App API Key 兼容存储）

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | string | 服务 API Key ID |
| `workspace_id` | string | 工作区边界 |
| `workflow_tool_id` | string | 唯一绑定的 Workflow App，物理列名为兼容保留 |
| `name` | string | 调用方标识，如核心账务系统 |
| `key_prefix` | string | 创建后用于识别的前缀 |
| `key_hash` | string | SHA-256 不可逆哈希 |
| `enabled` | boolean | 撤销即设为 false |
| `created_by` / `last_used_at` | string/timestamp | 审计与排障字段 |

约束：密钥不存储原文；每次外部调用同时校验密钥、Workflow App、`api_enabled` 和 active revision 均可用。外部执行记录 `workflow.app_external_called`，创建和撤销分别写审计事件。

## 7. Schema 编译规则

### 7.1 输入

建议映射：

| 开始变量类型 | JSON Schema |
| :--- | :--- |
| `text` / `paragraph` / `select` | `string`；select 生成 `enum` |
| `number` | `number` |
| `integer` | `integer` |
| `boolean` | `boolean` |
| `object` | `object` |
| `array` | `array` |
| `file` | 千智 Workspace File 引用对象 |
| `files` | Workspace File 引用对象数组 |

编译要求：

- schema 根必须是 `type=object`，`additionalProperties=false`。
- required 由开始变量 `required` 决定。
- default、enum、最小/最大长度等只接受平台已知字段，不透传任意 JSON Schema。
- 参数 key 发布后保持稳定；显示 label 可以更新。
- 不把 `workflowId`、`workspaceId`、`actorUserId`、`revisionId`、`callChain` 暴露给模型。

### 7.2 输出

- 有结束节点 `outputs` 时，按输出项生成 object properties。
- 多个结束节点必须产生兼容 schema；不兼容时阻止发布，V1 不生成 `oneOf` 分支协议。
- 未配置结构化输出时使用：

```json
{
  "type": "object",
  "properties": {
    "output": { "type": "string" },
    "runId": { "type": "string" },
    "status": { "type": "string", "enum": ["succeeded", "failed"] },
    "artifacts": { "type": "array", "items": { "type": "object" } }
  },
  "required": ["output", "runId", "status"]
}
```

- 工具 Observation 中可包含 trace 摘要，但完整节点输入输出不默认注入模型上下文，避免体积和敏感信息失控。

### 7.3 Schema 变更

以下属于破坏性变更：

- 删除 required 参数。
- 修改参数类型。
- 把 optional 改为 required 且无默认值。
- 删除或改名已被 Agent 测试依赖的输出。

发布 UI 必须展示 diff；V1 允许用户确认后发布，但必须标记受影响 Agent 数量并要求重新测试这些 Agent。

## 8. 注册、发现与工具所有权

### 8.1 全局主 Agent

默认全局主 Agent 工具集合仍严格保持：

```text
workflow / knowledge / research / file / data / skill
search_tools / load_tool_detail
```

Workflow Tool 不作为新的 upfront 工具直接注入全局主 Agent。工作流领域任务仍委派 `workflow` 子智能体，避免破坏 V1 领域工具隔离基线。

### 8.2 `workflow` 子智能体

`workflow` 子智能体内部的渐进工具目录增加 `kind=workflow_tool`：

1. `search_tools` 按工具名称、description、输入字段和标签返回候选摘要。
2. `load_tool_detail` 校验权限后加载 active revision schema。
3. 实际执行时再次解析授权和本次 Agent run 固定 revision，避免 TOCTOU。

不能简单把全部 Workflow Tool 名称写入静态 `SubAgentDefinition.tools`；工具数量是工作区动态的，必须由运行时资源 provider 合并。

### 8.3 用户智能体

- 只加载 `workflowRefs` 中的 Workflow Tool。
- 与 `toolRefs`、`skillRefs`、`mcpRefs` 一起计算权限交集。
- 工具详情按需加载，不把全部 schema 常驻上下文。
- 用户智能体不能调用未绑定 Workflow Tool，也不能使用通用 `run_workflow` 绕过引用。

### 8.4 工作流 Agent 节点

工作流中的 Agent 节点若允许调用 Workflow Tool，必须补齐可信上下文传递：

- `workspace_id=context.workspace_id`
- 当前 actor 或可信服务主体
- 父 workflow run ID、父节点 ID、父 tool call ID
- 当前 call chain 与预算
- 父级停止/超时 signal

这些字段由 `NodeExecutionContext` 进入 `AgentRuntimeRunRequest`，不能从节点可编辑 config 读取。

## 9. 发布与调用流程

### 9.1 发布

```text
POST publish
  → 鉴权 workflow.edit + workflow.publish_tool
  → 读取当前工作区源工作流
  → guardrails + DAG + 资源引用校验
  → 校验当前草稿 hash、DAG 与 schema
  → 编译 input/output schema
  → 推导风险摘要
  → 展示或确认 schema/risk diff
  → 事务创建 immutable revision
  → 原子切换 active_revision_id
  → 审计 + registry cache 失效
```

### 9.2 调用

```text
Agent tool call
  → 根据工具 ID/key 解析 Workflow Tool
  → 验证 enabled、工作区、Agent binding、actor 权限
  → 固定 active revision
  → JSON Schema 参数校验
  → 计算风险并进入审批
  → 调用链、深度、次数、超时、并发检查
  → 创建 child workflow run
  → 执行 revision.workflow_snapshot
  → 输出 schema 适配
  → 写 tool call / child run / trace 关联
  → 返回 AgentToolExecutionResult
```

### 9.3 失败语义

| 阶段 | 错误示例 | 是否创建 child run |
| :--- | :--- | :--- |
| 解析 | 工具停用、版本缺失 | 否 |
| 授权 | 跨工作区、Agent 未绑定 | 否 |
| 参数 | required 缺失、类型错误 | 否 |
| 审批 | 等待、拒绝、过期 | 否；保留 Agent resume snapshot |
| 调用链 | 循环、超过深度或预算 | 否 |
| 执行 | 节点失败、超时、用户停止 | 是，记录 failed/cancelled run |
| 输出 | 结果不符合 output schema | 是，工具调用失败并保留原始审计结果 |

## 10. 权限与安全

实际调用权限：

```text
当前 actor 权限
∩ 当前工作区策略
∩ Agent 已发布定义中的 workflowRefs
∩ Workflow Tool enabled 状态
∩ Workflow Tool revision 风险策略
∩ 底层节点、工具、凭据和资源权限
∩ 本次审批结果
```

V1 安全规则：

- Workflow Tool 不继承发布者的个人权限或个人凭据。
- 每次调用使用当前可信 actor；没有 actor 的后台执行必须使用显式服务主体及其最小权限。
- 工具定义不能通过 description 或 schema 降低底层工具的审批级别。
- 初始 V1 沿用当前 `run_workflow` 保守策略：所有 Workflow Tool 正式执行默认需要确认；后续有评测依据后再开放低风险免确认。
- 文件、知识库、MCP、Skill、第三方连接器在发布和运行时都要做存在性与权限校验。
- snapshot 中不得保存明文密钥；只保存受管 credential/resource reference。
- 工具输出按调用 Agent 的可见范围裁剪，完整 trace 只在有权限的运行详情中展示。

## 11. 版本、缓存与一致性

- 发布事务提交后再使 registry cache 失效，不能先广播未提交版本。
- Agent run 启动时解析并固定 Workflow Tool revision；一次任务中重复调用同一工具使用同一 revision。
- 工具 active revision 切换使用条件更新或行锁，避免并发发布互相覆盖。
- 回滚只是把 active revision 指向历史不可变 revision，不复制或修改旧记录。
- 删除 revision 默认禁止；已产生运行记录或被 Agent revision 引用的版本永久保留。
- 工作流草稿 hash 与最近发布 hash 不同时，UI 显示“工具版本落后于草稿”，但线上调用继续稳定。

## 12. 可观测性

每次调用至少记录：

- `agentRunId` / `conversationId`
- `parentToolCallId`
- `workflowToolId` / `workflowToolRevisionId`
- `sourceWorkflowId` / `childWorkflowRunId`
- `actorUserId` / `workspaceId`
- `callDepth` / `callChain`
- 输入 schema 版本、参数摘要和敏感字段脱敏结果
- 审批状态、开始/结束时间、耗时、token、节点数和最终状态

trace 关系：

```text
Agent run span
  └── Workflow Tool call span
        └── Child workflow run span
              ├── node span
              ├── node span
              └── nested tool/workflow span
```

SSE 至少新增或复用标准事件表达：`tool_started`、`approval_required`、`workflow_child_started`、
`workflow_child_progress`、`workflow_child_completed`、`tool_completed`。前端默认显示摘要，按需展开子工作流运行详情。

## 13. API 与前端建议

### 13.1 API

建议资源面：

```text
POST   /api/v1/workflows/{workflowId}/tool-publications/preview
POST   /api/v1/workflows/{workflowId}/tool-publications
GET    /api/v1/workflows/tool-publications
GET    /api/v1/workflows/{workflowId}/tool-publications
PATCH  /api/v1/workflows/{workflowId}/tool-publications
DELETE /api/v1/workflows/{workflowId}/tool-publications
POST   /api/v1/workflows/{workflowId}/tool-publications/revisions/{revisionId}/activate
PATCH  /api/v1/workflows/{workflowId}/tool-publications/surfaces
GET    /api/v1/workflows/{workflowId}/tool-publications/api-keys
POST   /api/v1/workflows/{workflowId}/tool-publications/api-keys
DELETE /api/v1/workflows/{workflowId}/tool-publications/api-keys/{keyId}

# 平台内流程助手入口：要求用户登录态和 workflow.run 权限
POST   /api/v1/workflow-apps/{workflowAppId}/run

# 外部系统入口：不依赖用户登录态，仅使用服务 API Key 鉴权
POST   /api/v1/external/workflow-apps/{workflowAppId}/run

# 兼容旧客户端，后续废弃
POST   /api/v1/external/workflow-tools/{workflowToolId}/run
```

发布 preview 返回工具 metadata、schema、风险摘要和当前 source hash；正式发布必须携带该 base hash，防止旧预览发布新草稿。受影响 Agent 和引用查询在 Agent Builder 绑定链路完成后补充。

### 13.2 前端

工作流工具栏增加“发布为工具”：

- 首次发布：使用中文表单确认名称、tool key、版本号、description、输入输出预览和风险。
- 更新发布：草稿与 active revision diff、schema breaking change、受影响 Agent 数量。
- 已发布状态：展示当前状态和版本历史，支持停用、重新启用、切换版本、发布新版本和解除发布。
- 解除发布属于不可逆操作，前端必须二次确认；普通下架优先使用可恢复的停用操作。
- API 管理区：创建、列出和撤销服务 API Key；创建成功时仅展示一次完整密钥，并提供固定 `workflowAppId` 调用地址、JSON 输入 schema 和 cURL 示例。
- 入口管理区：分别开启或关闭 Tool、流程助手、External API；关闭任一入口不删除发布版本，重新开启后继续使用当前 active revision。

智能体编辑页：

- Workflow Tools 独立资源分组，不与通用 HTTP/MCP 工具混为一项。
- 选择器只展示当前工作区 enabled 工具及其 active version。
- 展示输入输出、风险、最近发布者和更新时间。

## 14. 与现有代码的衔接点

> 下表描述当前实现与后续增强的边界；Workflow App 三个 surface 已开始落地，存量 Tool 发布接口和物理表保持兼容。

| 现有模块 | 未来变化 |
| :--- | :--- |
| `core/agent/tools/workflow.py` | 保留管理/试运行工具；正式调用迁移到独立 Workflow Tool executor |
| `core/agent/dynamic_tools/registry_provider.py` | 增加工作区 Workflow Tool provider |
| `core/agent/subagent_tooling.py` | 支持按主体和绑定发现 `kind=workflow_tool` |
| `core/agent/runtime.py` | 固定本次 run 的资源 revision，向子调用传递 call chain/budget |
| `core/nodes/handlers/_agent.py` | 从可信 context 传递 workspace、actor、父 run 和停止信号 |
| `services/workflow_service.py` | 抽出执行指定 immutable definition/snapshot 的 Runner |
| `models/` / migrations | 存量工具身份与 revision 表兼容承载 Workflow App；增加 surface 状态字段 |
| Agent Draft adapter | 将 `workflowRefs` 编译进子智能体私有工具集合 |
| 工作流/智能体前端 | 发布、schema diff、绑定、版本和运行详情 UI |

## 15. 兼容与迁移策略

- 不自动把现有所有工作流发布成流程应用；用户必须显式保存、确认发布信息并发布，试运行可选。
- 当前 `run_workflow` 暂时保留，避免破坏 workflow 子智能体已有查询、试运行和诊断能力。
- 新用户智能体不得把裸 `run_workflow` 写入 `toolRefs`；必须使用 `workflowRefs`。
- 旧会话里的 `run_workflow` tool call 继续可读，trace 展示为 legacy internal call。
- 当前 `workflow_tools`、`workflow_tool_revisions`、`workflow_tool_api_keys` 的物理名称及旧 External Tool URL 保持兼容；领域层统一称 Workflow App，新 URL 使用 `workflowAppId`。
- 后续开放 MCP 时直接把 Workflow App 的 Tool surface active revision 映射到 MCP `tools/list` / `tools/call`，不重新发明发布版本和 schema 来源。

## 16. 测试与验收门禁

### 16.1 Schema

- 开始变量所有支持类型映射正确。
- required、default、enum 和 description 正确。
- 非法字段名、重复参数、多个不兼容结束节点阻止发布。
- schema override 只能改变允许字段。
- breaking change diff 稳定且可复现。

### 16.2 发布与版本

- 未保存/未通过结构校验、跨工作区资源和坏图不能发布；没有试运行记录不影响发布。
- 发布后编辑草稿不改变 active revision。
- 并发发布不会产生错乱 active revision。
- 回滚后新调用命中旧 revision，历史 run 仍指向原 revision。

### 16.3 Agent 调用

- 全局主 Agent 默认工具集合不发生变化。
- workflow 子智能体可渐进发现已授权工具，不能发现跨工作区或 disabled 工具。
- 用户智能体只能调用 `workflowRefs` 中的工具。
- 模型参数中伪造 workspace、workflow ID、actor 或 revision 被忽略/拒绝。
- 参数错误在 child run 创建前失败。

### 16.4 流程助手与 External API

- 流程助手只在 `assistant_enabled` 且流程应用总开关开启时可执行；请求不经过 AgentRuntime、动态工具发现或模型路由。
- External API 只在 `api_enabled`、有效 API Key 和流程应用总开关同时满足时可执行；撤销密钥或关闭 API surface 后新请求立即拒绝。
- Tool、流程助手、External API 对同一时刻的调用均解析相同 active revision；回滚后仅影响新调用。

### 16.5 嵌套与恢复

- A → A、A → B → A 在执行前拒绝。
- 超过最大深度、调用次数、总步数或超时后停止并释放并发槽。
- 父 Agent/工作流停止会传播到子工作流。
- 审批恢复后使用原 revision 和原参数，不重新选择 active revision。
- 单个子工作流失败返回结构化错误，控制权回到调用 Agent，不无限重试。

### 16.6 权限与审计

- A/B 工作区发布、读取、绑定、调用和运行详情均有 IDOR 回归。
- 发布者个人凭据不会被其他成员继承。
- 审批、版本、actor、父子 run 和 tool call 关联完整。
- 敏感输入输出在日志和模型 Observation 中按策略脱敏。

## 17. 分阶段实施建议

当前建议实施顺序：

1. **发布基础**：数据模型、资格校验、schema compiler、不可变 revision、发布/回滚 API。
2. **内部工具执行**：Registry Provider、Executor、snapshot runner、审批与结构化结果。
3. **Agent 接入**：workflow 子智能体渐进发现、用户智能体 `workflowRefs`、run 级 revision 固定。
4. **嵌套与观测**：可信上下文、调用链、循环/深度/预算、父子 trace 和停止传播。
5. **产品界面与回归**：发布/版本/绑定 UI、IDOR、安全、故障恢复和典型场景测试。
6. **Workflow App surfaces**：Tool、流程助手、私有 API 共用发布快照和执行内核；公开 MCP 仍作为后续 surface。

## 18. 已确认的产品决策与待办

1. 只有不可变发布版本可被调用，草稿和当前 DB 版本永不作为正式调用目标。
2. V1 一个源工作流只对应一个 Workflow App，通过 revision 更新而不是重复发布多个应用。
3. 全局主 Agent 默认工具面保持不变，Tool surface 仍由 `workflow` 子智能体或显式用户智能体绑定使用。
4. 流程助手是固定工作流入口，不使用 AgentRuntime 的自主规划、动态工具发现或路由。
5. External API 是 Workflow App 的 API Key 私有 surface；公开 MCP Server 与匿名调用后续再做。
6. 待完成：前端入口管理、Agent Builder `workflowRefs` 持久化绑定、异步/流式 API 与企业级限流/幂等策略。
