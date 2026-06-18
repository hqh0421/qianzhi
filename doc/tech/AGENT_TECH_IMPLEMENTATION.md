# Agent 技术实现调研与落地方案

更新时间：2026-06-18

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
| 会话隔离 | `chatId + workflowId/workspaceId` | 有 conversations/messages MVP | P0 补历史加载和注入 |
| 多轮上下文 | 读取历史消息、资源上下文、当前 workflow | 当前主要只用本轮 prompt | P0 |
| 意图处理 | 不做独立通用 intent classifier，交给 agent tool calling | 当前规则 planner | P0 改为 LLM tool planner |
| 工具目录 | 统一 tool catalog/schema | ToolRegistry MVP 已有 | P0 补 schema 暴露 |
| 工作流编辑 | `edit_workflow` operation 增量修改 | 只有单节点插入工具 | P0 |
| 工具执行 | 校验、权限、执行、结果回灌 | 基础 ToolRegistry 已有 | P0/P1 |
| checkpoint | stream + tool call + resume | 未做 | P1 |
| trace | toolCalls、contentBlocks、status | 部分有 | P0/P1 |

## 3. 当前实现状态

已有：

- `backend/app/core/agent/runtime.py`：AgentRuntime MVP。
- `backend/app/core/agent/tools/registry.py`：ToolRegistry MVP。
- `backend/app/core/agent/tools/workflow.py`：workflow tools。
- `backend/app/models/conversation.py`：会话/消息模型。
- `backend/app/repositories/conversation_repository.py`：会话仓储。
- `backend/app/services/copilot_service.py`：工作流级 Copilot 编辑服务。
- `backend/app/core/nodes/agent_handler.py`：Agent 节点接入 AgentRuntime。

当前不足：

- AgentRuntime 还没有真正消费 conversation history。
- AgentRuntime 的工具调用主要依赖配置工具列表，LLM tool calling 不完整。
- CopilotService 仍有规则 planner，且中文字符串需要修复乱码。
- workflow edit tools 还不是 Sim 风格 operation 引擎。
- 缺 workflow lint、变更预览/确认、checkpoint/resume。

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

## 7. 首批 workflow tools

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `list_nodes` | 已有 | 查看当前工作流节点 |
| `validate_workflow` | 已有基础 | 运行基础图校验 |
| `insert_node_before_end` | 已有 MVP | 单节点插入兜底工具 |
| `edit_workflow` | 待做 | Sim 风格 operation 引擎 |
| `preview_workflow_diff` | 待做 | dryRun 预览 |
| `apply_workflow_diff` | 待做 | 用户确认后应用 |

`edit_workflow` 首批 operation：

- `add_node`
- `edit_node`
- `rename_node`
- `delete_node`
- `connect_nodes`
- `disconnect_nodes`
- `update_node_config`
- `validate_workflow`

## 8. 当前排期

1. 修复文档和 Copilot 中文乱码。
2. Copilot 会话上下文闭环。
3. LLM Tool Planner。
4. `edit_workflow` operation 引擎。
5. Workflow Lint 与可用性兜底。
6. 变更预览与确认。
7. SSE / checkpoint / resume。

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
