# Agent 技术实现调研与落地方案

更新时间：2026-06-15

当前实现状态：
- 2026-06-15 已完成 BP-17 工作流级会话/消息持久化 MVP：conversations/messages 模型、Repository、API 和 init.sql。

## 1. 结论

Agent 应该从当前 P1 原型能力上调为 P0 核心能力。

原因很明确：在 Sim 的设计里，Agent 不是普通“智能体页面”，而是工作流里的核心执行节点。它把大模型、工具调用、知识库、记忆、文件、结构化输出、流式输出和运行日志串在一起。我们的“AI 生成工作流”和“自然语言控制工作流”最终都要依赖这个能力，否则 Copilot 只能生成静态节点，不能真正完成复杂任务。

## 2. Sim Agent 调研结论

参考：
- 官方文档：https://docs.sim.ai/agents
- Agent block 文档：https://docs.sim.ai/blocks/agent
- 本地参考代码：
  - `reference-projects/sim/apps/sim/blocks/blocks/agent.ts`
  - `reference-projects/sim/apps/sim/executor/handlers/agent/agent-handler.ts`
  - `reference-projects/sim/apps/sim/executor/handlers/agent/types.ts`
  - `reference-projects/sim/apps/sim/executor/handlers/agent/memory.ts`
  - `reference-projects/sim/apps/sim/executor/handlers/agent/skills-resolver.ts`
  - `reference-projects/sim/apps/sim/executor/handlers/shared/response-format.ts`

Sim 的 Agent block 具备这些关键能力：

| 能力 | Sim 实现方式 | 我们当前状态 | 判断 |
| :--- | :--- | :--- | :--- |
| Agent 作为工作流节点 | `AgentBlock` + `AgentBlockHandler` | 有 `agent` 节点外观和基础 handler | 需要补齐真实执行 |
| 消息数组 | `messages` subBlock，支持 system/user/assistant | 当前主要是 prompt 字符串 | 需要升级 |
| 多模型 Provider | 根据 model 自动选 provider | 模型配置已打通 | 可复用现有 provider |
| 工具调用 | tools 数组，支持 block tool、custom tool、MCP tool | 插件多为模拟 | P0 前置 |
| 工具使用策略 | `auto/force/none` | 未做 | Agent 必须支持 |
| MCP 工具 | cached schema + discovery fallback | 未做 | P1，但架构要预留 |
| Skills | prompt 注入轻量元数据，`load_skill` 按需加载完整内容 | 未做 | P0/P1，适合中文企业场景 |
| Memory | conversation/sliding window/token window | 未做 | P0，和工作流级会话绑定 |
| Response Format | JSON Schema，输出字段可被下游节点引用 | 部分缺失 | P0 |
| 文件输入 | 文件挂到最后一个 user message | 未做 | P1 |
| 流式输出 | 选中输出时可 stream | 未做 | P1 |
| 运行日志 | toolCalls、tokens、model、cost | 部分缺失 | P0 |

## 3. 我们现状

当前已有：
- `backend/app/services/agent_service.py`：静态 Agent 定义 + 单次模型调用。
- `backend/app/api/v1/agent.py`：Agent 列表和运行接口。
- `backend/app/core/nodes/handlers.py`：已有 `AgentNodeHandler`，但继承 LLM 行为，未实现工具调用、记忆、skills。
- `apps/web/components/workspace/agents-module.tsx`：前端 Agent 原型页面。
- 工作流执行器已具备：timeout、retry、idempotency、concurrency、运行记录写入。

主要差距：
- Agent 还不是一等工作流执行单元。
- 没有 AgentRun/AgentStep/ToolCall 的结构化记录。
- 没有工具注册表和统一工具执行器。
- 没有工作流级会话、消息持久化和 memory。
- 没有 response format 输出字段协议。
- 没有让 Copilot 通过 Agent 工具来增量编辑工作流。

## 4. 推荐目标架构

### 4.1 核心模块

```mermaid
flowchart LR
  User[用户输入] --> Workflow[工作流执行器]
  Workflow --> AgentNode[Agent 节点]
  AgentNode --> AgentRuntime[AgentRuntime]
  AgentRuntime --> ModelProvider[模型 Provider]
  AgentRuntime --> ToolRegistry[ToolRegistry]
  ToolRegistry --> BuiltinTools[内置工具]
  ToolRegistry --> WorkflowTools[工作流编辑工具]
  ToolRegistry --> PluginTools[插件工具]
  ToolRegistry --> McpTools[MCP 工具]
  AgentRuntime --> Memory[Conversation Memory]
  AgentRuntime --> Logs[Agent Trace / Tool Calls]
  AgentNode --> Downstream[下游节点引用输出]
```

### 4.2 后端模块建议

| 模块 | 路径建议 | 说明 |
| :--- | :--- | :--- |
| AgentRuntime | `backend/app/core/agent/runtime.py` | Agent 主循环，负责模型调用、工具调用、memory、response format |
| AgentToolRegistry | `backend/app/core/agent/tools/registry.py` | 统一注册工具 schema 和执行器 |
| Builtin workflow tools | `backend/app/core/agent/tools/workflow.py` | add_node/edit_node/delete_node/connect_nodes/list_nodes 等 |
| Agent memory | `backend/app/core/agent/memory.py` | conversation/sliding window/token window |
| Agent schemas | `backend/app/schemas/agent_runtime.py` | message/tool/trace/response format 协议 |
| Agent persistence | `backend/app/models/conversation.py` | conversations/messages/tool_calls/checkpoints |
| Agent node handler | `backend/app/core/nodes/handlers.py` | Agent 节点调用 AgentRuntime |

## 5. 数据模型建议

### 5.1 conversations

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | string | 会话 ID |
| workflow_id | string | 必须绑定工作流 |
| workspace_id | string | 后续多租户 |
| user_id | string | 后续权限 |
| title | string | 会话标题 |
| summary | text/json | 压缩摘要 |
| memory | json | 业务目标、偏好、约束 |
| created_at / updated_at | datetime | 时间 |

### 5.2 conversation_messages

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | string | 消息 ID |
| conversation_id | string | 所属会话 |
| role | string | user/assistant/system/tool |
| content | text/json | 内容 |
| tool_calls | json | 工具调用 |
| workflow_diff | json | 工作流变更建议 |
| created_at | datetime | 时间 |

### 5.3 agent_traces

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | string | trace ID |
| run_id | string | 工作流运行 ID |
| node_id | string | Agent 节点 ID |
| conversation_id | string | 会话 ID |
| model | string | 模型 |
| messages | json | 实际送模消息，注意脱敏 |
| tool_calls | json | 工具调用过程 |
| tokens | json | prompt/completion/total |
| cost | numeric | 成本 |
| status | string | succeeded/failed |
| error | json | 错误结构 |

## 6. AgentRuntime 协议

### 6.1 Agent 输入

```json
{
  "messages": [
    {"role": "system", "content": "你是企业流程编排助手"},
    {"role": "user", "content": "{{start.input}}"}
  ],
  "model": "default",
  "tools": [
    {
      "type": "workflow",
      "name": "add_node",
      "usageControl": "auto",
      "params": {}
    }
  ],
  "memory": {
    "type": "sliding_window_tokens",
    "conversationId": "workflow:{workflowId}:default",
    "maxTokens": 4000
  },
  "responseFormat": {
    "name": "agent_result",
    "schema": {
      "type": "object",
      "properties": {
        "summary": {"type": "string"},
        "actions": {"type": "array"}
      },
      "required": ["summary"]
    }
  }
}
```

### 6.2 Agent 输出

```json
{
  "content": "已为你增加企业微信通知节点，并连接到售后回复后面。",
  "model": "gpt-4o",
  "tokens": {"prompt": 1200, "completion": 300, "total": 1500},
  "toolCalls": [
    {
      "name": "add_node",
      "arguments": {"type": "wecom", "title": "企业微信通知"},
      "result": {"nodeId": "node_wecom_1"}
    }
  ],
  "structured": {
    "summary": "已完成流程修改",
    "actions": ["add_node", "connect_nodes"]
  }
}
```

## 7. 工具体系设计

### 7.1 工具类型

| 类型 | 优先级 | 说明 |
| :--- | :--- | :--- |
| workflow tool | P0 | Copilot/Agent 生成和编辑工作流必须有 |
| node tool | P0 | 调用已有节点能力，例如 HTTP、知识库、代码执行 |
| knowledge tool | P0/P1 | 查询企业知识库 |
| memory tool | P0 | 读写会话记忆 |
| plugin tool | P1 | 企业微信、邮件、CRM 等 |
| MCP tool | P1/P2 | 对标 Sim/n8n，接外部 MCP server |

### 7.2 首批 workflow tools

| 工具 | 说明 |
| :--- | :--- |
| `list_nodes` | 查看当前工作流节点 |
| `add_node` | 新增节点 |
| `update_node_config` | 修改节点配置 |
| `rename_node` | 重命名节点 |
| `delete_node` | 删除节点 |
| `connect_nodes` | 连接两个节点 |
| `disconnect_nodes` | 删除连线 |
| `validate_workflow` | 运行 GraphPlanner 校验 |
| `preview_workflow_diff` | 返回变更预览 |
| `apply_workflow_diff` | 用户确认后应用 |

关键原则：Agent 不应该直接整流覆盖 workflow JSON，而应该通过工具产生可审计的 diff。

## 8. 排期建议

### P0-A：Agent 前置基础，优先级最高

1. **会话隔离与消息持久化**
   - conversations/messages 表
   - 每个 workflow 一个默认 conversation
   - CopilotPanel 按 workflowId 加载消息

2. **ToolRegistry 最小版**
   - 工具 schema 注册
   - 工具权限/参数校验
   - 工具执行结果标准化

3. **Workflow edit tools**
   - add/update/delete/connect/validate
   - diff preview + apply

4. **AgentRuntime MVP**
   - messages 数组
   - model provider 调用
   - tool calling loop
   - max tool iterations
   - tool trace 写入运行记录

### P0-B：Agent 工作流节点可用

1. AgentNodeHandler 接 AgentRuntime。
2. Agent 节点配置面板支持 messages/model/tools/memory/responseFormat。
3. 下游节点可引用 Agent 输出字段。
4. 日志面板展示 Agent toolCalls。

### P0-C：AI 生产工作流升级

1. Copilot 不再只调用 `/generate` 整流生成。
2. 改成 Agent + workflow tools 增量编辑。
3. 每次变更先预览，用户确认后应用。
4. 失败时返回可修复建议和 fallback。

### P1：增强

1. Skills：先注入元数据，再通过 `load_skill` 按需加载完整内容。
2. Sliding window tokens：长对话压缩。
3. 知识库工具：检索企业知识库。
4. MCP 工具：连接外部工具生态。
5. 文件输入和多模态。
6. SSE/流式输出。

## 9. 对现有排期的调整建议

原排序里 Agent 是 P1，但这不适合当前产品定位。建议调整为：

1. **P0：Agent 前置基础**
   - conversations/messages
   - ToolRegistry
   - workflow edit tools
   - response format

2. **P0：AgentRuntime MVP**
   - model + messages + tool loop + trace

3. **P0：Agent 节点接入工作流**
   - AgentNodeHandler
   - 配置面板
   - 日志面板 tool calls

4. **P0：AI 生产工作流升级**
   - Copilot 通过 Agent 调 workflow tools 增量编辑工作流

5. **P0/P1：HTTP/API 节点真实执行和插件真实化**
   - 作为 Agent 工具生态的一部分继续推进

## 10. MVP 验收标准

第一版 Agent 可验收标准：

1. 每个工作流有独立助手会话，切换工作流不会串消息。
2. 用户说“给这个流程加一个企业微信通知节点”，Agent 不整流覆盖，而是调用 `add_node + connect_nodes + validate_workflow`。
3. 前端显示变更预览，用户确认后应用到画布并保存。
4. 运行日志能看到 Agent 的模型调用、工具调用、工具参数、工具结果和最终输出。
5. Agent 节点可作为普通工作流节点执行，并能把结构化字段传给下游。
6. 失败时返回用户可读错误，例如“企业微信节点缺少凭据”，而不是底层异常。

## 11. 技术风险

| 风险 | 处理方式 |
| :--- | :--- |
| 工具调用失控 | max tool iterations、工具白名单、权限校验 |
| 大模型生成错误 diff | validate_workflow + preview + 用户确认 |
| 上下文过长 | sliding window + summary |
| 密钥泄露 | credentialId 引用，prompt/tool trace 脱敏 |
| 节点 schema 不统一 | NodeRegistry schema API 先行 |
| 日志难懂 | Agent trace 专门渲染 tool calls |

## 12. 下一步建议

不要马上做完整 MCP 或插件市场。先做这条最短闭环：

`工作流级会话 -> ToolRegistry -> workflow edit tools -> AgentRuntime MVP -> Copilot 改用 Agent 增量编辑工作流`

这条线完成后，平台的核心差异化能力就出来了：用户用自然语言持续构建和修改工作流，而不是只生成一次静态流程。
