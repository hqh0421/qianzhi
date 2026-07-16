# 插件与集成架构

更新时间：2026-07-16（按动态工具、SkillHub/GitHub、供应链字段与 MCP 工具子集代码复核）

## 1. 概述

千智插件与集成系统提供统一的扩展能力接入框架，支持三种动态工具类型（HTTP、MCP、Skill）以及工作区级别的 MCP 服务器和 Skill 管理。

核心能力：
- 动态工具注册与执行（HTTP / MCP / Skill 三类）
- 工作区 MCP 服务器管理（CRUD + 自动发现）
- 工作区 MCP 工具管理（CRUD + 自动发现）
- 工作区 Skill 管理（CRUD）
- SkillHub、GitHub 与直接 URL 安装及来源同步
- 标准 Agent Skill 包校验（`SKILL.md` + 可选资源）
- MCP JSON-RPC 2.0 工具子集（2025-06-18，HTTP + stdio 双传输）
- Skill 参数替换 + YAML frontmatter 解析
- Agent 工具发现（`search_tools` / `load_tool_detail`）
- 工具延迟加载（deferred tools）
- Agent Tool Registry 统一执行协议

## 2. 架构

```text
前端集成插件中心 (integrations-hub.tsx)
  → /api/v1/agents/registry/* (API 路由)
  → /api/v1/agents/registry/mcp/discover (MCP 自动发现)
  → WorkspaceMcpService / WorkspaceSkillService
  → WorkspaceMcpServer / WorkspaceMcpTool / WorkspaceSkill (ORM)

Agent 工具调用
  → AgentRuntime tool calling
  → AgentToolRegistry
  → DynamicToolService.build_tool_definition()
  → HTTP Executor / MCP Executor (协议模式 + 直连模式) / Skill Executor

MCP 协议栈
  → McpClient (JSON-RPC 2.0)
  → HttpMcpTransport (HTTP/SSE) / StdioMcpTransport (子进程)
  → initialize → tools/list → tools/call → ping

Skill 处理
  → WorkspaceSkillImportService (SkillHub / GitHub / URL)
  → parse_skill_package (包安全校验 + 标准化)
  → parse_frontmatter (YAML 解析)
  → extract_skill_params (参数提取)
  → apply_skill_params ({{param}} 替换)
  → load_user_skill(resource_path) (文本资源二次按需加载)

工具发现
  → search_tools / load_tool_detail (Agent 工具)
  → DynamicToolRegistryProvider
  → tool_catalog.py (exposed tool catalog)
```

## 3. 数据模型

### DynamicTool (`dynamic_tools` 表)

用户自定义的动态工具，支持 HTTP/MCP/Skill 三种执行方式。

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(64) | 主键 |
| `workspace_id` | String(64) | 工作区 ID |
| `name` | String(128) | 工具名称（唯一） |
| `title` | String(200) | 展示标题 |
| `description` | Text | 工具描述 |
| `category` | String(64) | 分类，默认 `integration` |
| `service` | String(64) | 服务标识，默认 `dynamic` |
| `tool_type` | String(32) | 工具类型：`http` / `mcp` / `skill` |
| `input_schema` | JSONB | 输入参数 JSON Schema |
| `config` | JSONB | 工具配置（URL、方法、headers 等） |
| `auth_config` | JSONB | 认证配置（OAuth、API Key 等） |
| `enabled` | Boolean | 是否启用 |
| `exposed` | Boolean | 是否对外暴露 |

### WorkspaceMcpServer (`workspace_mcp_servers` 表)

工作区级别的 MCP 服务器配置。

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(64) | 主键 |
| `workspace_id` | String(64) | 工作区 ID |
| `name` | String(128) | 服务器名称（唯一） |
| `description` | Text | 描述 |
| `endpoint` | String(1000) | MCP 服务器端点 URL |
| `headers` | JSONB | 请求头（认证 token 等） |
| `enabled` | Boolean | 是否启用 |

唯一约束：`(workspace_id, name)`

### WorkspaceMcpTool (`workspace_mcp_tools` 表)

MCP 服务器暴露的工具定义。

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(64) | 主键 |
| `server_id` | String(64) | 外键 → `workspace_mcp_servers.id`（级联删除） |
| `workspace_id` | String(64) | 工作区 ID |
| `name` | String(128) | 工具名称（唯一） |
| `title` | String(200) | 展示标题 |
| `description` | Text | 工具描述 |
| `tool_name` | String(128) | MCP 工具原始名称 |
| `input_schema` | JSONB | 输入参数 JSON Schema |
| `config` | JSONB | 工具配置 |
| `enabled` | Boolean | 是否启用 |
| `exposed` | Boolean | 是否对外暴露 |

唯一约束：`(server_id, name)`

### WorkspaceSkill (`workspace_skills` 表)

工作区级别的 Skill 定义。

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(64) | 主键 |
| `workspace_id` | String(64) | 工作区 ID |
| `name` | String(128) | Skill 名称（唯一） |
| `description` | String(500) | 描述 |
| `content` | Text | Skill 内容（prompt/指令） |
| `source_type` | String(32) | `manual` / `skillhub` / `github` / `url` |
| `source_url` | String(2000) | Registry 或原始来源 URL |
| `source_ref` | String(255) | 版本、标签或 Git ref |
| `source_path` | String(1000) | 包内 `SKILL.md` 路径 |
| `version` | String(64) | Skill 声明或解析版本 |
| `content_hash` | String(64) | 原始 Markdown/包 SHA-256 |
| `package_manifest` | JSONB | 入口、文件、资源、验证警告和来源清单 |
| `package_files` | JSONB | 可按需加载的 UTF-8 文本资源；不保存可执行二进制 |
| `trust_status` | String(32) | 当前外部来源固定为 `unverified` |
| `enabled` | Boolean | 是否启用 |

唯一约束：`(workspace_id, name)`

## 4. 动态工具体系

`backend/app/core/agent/dynamic_tools/`

### 服务层 (DynamicToolService)

`service.py` — 管理动态工具的 CRUD 和 AgentToolDefinition 构建：

| 方法 | 说明 |
| :--- | :--- |
| `list_tools()` | 列出工具（按工作区过滤） |
| `save_tool()` | 创建或更新工具 |
| `delete_tool()` | 按名称删除工具 |
| `build_tool_definition()` | 将 DB 记录转换为 `AgentToolDefinition` |

### 执行器

`executors/` — 三种工具类型的执行器：

| 执行器 | 文件 | 说明 |
| :--- | :--- | :--- |
| `execute_http_tool` | `http_executor.py` | 执行 HTTP 请求（REST API 调用） |
| `execute_mcp_tool` | `mcp_executor.py` | 执行 MCP 协议工具调用 |
| `execute_skill_tool` | `skill_executor.py` | 执行 Skill（prompt/指令） |
| `execute_unsupported_tool` | `unsupported_executor.py` | 不支持的工具类型，返回错误 |

### MCP 客户端 (JSON-RPC 2.0)

`backend/app/core/agent/mcp_client.py` — 完整的 MCP 协议客户端。

**协议支持**：
- JSON-RPC 2.0 请求/响应格式
- `initialize` 握手（协商协议版本和能力）
- `tools/list` 工具发现
- `tools/call` 工具调用
- `ping` 心跳检测
- `notifications/initialized` 通知

**传输方式**：

| 传输 | 类 | 说明 |
| :--- | :--- | :--- |
| HTTP (Streamable HTTP) | `HttpMcpTransport` | HTTP POST 请求，支持 SSE 响应解析、`Mcp-Session-Id` 会话管理 |
| stdio | `StdioMcpTransport` | 子进程 stdin/stdout 通信，兼容 npm/npx/uvx/py 等启动方式 |

**自动发现**：
- `discover_mcp_tools()` — 连接 MCP 服务器 → initialize → tools/list → 返回工具列表
- `POST /api/v1/agents/registry/mcp/discover` — API 端点，支持 endpoint 和 command 两种模式

**MCP Executor 双模式**：
- **协议模式**（默认）：使用 JSON-RPC 2.0 客户端，支持 HTTP 和 stdio
- **直连模式**（legacy）：兼容旧版 HTTP POST 配置

### Skill 增强

`backend/app/core/agent/dynamic_tools/executors/skill_executor.py` — 增强的 Skill 执行器。

**YAML Frontmatter 解析**：
- `parse_frontmatter(text)` — 解析 `---\n...\n---\n` 格式的 YAML 头
- 支持 `name`、`description`、`version`、`allowed-tools` 等元数据字段
- 兼容 Claude Code、Cursor Rules、GitHub Copilot 等开源 skill 格式

**参数替换**：
- `extract_skill_params(text)` — 提取 `{{paramName}}` 占位符
- `apply_skill_params(text, params)` — 替换占位符为实际值
- 支持嵌套访问：`{{payload.field}}`
- 未提供的参数保留原样（不报错）
- `load_user_skill` 工具支持 `params` 参数

### Schema 构建

`schema_builder.py` — 将 JSON Schema 转换为 Pydantic 模型：
- `build_input_model(name, schema)` — 动态创建 Pydantic 输入模型
- 用于 Agent 工具调用时的参数校验

### 注册提供者

`registry_provider.py` — 从数据库加载动态工具并注册到 Agent Tool Registry：
- 从 `DynamicToolService` 获取启用的工具
- 构建 `AgentToolDefinition` 并注册
- 支持按工作区过滤

## 5. 工具发现系统

`backend/app/core/agent/tools/discovery.py`

两个核心 Agent 工具：

| 工具 | 说明 |
| :--- | :--- |
| `search_tools` | 搜索可用工具（按关键词、分类、服务过滤） |
| `load_tool_detail` | 加载指定工具的完整参数 schema |

### 延迟加载策略

- 非延迟工具（upfront tools）：在 Agent 启动时直接发送给 LLM
- 延迟工具（deferred tools）：不占用 context window，Agent 需要时通过 `search_tools` / `load_tool_detail` 动态加载
- `is_deferred_for_main_agent()` 判断规则：动态工具、MCP 工具、Skill 工具、`load_user_skill` 均为延迟加载

### 默认 upfront 工具

当前共享默认超级智能体 profile 的 upfront 工具：
- `workflow` — 工作流子智能体
- `knowledge` — 知识库子智能体
- `web_search` — 联网搜索
- `search_tools` — 工具搜索
- `load_tool_detail` — 加载工具详情

## 6. 工具目录

`backend/app/core/agent/tool_catalog.py`

标准化工具目录，供 API、Runtime 和 Copilot 使用：

- `build_exposed_tool_catalog()` — 构建完整工具目录
- `build_tool_schema()` — 构建单个工具 schema
- `strip_tool_input_schema()` — 清理工具 schema（移除内部字段）
- `is_deferred_for_main_agent()` — 判断是否延迟加载

## 7. Agent Tool Registry

`backend/app/core/agent/tools/registry.py`

统一的工具注册和执行协议：

- `AgentToolDefinition` — 工具定义（name、title、description、category、input_model、executor、metadata）
- `AgentToolRegistry` — 注册/查找/列表/过滤/执行
- `AgentToolExecutionResult` — 执行结果（ok、summary、data、errors）
- `_strip_unknown_fields()` — 防御性字段清理（处理 LLM 额外字段）
- `create_default_agent_tool_registry()` — 创建默认注册表

## 8. API 路由

`backend/app/api/v1/agent_registry.py` (`/api/v1/agents/registry`)

### Skills

| 端点 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/skills` | GET | 列出工作区 Skills |
| `/skills` | POST | 创建/更新 Skill |
| `/skills/import` | POST | 从 SkillHub、GitHub 或 URL 安装 Skill |
| `/skills/{skill_id}/sync` | POST | 使用已保存来源重新同步 Skill |
| `/skills/{skill_id}` | DELETE | 删除 Skill |

### MCP Servers

| 端点 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/mcp/servers` | GET | 列出工作区 MCP 服务器 |
| `/mcp/servers` | POST | 创建/更新 MCP 服务器 |
| `/mcp/servers/{server_id}` | DELETE | 删除 MCP 服务器 |

### MCP Tools

| 端点 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/mcp/tools` | GET | 列出工作区 MCP 工具 |
| `/mcp/tools` | POST | 创建/更新 MCP 工具 |
| `/mcp/tools/{tool_id}` | DELETE | 删除 MCP 工具 |
| `/mcp/discover` | POST | 经工作区编辑权限校验后连接服务器并发现工具 |

## 9. 前端集成插件中心

`apps/web/app/page.tsx` 中的 `integrations-hub.tsx` 组件：
- Overview Tab — 概览页面
- Skills Tab — 工作区 Skill 管理
- MCP Tab — MCP 服务器和工具管理
- 复用 `agent-registry.ts` API 客户端

## 10. Skill 安装与加载链路

### 10.1 来源适配

`WorkspaceSkillImportService` 当前支持：

- `skillhub`：兼容 SkillHub `/api/v1/skills/{namespace}/{slug}/versions/{version}/download` 和 `/tags/{tag}/download`。
- `github`：把 GitHub `blob` 转换为 raw `SKILL.md`；把 `tree` 转换为 codeload ZIP 并按目录选择 Skill。
- `url`：直接下载 UTF-8 `SKILL.md`、ZIP 或 `.skill` 包。

安装来源写入 `package_manifest.source`，同步时重建同一来源请求。认证 token 只用于当次下载，不持久化；私有 Registry 后续应改为 Credential 引用。

### 10.2 包选择与规范化

1. 检查下载体积和响应状态。
2. ZIP 包检查文件数量、总解压大小、重复路径和 zip-slip。
3. 使用显式 `source_path` 选择对应 Skill；未指定时选择最浅层 `SKILL.md`。
4. 安全解析 YAML frontmatter，优先读取 `name`、`description`、`version`。
5. `SKILL.md` 原文写入 `content`，SHA-256 写入 `content_hash`。
6. UTF-8 文本资源写入 `package_files`；二进制和超限资源只进入 `package_manifest` 清单。
7. Agent 首次调用只返回 `SKILL.md` 正文与资源路径；指定 `resource_path` 后才返回某个文本资源。

### 10.3 渐进式披露

Skill 列表只进入名称和描述。`load_user_skill` 是二级加载入口：

```text
Skill catalog metadata
  → load_user_skill(skill_name)
  → SKILL.md full instructions + resource list
  → load_user_skill(skill_name, resource_path)
  → one UTF-8 resource
```

脚本文件当前可以作为文本供 Agent 阅读，但不会由 Skill 运行时自动执行。

## 11. MCP 兼容与安全边界

### 11.1 当前协议面

- 协议首选版本：`2025-06-18`，服务端可在 initialize 响应中协商版本。
- Server 能力：`initialize`、分页 `tools/list`、`tools/call`、`ping`。
- Tool 元数据：`title`、`description`、`inputSchema`、`outputSchema`、`annotations`。
- Tool 结果：`content`、`structuredContent`、`isError`。
- 传输：Streamable HTTP 基础 POST/SSE 响应和 stdio。

尚未实现：Resources、Prompts、OAuth 自动发现、Sampling、Elicitation、Tasks、GET SSE 恢复、工具级审批和完整重试策略。因此技术文档统一称“完整 MCP 的工具子集”，不称完整 MCP Host。

### 11.2 出站网络策略

`validate_outbound_url` 在安装 Skill、保存 MCP Server 和临时发现 MCP 前执行：

- 公网默认仅 HTTPS。
- 拒绝 URL 内联用户名/密码。
- 默认拒绝 localhost、私网、链路本地和保留 IP。
- DNS 解析结果出现非公网地址即拒绝。
- Skill 下载关闭自动重定向，每一跳重复校验，最多 3 跳。

DNS 校验不能单独消除 rebinding/TOCTOU；生产环境还应通过 egress proxy、容器网络策略和云元数据防火墙做纵深防御。

### 11.3 stdio 策略

stdio MCP 会启动本地子进程，等价于代码执行能力。API 已要求工作区编辑权限，并在 `MCP_STDIO_ENABLED=false` 时拒绝。即使部署者开启，生产版仍需补充命令 allowlist、固定包版本、沙箱、目录授权、网络权限和用户确认。

## 12. 配置项

| 环境变量 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `INTEGRATION_ALLOW_PRIVATE_NETWORK` | `false` | 是否允许私有/HTTP Registry 与 MCP；只允许部署者设置 |
| `SKILL_IMPORT_MAX_BYTES` | `20971520` | 单次远程 Skill 下载上限 |
| `MCP_STDIO_ENABLED` | `false` | 是否允许 API 触发服务端 stdio MCP |

## 13. 相关文件

- `backend/app/models/dynamic_tool.py` — 动态工具 ORM
- `backend/app/models/workspace_mcp.py` — MCP 服务器/工具 ORM
- `backend/app/models/workspace_skill.py` — 工作区 Skill ORM
- `backend/app/libs/outbound_url.py` — 远程集成 URL 与私网策略校验
- `backend/app/services/workspace_skill_import_service.py` — SkillHub/GitHub/URL 下载和包校验
- `backend/app/core/agent/mcp_client.py` — MCP JSON-RPC 2.0 客户端（新增）
- `backend/app/core/agent/dynamic_tools/service.py` — 动态工具服务
- `backend/app/core/agent/dynamic_tools/schema_builder.py` — Schema 构建
- `backend/app/core/agent/dynamic_tools/registry_provider.py` — 注册提供者
- `backend/app/core/agent/dynamic_tools/executors/` — 执行器（HTTP/MCP/Skill）
- `backend/app/api/v1/agent_registry.py` — Agent Registry API（含 MCP 发现端点）
- `backend/app/services/workspace_mcp_service.py` — MCP 服务
- `backend/app/services/workspace_skill_service.py` — Skill 服务（含参数替换）
- `backend/app/repositories/workspace_mcp_repository.py` — MCP 数据访问
- `backend/app/repositories/workspace_skill_repository.py` — Skill 数据访问
- `backend/app/repositories/dynamic_tool_repository.py` — 动态工具数据访问
- `backend/app/schemas/agent_registry.py` — Pydantic 模式
- `tests/test_mcp_client.py` — MCP 客户端单元测试（17 个测试）
- `tests/test_skill_executor.py` — Skill 执行器单元测试（32 个测试）
- `tests/test_skill_import_service.py` — Skill 来源构建、包安全与 URL 策略测试
- `tests/test_mcp_e2e.py` — MCP 端到端测试（含真实服务器测试）
- `backend/app/core/agent/tools/registry.py` — Agent 工具注册表
- `backend/app/core/agent/tools/discovery.py` — 工具发现
- `backend/app/core/agent/tool_catalog.py` — 工具目录
- `backend/app/api/v1/agent_registry.py` — Agent Registry API
- `backend/app/services/workspace_mcp_service.py` — MCP 服务
- `backend/app/services/workspace_skill_service.py` — Skill 服务
- `backend/app/repositories/workspace_mcp_repository.py` — MCP 数据访问
- `backend/app/repositories/workspace_skill_repository.py` — Skill 数据访问
- `backend/app/repositories/dynamic_tool_repository.py` — 动态工具数据访问
- `backend/app/schemas/agent_registry.py` — Pydantic 模式
