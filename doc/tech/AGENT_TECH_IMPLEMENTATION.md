# Agent 技术实现调研与落地方案

更新时间：2026-06-21

## 1. 结论

Agent 已上调为 P0 核心能力。它不是单独的“智能体页面”，而是 AI 生产工作流的核心运行时：

- Copilot 需要通过 AgentRuntime 调用 workflow tools 增量编辑工作流。
- 工作流里的 Agent 节点需要调用模型、工具、记忆、知识库和插件。
- 工具调用过程必须可追踪、可回放、可展示给用户。

## 2. Sim Agent / Copilot 调研结论

参考：

- Sim Agent 文档：https://docs.sim.ai/agents
- 本地参考代码：`reference-projects/sim/apps/sim`
- Copilot 对齐索引：`doc/tech/SIM_COPILOT_ALIGNMENT.md`

Sim 的关键设计：

| 能力 | Sim 做法 | 千智当前状态 | 判断 |
| :--- | :--- | :--- | :--- |
| 会话隔离 | `chatId + workflowId/workspaceId` | **已完成** | ✅ 对齐 |
| 多轮上下文 | 读取历史消息、资源上下文、当前 workflow | **已完成** | ✅ 对齐 |
| 意图处理 | agent tool calling | **已完成** | ✅ 对齐 |
| 工具目录 | 统一 tool catalog/schema | 9 个工具（含 edit_workflow） | ✅ 对齐 |
| 工作流编辑 | `edit_workflow` operation 增量修改 | **已完成**（单工具 batch operations，对齐 Sim） | ✅ 对齐 |
| AutoLayout | DAG 拓扑排序 + 目标布局 | **已完成** | ✅ 对齐 |
| 自动连线 | add_node 自动插入 | **已完成** | ✅ 对齐 |
| 工具执行 | 校验、权限、执行、结果回灌 | **已完成** | ✅ 对齐 |
| Tool Schema / Prompt 生成 | 从 node catalog + tool catalog 生成 | Active 路径已动态化，但仍写在 `copilot_service.py` | **差距 P1** |
| 工具上下文 | userId + envVars | 仅 workflowId | **差距 P1** |
| Tool Trace | trace collector | 无 | **差距 P2** |
| SSE 流式 tool call | 全程流式 | 仅 workflow + chunk | **差距 P2** |
| checkpoint | stream + tool call + resume | 同步循环 | **差距 P3** |
| 工具生态 | 文件/知识库/搜索/部署/MCP | 仅工作流编辑 | **差距 P4** |

### 工具覆盖度补充

| 类别 | Sim 工具 | 千智当前 | 差距 |
| :--- | :--- | :--- | :--- |
| 工作流编辑 | `edit_workflow` 等增量编辑 | 已覆盖主链 | 基本对齐 |
| 文件管理 | create/edit/delete/rename/move file + folders | 无 | P4 |
| 知识库 | knowledge_base (search/create/update) | knowledge 节点仅查询 | P4 |
| 搜索 | search_online, search_documentation | 无 | P4 |
| 凭据 / 环境 | get_credentials, manage_credential, set_environment_variables | 无 | P1-P4 |
| MCP / 自定义工具 | manage_mcp_tool, manage_custom_tool | 无 | P4 |

## 3. 当前实现状态 (2026-06-21)

### 已完成

| 模块 | 状态 | 说明 |
| :--- | :--- | :--- |
| LLM Tool Calling | **已完成** | AgentRuntime 支持 OpenAI function calling，LLM 自主决定工具调用 |
| ToolRegistry | **已完成** | 12 个工具：list/add/insert/edit/rename/delete/connect/disconnect/search/move/validate/insert_before_end |
| AutoLayout | **已完成** | DAG 拓扑排序分层 + 同层垂直排列 + 重叠检测，每次保存自动应用 |
| 自动连线 | **已完成** | add_node 自动插入到 end 节点前（断开旧连线→新连线） |
| 会话上下文 | **已完成** | 每个 workflow 独立会话，历史消息注入 agent |
| 动态 Prompt / Context | **已完成** | `copilot_service.py` 运行时动态生成 tool catalog、node catalog、workflow snapshot，不再依赖静态 prompt 常量 |
| 内置 Tool Catalog | **已完成** | 新增 `tool_descriptions.py`、`tool_catalog.py`，API / runtime / copilot 共用一份 exposed built-in catalog |
| 内置 Node Catalog | **已完成** | 新增 `node_catalog.py`，`/workflows/node-schemas` 与 Copilot 节点目录共用一份 exposed built-in node catalog |
| /generate 统一路径 | **已完成** | 初始生成走 tool calling（创建空白 + tool calling 填充） |
| /generate/stream SSE | **已完成** | 步骤进度事件（analyzing/planning/building/configuring/validating）+ activity/heartbeat/workflow/chunk/done/error |
| 当前画布复用 | **已完成** | `/generate/stream` 支持 `workflowId`，空白画布生成会复用当前 workflow 而不是新建第二张画布 |
| Provider 抽象层 | **已完成** | OpenAI 兼容 + Mock + tool_calls 解析 |
| 运行入口 / 引用查询工具 | **已完成** | 新增 `get_workflow_run_options`、`get_node_upstream_references` |
| 主路径连通性校验 | **已完成** | Planner 增加 reachable / dead-end / orphan-end 校验 |
| 运维日志增强 | **已完成** | prompt 元数据、workflow snapshot、tool 调用结果、workflowDiff、activity 事件、token/context 预算均落日志 |

### 关键文件

| 文件 | 职责 |
| :--- | :--- |
| `backend/app/core/agent/runtime.py` | AgentRuntime — 多步 tool calling 循环 |
| `backend/app/core/agent/tool_descriptions.py` | Tool description builder — Copilot 工具描述生成 |
| `backend/app/core/agent/tool_catalog.py` | Tool catalog builder — exposed built-in tools / schema 标准化输出 |
| `backend/app/core/agent/node_catalog.py` | Node catalog builder — exposed built-in nodes / schema 标准化输出 |
| `backend/app/core/agent/tools/registry.py` | ToolRegistry — 工具注册、schema、执行 |
| `backend/app/core/agent/tools/workflow.py` | Workflow tools — 增量编辑 + 运行入口查询 + 上游引用查询 |
| `backend/app/core/workflow/autolayout.py` | AutoLayout — DAG 布局算法 |
| `backend/app/core/workflow/planner.py` | GraphPlanner — DAG 校验、执行计划、主路径连通性校验 |
| `backend/app/core/model/provider.py` | ModelProvider 协议 + ModelResponse |
| `backend/app/core/model/openai_provider.py` | OpenAI 兼容 Provider |
| `backend/app/services/copilot_service.py` | CopilotService — 工作流级 Copilot 编排，当前也承担动态 catalog/context 构造 |
| `backend/app/services/workflow_service.py` | WorkflowService — CRUD + 空白工作流创建 |
| `apps/web/app/api/workflows/generate/stream/route.ts` | Next 本地流式代理，绕过 `/api/v1` rewrite 缓冲，透传 SSE |

### 当前不足

| 问题 | 优先级 | 说明 |
| :--- | :--- | :--- |
| prompt rules 仍在 payload builder 中 | P1 | tool/node catalog 已独立，但系统提示词规则与上下文拼装还可继续细拆 |
| 缺 userId/envVars 上下文 | P1 | 工具无法访问 API key 等环境变量 |
| 缺 Tool Trace 持久化 | P2 | 日志里已有 tool 调用结果和 token 预算，但尚未落库做历史查询 |
| SSE 仍是语义级事件流 | P2 | 已有阶段、activity、模型摘要和 tool 结果，但未做到 token 级 text/tool_call 原样流 |
| 同步循环无 checkpoint | P3 | 长流程可能超时 |
| workflow lint 仍不完整 | P3 | 已补主路径连通性，但缺更细的节点配置 / 数据引用校验 |
| 工具生态不足 | P4 | 缺文件/知识库/搜索/部署/MCP 工具 |

## 4. 目标架构

```mermaid
flowchart LR
  User["用户"] --> Copilot["Copilot API"]
  Copilot --> Memory["Conversation Memory"]
  Copilot --> Runtime["AgentRuntime"]
  Runtime --> Model["Model Provider"]
  Runtime --> Planner["LLM Tool Planner"]
  Planner --> Tools["ToolRegistry"]
  Tools --> WorkflowTools["Workflow Edit Tools"]
  Tools --> PluginTools["Plugin / MCP Tools"]
  WorkflowTools --> Validator["Workflow Lint"]
  Validator --> Repo["Workflow Repository"]
  Runtime --> Trace["Tool Trace"]
  Trace --> Memory
```

## 5. 后端模块边界

| 模块 | 路径 | 职责 |
| :--- | :--- | :--- |
| AgentRuntime | `backend/app/core/agent/runtime.py` | 多步模型/工具循环 |
| Agent planner | `backend/app/core/agent/planner.py` | 从模型输出解析 toolCalls，fallback 规则规划 |
| Agent memory | `backend/app/core/agent/memory.py` | 加载会话历史、压缩摘要、上下文窗口 |
| ToolRegistry | `backend/app/core/agent/tools/registry.py` | 工具注册、schema、执行入口 |
| Workflow tools | `backend/app/core/agent/tools/workflow.py` | workflow 查询、编辑、校验工具 |
| Workflow edit engine | `backend/app/core/workflow/edit_engine.py` | operation 应用、diff 生成 |
| Workflow lint | `backend/app/core/workflow/lint.py` | 图结构、节点配置、handler 校验 |
| CopilotService | `backend/app/services/copilot_service.py` | 工作流级 Copilot 编排，不堆具体 planner/engine |

原则：CopilotService 只做编排，planner、memory、edit engine、lint 都拆独立模块。

## 6. 与 Sim 的详细差距

### 架构差距

| 特性 | Sim | 千智 | 差距 |
| :--- | :--- | :--- | :--- |
| Tool Schema 来源 | 自动生成（从 node catalog + tool catalog） | 已改为 tool catalog + node catalog 双 catalog 驱动，但 prompt rules 仍未完全独立 | P1 |
| Tool 执行上下文 | userId + workspaceId + workflowId + chatId + envVars | workflowId | P1 |
| Tool Trace | 完整 trace collector（span、duration、token usage） | toolCalls 列表 | P2 |
| Tool 危险操作标记 | destructive / promptBeforeExecute | 无 | P2 |
| Tool 超时 / 取消 | abortSignal + timeout | 无 | P2-P3 |
| Tool 并发执行 | 部分工具可并行 | 串行执行 | P3 |

### 运行时差距

| 特性 | Sim | 千智 | 差距 |
| :--- | :--- | :--- | :--- |
| 异步 Run | async lifecycle + checkpoint + resume | 同步多步循环 | P3 |
| SSE 流式输出 | text + tool_call + tool_result + complete | workflow + chunk + done | P2 |
| 会话持久化 | 消息 + toolCalls + workflowDiff + runStatus 全持久化 | messages 为主 | P2-P3 |
| 运行中断/恢复 | abort + resume | 无 | P3 |

### Prompt / Context 差距

| 特性 | Sim | 千智 | 差距 |
| :--- | :--- | :--- | :--- |
| System Prompt | 动态生成（含 workflow 状态、工具描述、环境变量） | 已动态生成 tool catalog + node catalog | 基本对齐，仍缺 env/user/workspace |
| Workflow 上下文 | 完整 workflow JSON 注入 messages | 已注入 workflow snapshot | 基本对齐 |
| 历史消息 | 最近 N 条 user/assistant/tool 消息 | 最近 user/assistant 为主 | P2 |
| Tool 描述生成 | `getCopilotToolDescription()` 独立构造 | 已拆 `tool_descriptions.py` | 基本对齐 |

## 7. AgentRuntime 输入输出协议

### 输入

```json
{
  "workflowId": "wf_001",
  "conversationId": "conv_001",
  "messages": [
    {"role": "system", "content": "你是企业工作流编排助手"},
    {"role": "user", "content": "给售后回复后面加一个企微通知"}
  ],
  "tools": [
    {
      "name": "edit_workflow",
      "usageControl": "auto",
      "schema": {}
    }
  ],
  "maxSteps": 6
}
```

### 输出

```json
{
  "status": "succeeded",
  "content": "已为你新增企业微信通知节点，并连接到售后回复之后。",
  "toolCalls": [
    {
      "name": "edit_workflow",
      "arguments": {
        "operations": []
      },
      "result": {
        "workflowDiff": {},
        "lint": {}
      }
    }
  ],
  "tokens": {"prompt": 1200, "completion": 300, "total": 1500}
}
```

## 8. 当前 Agent Tool 清单（2026-06-21）

说明：

- 当前 exposed built-in tools 共 **9 个**。
- 其中 workflow 类 6 个（1 个编辑 + 5 个只读），browser 类 3 个。
- 当前主能力仍然集中在“工作流编辑/查询 + 浏览器辅助”，已合并为单一 edit_workflow 工具。

### 8.1 Workflow Tools

#### 编辑工具

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `edit_workflow` | **已完成** | **统一编辑工具**（对齐 Sim），支持 add/edit/delete 操作，batch operations 模式。操作按 delete→add→edit 顺序执行，连线延迟到所有节点创建后处理。包含 DAG 校验 + lint 报告。 |

#### 只读查询工具

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `get_workflow` | **已完成** | 读取完整工作流快照（节点、边、类型统计） |
| `list_nodes` | **已完成** | 查看当前工作流节点和连接 |
| `search_nodes` | **已完成** | 按关键词/类型搜索节点 |
| `get_workflow_run_options` | **已完成** | 读取开始节点/Webhook 的真实运行入口和输入结构 |
| `get_node_upstream_references` | **已完成** | 查询节点可引用的上游输出和变量 |

### 8.2 Browser Tools

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `browser_use_run_task` | **已完成** | 执行浏览器任务 |
| `browser_use_extract` | **已完成** | 从页面提取结构化内容 |
| `browser_use_screenshot` | **已完成** | 浏览器截图 |

### 8.3 与 Sim 的工具面对比

| 类别 | Sim | 千智当前 | 判断 |
| :--- | :--- | :--- | :--- |
| 工作流编辑主协议 | `edit_workflow` 单工具 + operations 协议 | `edit_workflow` 单工具 + operations 协议 | ✅ 已对齐 |
| 工作流读取/校验 | 有 | 有 | 基本对齐 |
| 浏览器辅助 | 有类似外部能力接入 | 有 3 个 browser tools | 基本可用 |
| 文件工具 | create/edit/delete/move file/folder | 无 | 缺口 P4 |
| 搜索工具 | `search_online`、`search_documentation` | 无 | 缺口 P4 |
| 知识库工具 | `knowledge_base` | 无统一 agent tool，仅节点侧能力 | 缺口 P4 |
| 环境/凭据工具 | `set_environment_variables`、credentials 相关 | 无 | 缺口 P1-P4 |
| MCP / 自定义工具 | `manage_mcp_tool`、`manage_custom_tool` | 无 | 缺口 P4 |
| 部署类工具 | deploy / redeploy / publish | 无 | 缺口 P4 |

### 8.4 后续补齐原则

1. 先补 sim 主链必需工具，不先扩散到用户自定义 skill/tool。
2. 优先补“统一协议层”而不是继续堆静态 prompt 规则。
3. 新增工具必须同步进入 `tool_catalog.py` 的标准化输出层，避免再次出现 runtime、API、prompt 各自维护一份描述。
4. 每个工具后续都要补齐日志字段：输入摘要、执行耗时、结果摘要、失败原因、是否需要确认。

所有工具执行后自动调用 AutoLayout 重排节点位置。

## 9. 当前排期

1. ~~修复文档和 Copilot 中文乱码~~ ✅
2. ~~Copilot 会话上下文闭环~~ ✅
3. ~~LLM Tool Planner~~ ✅
4. ~~`edit_workflow` operation 引擎~~ ✅
5. ~~AutoLayout + 自动连线~~ ✅
6. ~~静态 prompt 下的节点配置说明~~ ✅（已由动态 catalog/context 替代）
7. ~~Copilot catalog / prompt builder 拆层，对齐 sim 架构~~ ✅（已动态化 tool catalog + node catalog）
8. ~~`edit_workflow` 单工具架构对齐 Sim~~ ✅（batch operations + deferred connections + pending connections + DAG 校验 + lint）
8. Tool 执行上下文（userId + envVars）
9. Workflow Lint 与可用性兜底
10. Tool Trace 体系
11. SSE 流式 tool call 输出
12. 变更预览与确认（dryRun）
13. 异步 Run + Checkpoint / Resume

## 10. 本阶段不做

- 不直接迁移 Sim 的 Go 后端
- 不先做完整 MCP 市场
- 不先做复杂多用户权限
- 不先做异步 run/checkpoint，等同步循环与工具链继续稳定
- 不在本轮实现用户自定义 skill / tool，先把内置 catalog 与运行链路做稳

## 11. MVP 验收标准

1. 每个 workflow 有独立助手会话，切换工作流不串消息。
2. 用户说“给这个流程加一个企业微信通知节点”，Agent 通过工具增量修改，而不是整流覆盖。
3. 用户连续追问“再加一个邮件通知”，模型能基于历史和当前 workflow 继续编辑。
4. 每次工具调用都有参数、结果、diff 和用户可读总结。
5. 编辑后 workflow 通过校验；不通过时返回用户能理解的错误。
6. 模型不可用时，规则 fallback 仍能完成最小单节点新增。

## 12. 技术风险

| 风险 | 处理方式 |
| :--- | :--- |
| 模型输出非法 toolCalls | JSON schema 校验 + fallback planner |
| 工具误删节点 | dryRun + 用户确认 |
| 上下文过长 | sliding window + summary |
| workflow 被模型改坏 | lint + 自动修复 + 拒绝保存 |
| 代码继续堆大文件 | planner/memory/edit/lint 拆模块 |
| 中文乱码 | 全部文档和源码使用 UTF-8，避免 PowerShell 非 UTF-8 写入 |
