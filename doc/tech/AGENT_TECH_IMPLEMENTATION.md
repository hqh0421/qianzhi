# Agent 技术实现调研与落地方案

更新时间：2026-06-20

## 1. 结论

Agent 已上调为 P0 核心能力。它不是单独的“智能体页面”，而是 AI 生产工作流的核心运行时：

- Copilot 需要通过 AgentRuntime 调用 workflow tools 增量编辑工作流。
- 工作流里的 Agent 节点需要调用模型、工具、记忆、知识库和插件。
- 工具调用过程必须可追踪、可回放、可展示给用户。

## 2. Sim Agent / Copilot 调研结论

参考：

- Sim Agent 文档：https://docs.sim.ai/agents
- 本地参考代码：`reference-projects/sim/apps/sim`
- 详细 Copilot 对齐方案：`doc/tech/SIM_COPILOT_ALIGNMENT.md`

Sim 的关键设计：

| 能力 | Sim 做法 | 千智当前状态 | 判断 |
| :--- | :--- | :--- | :--- |
| 会话隔离 | `chatId + workflowId/workspaceId` | **已完成** | ✅ 对齐 |
| 多轮上下文 | 读取历史消息、资源上下文、当前 workflow | **已完成** | ✅ 对齐 |
| 意图处理 | agent tool calling | **已完成** | ✅ 对齐 |
| 工具目录 | 统一 tool catalog/schema | 12 个工具 | ✅ 基本对齐 |
| 工作流编辑 | `edit_workflow` operation 增量修改 | **已完成** | ✅ 对齐 |
| AutoLayout | DAG 拓扑排序 + 目标布局 | **已完成** | ✅ 对齐 |
| 自动连线 | add_node 自动插入 | **已完成** | ✅ 对齐 |
| 工具执行 | 校验、权限、执行、结果回灌 | **已完成** | ✅ 对齐 |
| Tool Schema 自动生成 | 从 node catalog 生成 | 静态文本 | **差距 P1** |
| 工具上下文 | userId + envVars | 仅 workflowId | **差距 P1** |
| Tool Trace | trace collector | 无 | **差距 P2** |
| SSE 流式 tool call | 全程流式 | 仅 workflow + chunk | **差距 P2** |
| checkpoint | stream + tool call + resume | 同步循环 | **差距 P3** |
| 工具生态 | 文件/知识库/搜索/部署/MCP | 仅工作流编辑 | **差距 P4** |

## 3. 当前实现状态 (2026-06-20)

### 已完成

| 模块 | 状态 | 说明 |
| :--- | :--- | :--- |
| LLM Tool Calling | **已完成** | AgentRuntime 支持 OpenAI function calling，LLM 自主决定工具调用 |
| ToolRegistry | **已完成** | 12 个工具：list/add/insert/edit/rename/delete/connect/disconnect/search/move/validate/insert_before_end |
| AutoLayout | **已完成** | DAG 拓扑排序分层 + 同层垂直排列 + 重叠检测，每次保存自动应用 |
| 自动连线 | **已完成** | add_node 自动插入到 end 节点前（断开旧连线→新连线） |
| 会话上下文 | **已完成** | 每个 workflow 独立会话，历史消息注入 agent |
| 节点配置 Schema | **已完成** | System prompt 包含完整节点 config 字段说明 |
| /generate 统一路径 | **已完成** | 初始生成走 tool calling（创建空白 + tool calling 填充） |
| /generate/stream SSE | **已完成** | 步骤进度事件（analyzing/planning/building/configuring/validating） |
| Provider 抽象层 | **已完成** | OpenAI 兼容 + Mock + tool_calls 解析 |

### 关键文件

| 文件 | 职责 |
| :--- | :--- |
| `backend/app/core/agent/runtime.py` | AgentRuntime — 多步 tool calling 循环 |
| `backend/app/core/agent/tools/registry.py` | ToolRegistry — 工具注册、schema、执行 |
| `backend/app/core/agent/tools/workflow.py` | Workflow tools — 12 个增量编辑工具 |
| `backend/app/core/workflow/autolayout.py` | AutoLayout — DAG 布局算法 |
| `backend/app/core/model/provider.py` | ModelProvider 协议 + ModelResponse |
| `backend/app/core/model/openai_provider.py` | OpenAI 兼容 Provider |
| `backend/app/services/copilot_service.py` | CopilotService — 工作流级 Copilot 编排 |
| `backend/app/services/workflow_service.py` | WorkflowService — CRUD + 空白工作流创建 |

### 当前不足

| 问题 | 优先级 | 说明 |
| :--- | :--- | :--- |
| Tool Schema 静态文本 | P1 | 应从 node catalog 自动生成 JSON Schema |
| 缺 userId/envVars 上下文 | P1 | 工具无法访问 API key 等环境变量 |
| 缺 Tool Trace | P2 | 无法追踪每次工具调用的耗时/输入/输出 |
| SSE 缺 tool_call 实时流 | P2 | 用户看不到工具执行过程 |
| 同步循环无 checkpoint | P3 | 长流程可能超时 |
| 缺 workflow lint | P3 | 无环路/孤立节点/必填配置校验 |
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

## 6. AgentRuntime 输入输出协议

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

## 7. Workflow Tools（已完成）

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `list_nodes` | **已完成** | 查看当前工作流节点和连接 |
| `add_node` | **已完成** | 新增节点 + 自动连线（插入到 end 前） |
| `insert_node_before_end` | **已完成** | 在结束节点前插入 |
| `edit_node` | **已完成** | 编辑节点配置 |
| `rename_node` | **已完成** | 重命名节点 |
| `delete_node` | **已完成** | 删除节点 |
| `connect_nodes` | **已完成** | 连接两个节点 |
| `disconnect_nodes` | **已完成** | 删除连接 |
| `search_nodes` | **已完成** | 按类型/关键词搜索节点 |
| `move_node` | **已完成** | 移动节点位置 |
| `validate_workflow` | **已完成** | 校验工作流结构 |

所有工具执行后自动调用 AutoLayout 重排节点位置。

## 8. 当前排期

1. ~~修复文档和 Copilot 中文乱码~~ ✅
2. ~~Copilot 会话上下文闭环~~ ✅
3. ~~LLM Tool Planner~~ ✅
4. ~~`edit_workflow` operation 引擎~~ ✅
5. ~~AutoLayout + 自动连线~~ ✅
6. ~~节点配置 Schema 注入 system prompt~~ ✅
7. Tool Schema 自动生成（从 node catalog）
8. Tool 执行上下文（userId + envVars）
9. Workflow Lint 与可用性兜底
10. Tool Trace 体系
11. SSE 流式 tool call 输出
12. 变更预览与确认（dryRun）
13. 异步 Run + Checkpoint / Resume

## 9. MVP 验收标准

1. 每个 workflow 有独立助手会话，切换工作流不串消息。
2. 用户说“给这个流程加一个企业微信通知节点”，Agent 通过工具增量修改，而不是整流覆盖。
3. 用户连续追问“再加一个邮件通知”，模型能基于历史和当前 workflow 继续编辑。
4. 每次工具调用都有参数、结果、diff 和用户可读总结。
5. 编辑后 workflow 通过校验；不通过时返回用户能理解的错误。
6. 模型不可用时，规则 fallback 仍能完成最小单节点新增。

## 10. 技术风险

| 风险 | 处理方式 |
| :--- | :--- |
| 模型输出非法 toolCalls | JSON schema 校验 + fallback planner |
| 工具误删节点 | dryRun + 用户确认 |
| 上下文过长 | sliding window + summary |
| workflow 被模型改坏 | lint + 自动修复 + 拒绝保存 |
| 代码继续堆大文件 | planner/memory/edit/lint 拆模块 |
| 中文乱码 | 全部文档和源码使用 UTF-8，避免 PowerShell 非 UTF-8 写入 |
