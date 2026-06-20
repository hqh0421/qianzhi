# Sim Copilot 对齐方案

更新时间：2026-06-20

## 1. 调研结论

Sim 的多轮工作流生成/编辑不是先做一个独立的"意图识别分类器"，而是采用：

1. 工作流/工作区级会话隔离。
2. 历史消息、当前资源上下文、当前 workflow 状态一起进入 agent。
3. 工具目录以 schema 形式暴露给模型。
4. 模型选择工具并输出 tool call。
5. 服务端统一校验、鉴权、执行工具。
6. 工具结果回灌给 agent，必要时继续下一轮工具调用。
7. 最终把 assistant 消息、toolCalls、workflowDiff、运行状态持久化。

## 2. 已完成项 (2026-06-20)

| 功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| P0-3 LLM Tool Planner | **已完成** | AgentRuntime 支持 OpenAI function calling，LLM 自主决定工具调用 |
| P0-4 edit_workflow 引擎 | **已完成** | add/edit/delete/connect/disconnect 等增量操作 |
| P0-2 会话上下文 | **已完成** | 每个 workflow 独立会话，历史消息注入 agent |
| 节点配置 Schema | **已完成** | System prompt 包含完整节点 config 字段说明 |
| /generate 统一路径 | **已完成** | 初始生成也走 tool calling（创建空白 + tool calling 填充） |
| JSON 解析问题 | **已修复** | `_parse_llm_json` 已删除，不再需要（LLM 输出 tool_calls） |
| Tool Schema 自动生成 | **已完成** | `_build_openai_tools()` 从 ToolRegistry 自动生成 OpenAI tools 参数 |

## 3. 与 Sim 的差距分析

### 3.1 工具覆盖度

| 类别 | Sim 工具 | 千智当前 | 差距 |
| :--- | :--- | :--- | :--- |
| **工作流编辑** | edit_workflow (add/edit/delete/connect/subflow) | add/edit/delete/connect/disconnect + 12 个工具 | 基本对齐 |
| **文件管理** | create/edit/delete/rename/move file + folders | 无 | **缺失** |
| **知识库** | knowledge_base (search/create/update) | knowledge 节点（仅查询） | **缺失** |
| **媒体生成** | generate_image/audio/video, ffmpeg | 无 | **缺失** |
| **搜索** | search_online, search_documentation | 无 | **缺失** |
| **部署** | deploy (deploy/rollback/status) | 无 | **缺失** |
| **表格** | user_table (create/update/delete rows) | 无 | **缺失** |
| **凭据** | get_credentials, manage_credential | 无 | **缺失** |
| **MCP 工具** | manage_mcp_tool (注册/调用外部工具) | 无 | **缺失** |
| **自定义工具** | manage_custom_tool | 无 | **缺失** |
| **环境变量** | set_environment_variables | 无 | **缺失** |
| **块元数据** | get_blocks_metadata, get_trigger_blocks | 无 | **缺失** |

**结论**：工作流编辑核心工具已对齐，但 Sim 的工具生态（文件/知识库/媒体/搜索/部署）远超千智。

### 3.2 架构差异

| 特性 | Sim | 千智 | 差距 |
| :--- | :--- | :--- | :--- |
| **Tool Schema 来源** | 自动生成（从 node catalog + tool catalog） | System prompt 静态文本 | **差距大** — 应从 catalog 自动生成 |
| **Tool 执行上下文** | userId + workspaceId + workflowId + chatId + envVars | workflowId | **缺失** — 缺用户/环境上下文 |
| **Tool Trace** | 完整 trace collector（span、duration、token usage） | toolCalls 列表 | **差距大** — 缺 trace 体系 |
| **Tool 结果格式** | 结构化（status + data + metadata） | AgentToolExecutionResult（ok + output + errors） | 基本对齐 |
| **Tool 危险操作标记** | destructive/promptBeforeExecute 标记 | 无 | **缺失** |
| **Tool 超时/取消** | abortSignal + timeout | 无 | **缺失** |
| **Tool 并发执行** | 部分工具可并行 | 串行执行 | **缺失** |

### 3.3 运行时差异

| 特性 | Sim | 千智 | 差距 |
| :--- | :--- | :--- | :--- |
| **异步 Run** | async run lifecycle + checkpoint + resume | 同步多步循环 | **缺失** — 长流程会超时 |
| **SSE 流式输出** | text + tool_call + tool_result + complete 全程流式 | workflow + chunk + done | **差距大** — 缺 tool_call 实时流 |
| **会话持久化** | 消息 + toolCalls + workflowDiff + runStatus 全持久化 | messages 持久化 | **部分** — 缺 toolCalls/workflowDiff 持久化 |
| **运行中断/恢复** | abort + resume（最多 3 次） | 无 | **缺失** |
| **Billing 集成** | 工具调用计费限制 | 无（不需要） | 不需要 |

### 3.4 Prompt 差异

| 特性 | Sim | 千智 | 差距 |
| :--- | :--- | :--- | :--- |
| **System Prompt** | 动态生成（含 workflow 状态、工具描述、环境变量） | 静态文本 + 节点配置 | **差距大** — 缺动态上下文 |
| **Workflow 上下文** | 完整 workflow JSON 注入 messages | 仅注入 list_nodes 结果 | **差距大** |
| **历史消息** | 最近 N 条 user/assistant/tool 消息 | 最近 10 条 user/assistant | **部分** — 缺 tool 消息 |
| **Tool 描述生成** | getCopilotToolDescription() 动态生成 | 静态 description | **差距** |

## 4. 下一步优先级

### P1：Tool Schema 自动生成（高优先级）

从 node catalog 自动生成 tools JSON Schema，替代静态 system prompt 文本。

任务：
- 改造 `_build_openai_tools()` 从 `NodeCatalog` 读取字段定义
- 每种节点类型生成 `add_node_<type>` 工具（含精确的 config 参数 schema）
- 删除 system prompt 中的静态节点配置文本

### P2：Tool 执行上下文（高优先级）

任务：
- AgentRuntime 传递 userId + workflowId + envVars
- 工具可访问环境变量（如 API key）
- 工具结果包含更丰富的 metadata

### P3：Tool Trace 体系（中优先级）

任务：
- 每次 tool call 记录 trace（name, duration, token usage, input, output）
- 保存到 ConversationMessage.toolCalls
- 前端展示 tool call timeline

### P4：SSE 流式 tool call 输出（中优先级）

任务：
- /copilot/edit 改为 SSE 流式
- 实时推送 text_chunk / tool_call_start / tool_call_result / complete
- 前端展示实时执行过程

### P5：异步 Run + Checkpoint（低优先级）

任务：
- AgentRuntime 支持异步执行（后台任务）
- checkpoint 表保存每步状态
- 支持中断后 resume

### P6：工具生态扩展（低优先级）

按需添加：
- 文件管理工具
- 知识库工具
- 搜索工具
- MCP 工具注册
- 自定义工具

## 5. 本阶段不做

- 不直接迁移 Sim 的 Go 后端。
- 不先做完整 MCP 市场。
- 不先做复杂多用户权限。
- 不先做异步 run/checkpoint（等同步循环稳定后）。
