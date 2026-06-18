# Sim Copilot 对齐方案

更新时间：2026-06-18

## 1. 调研结论

Sim 的多轮工作流生成/编辑不是先做一个独立的“意图识别分类器”，而是采用：

1. 工作流/工作区级会话隔离。
2. 历史消息、当前资源上下文、当前 workflow 状态一起进入 agent。
3. 工具目录以 schema 形式暴露给模型。
4. 模型选择工具并输出 tool call。
5. 服务端统一校验、鉴权、执行工具。
6. 工具结果回灌给 agent，必要时继续下一轮工具调用。
7. 最终把 assistant 消息、toolCalls、workflowDiff、运行状态持久化。

Sim 中存在 `file-intent-store`，但它是文件编辑/续写场景的临时意图缓存，不是工作流生成的通用 intent classifier。工作流生成的核心是 agentic tool calling。

## 2. Sim 关键模块映射

| Sim 模块 | 作用 | 千智当前状态 | 对齐动作 |
| :--- | :--- | :--- | :--- |
| `copilot/chat/post.ts` | 统一聊天入口，解析 workflow/workspace 分支 | 已有 `/copilot/edit` MVP | 补 workflow 级历史消息加载和请求上下文 |
| `copilot/chat/lifecycle.ts` | chat 创建、读取、消息加载 | 已有 conversations/messages MVP | 补按 workflowId 拉取默认会话消息 |
| `copilot/chat/payload.ts` | 构造模型请求、工具 schema、上下文 | 当前还是规则 planner | 改为 LLM tool planner，规则仅兜底 |
| `tools/server/router.ts` | 服务端工具 registry、校验、鉴权、执行 | 已有 ToolRegistry MVP | 补工具 schema、权限、危险操作标记 |
| `workflow/edit-workflow/*` | operation 增量编辑 workflow | 只有 `insert_node_before_end` | 新增 `edit_workflow` operation 引擎 |
| `request/lifecycle/run.ts` | checkpoint loop / resume | 未做 | MVP 先同步多步循环，后续 SSE/resume |
| `request/tools/executor.ts` | tool 执行、结果回灌、状态记录 | 部分完成 | 统一 tool trace / result 协议 |

## 3. 千智目标架构

```mermaid
flowchart LR
  User["用户输入"] --> CopilotAPI["Workflow Copilot API"]
  CopilotAPI --> Conversation["Conversation Memory"]
  CopilotAPI --> AgentRuntime["AgentRuntime"]
  AgentRuntime --> ModelProvider["Model Provider"]
  AgentRuntime --> ToolPlanner["LLM Tool Planner"]
  ToolPlanner --> ToolRegistry["ToolRegistry"]
  ToolRegistry --> WorkflowEdit["edit_workflow"]
  WorkflowEdit --> Validator["Workflow Validator"]
  Validator --> Repository["Workflow Repository"]
  AgentRuntime --> Trace["Tool Trace / Diff"]
  Trace --> Conversation
```

## 4. 功能点拆解

### P0-1：文档和编码修复

目标：保证后续中文文档、中文 prompt、中文错误提示不再乱码。

验收：
- `doc/PROJECT_STATUS.md`、`doc/tech/AGENT_TECH_IMPLEMENTATION.md` 恢复可读中文。
- 后端 Copilot 中文提示和关键词不再乱码。

### P0-2：Copilot 会话上下文闭环

目标：每个 workflow 有独立 Copilot 会话，模型请求可以读取历史消息。

后端任务：
- `ConversationRepository` 增加按 workflowId 获取默认会话和最近消息。
- `CopilotService` 构造 AgentRuntime messages 时注入最近 N 条 user/assistant 消息。
- 保存 toolCalls/workflowDiff 到 assistant message。

前端任务：
- 进入工作流时加载后端历史消息。
- 切换 workflow 时隔离 conversationId 和 messages。

### P0-3：LLM Tool Planner

目标：参考 Sim，不再只靠关键词规则判断用户意图。

后端任务：
- 将 ToolRegistry 的工具 schema 注入 AgentRuntime prompt。
- 让模型输出标准 `toolCalls` JSON。
- 规则 planner 仅作为模型不可用或输出非法时的 fallback。
- 每次工具调用后可继续下一步，直到 maxSteps 或无工具调用。

验收：
- 用户说“把售后回复后面加一个企微通知，再把结果写入客户表”，模型至少能规划多个 toolCalls。
- 模型不可用时仍能通过规则 fallback 做单节点新增。

### P0-4：Sim 风格 `edit_workflow` 工具

目标：从单个 `insert_node_before_end` 升级为 operation 引擎。

首批 operation：
- `add_node`
- `edit_node`
- `rename_node`
- `delete_node`
- `connect_nodes`
- `disconnect_nodes`
- `update_node_config`
- `validate_workflow`

执行规则：
- 不允许整流覆盖 workflow JSON。
- 每个 operation 返回可审计 diff。
- 保存前必须 validate。
- 失败返回结构化错误，不直接暴露底层异常。

### P0-5：Workflow Lint 与可用性兜底

目标：AI 生成/编辑后的工作流尽量可运行。

校验项：
- 至少一个开始节点。
- 至少一个结束节点。
- 无孤立主流程节点。
- 无重复节点 ID。
- 无无效边。
- 无环路。
- 节点类型必须有 handler。
- 必填配置缺失要提示用户。

兜底策略：
- 可自动修复的直接修复，如补默认位置、补默认 title、移除无效边。
- 不可自动修复的返回用户可读错误和建议。

### P0-6：变更预览与确认

目标：危险操作先预览，用户确认后应用。

范围：
- 删除节点。
- 删除边。
- 覆盖关键配置。
- 批量新增/删除。

MVP：
- 后端支持 `apply=false` 返回 dryRun diff。
- 前端展示“建议变更”卡片。
- 用户确认后再次调用 apply。

### P1：SSE / checkpoint / resume

目标：对齐 Sim 的长流程体验。

MVP 后再做：
- SSE 输出文本、tool call、tool result、complete/error。
- run/checkpoint 表。
- 中断后 resume。
- 工具执行中取消。

## 5. 当前优先级

1. P0-1 文档和编码修复。
2. P0-2 Copilot 会话上下文闭环。
3. P0-3 LLM Tool Planner。
4. P0-4 `edit_workflow` operation 引擎。
5. P0-5 Workflow Lint 与可用性兜底。
6. P0-6 变更预览与确认。
7. P1 SSE / checkpoint / resume。

## 6. 本阶段不做

- 不直接迁移 Sim 的 Go 后端。
- 不直接整流覆盖 workflow JSON。
- 不先做完整 MCP 市场。
- 不先做复杂多用户权限。
- 不先做完整 SSE/checkpoint，除非同步多步循环已经稳定。
