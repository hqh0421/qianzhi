# Agent 技术实现调研与落地方案

更新时间：2026-06-26

## 1. 架构概述

Agent 是 AI 生产工作流的核心运行时，采用**主从进程内多智能体架构**：

```mermaid
flowchart LR
  User["用户"] --> Copilot["Copilot API"]
  Copilot --> Runtime["AgentRuntime"]
  Runtime --> Model["主智能体 LLM"]
  Model -->|"tool_call: workflow"| WorkflowAgent["Workflow 子智能体"]
  Model -->|"tool_call: browser"| BrowserTools["Browser 工具"]
  WorkflowAgent -->|"独立 LLM + 工具循环"| Result["结果回传"]
  Result -->|"继续循环"| Model
```

**设计原则**：
- 主智能体只做意图识别和委派，不直接操作工作流
- 子智能体有独立的 LLM 调用循环和工具集
- 子智能体结果作为 tool result 回传主智能体
- 对齐 Sim 的多智能体架构

## 2. 多智能体架构（已实现 ✅）

### 2.1 核心模块

| 模块 | 文件 | 职责 |
| :--- | :--- | :--- |
| 子智能体框架 | `backend/app/core/agent/subagent.py` | SubAgentDefinition, SubAgentRegistry, run_subagent |
| workflow 子智能体 | `backend/app/core/agent/agents/workflow_agent.py` | 工作流编辑和管理 |
| 子智能体注册 | `backend/app/core/agent/agents/__init__.py` | 注册中心，新增子智能体在此注册 |
| 主智能体运行时 | `backend/app/core/agent/runtime.py` | 检测子智能体工具 → 委派 → 结果回传 |

### 2.2 主智能体工具列表

主智能体**不直接暴露**工作流编辑工具，只看到：

| 工具 | 类型 | 说明 |
| :--- | :--- | :--- |
| `workflow` | 子智能体 | 委派工作流编辑任务给 workflow 子智能体 |
| `browser_use_run_task` | 普通工具 | 浏览器任务执行 |
| `browser_use_extract` | 普通工具 | 页面内容提取 |
| `browser_use_screenshot` | 普通工具 | 浏览器截图 |

workflow 子智能体内部工具（主智能体不可见）：
`get_workflow` + `list_nodes` + `search_nodes` + `get_workflow_run_options` + `get_node_upstream_references` + `get_block_type_metadata` + `edit_workflow`

### 2.3 子智能体执行流程

```
1. 主智能体调用 workflow(task="给售后回复后面加企微通知")
2. runtime.py 检测到子智能体工具 → 调用 run_subagent()
3. 子智能体独立 LLM 循环：
   a. LLM 分析任务 → 调用 get_workflow 了解现状
   b. LLM 决定操作 → 调用 edit_workflow 执行编辑
   c. LLM 确认结果 → 输出总结
4. 结果作为 tool result 回传主智能体
5. 主智能体继续回复用户
```

### 2.4 追踪与日志（已实现 ✅）

每个子智能体执行都有完整追踪：

| 事件 | 日志格式 | 说明 |
| :--- | :--- | :--- |
| `spanStart` | `Sub-agent spanStart: spanId=xxx name=workflow` | 子智能体启动 |
| `modelStep` | `Sub-agent modelStep: step=1/5 toolCalls=[...]` | 每步 LLM 调用 |
| `toolDone` | `Sub-agent toolDone: tool=edit_workflow ok=true durationMs=...` | 工具执行完成 |
| `spanEnd` | `Sub-agent spanEnd: ok=true toolCalls=3 tokens=...` | 子智能体结束 |

**进度事件**（前端可消费）：
- `subagent_started` → `subagent_model_step` → `subagent_tool_started` → `subagent_tool_completed` → `subagent_completed`

**前端渲染**：
- `subagent` kind → 🤖 Bot 图标，紫色背景
- `tool` kind → 🔧 Wrench 图标，蓝色背景

### 2.5 新增子智能体步骤

1. 在 `backend/app/core/agent/agents/` 下新建 `xxx_agent.py`，导出 `DEFINITION`
2. 在 `agents/__init__.py` import 并加入 `register_default_subagents()`
3. 完成

## 3. 工具清单

### 3.1 Workflow Tools（workflow 子智能体内部）

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `edit_workflow` | ✅ | 统一编辑工具，batch operations 模式 |
| `get_workflow` | ✅ | 读取完整工作流快照 |
| `list_nodes` | ✅ | 查看节点和连接 |
| `search_nodes` | ✅ | 按关键词/类型搜索 |
| `get_workflow_run_options` | ✅ | 读取运行入口 |
| `get_node_upstream_references` | ✅ | 查询上游引用 |
| `get_block_type_metadata` | ✅ | 读取节点类型定义 |

### 3.2 Browser Tools（主智能体直接使用）

| 工具 | 状态 | 说明 |
| :--- | :--- | :--- |
| `browser_use_run_task` | ✅ | 浏览器任务执行 |
| `browser_use_extract` | ✅ | 页面内容提取 |
| `browser_use_screenshot` | ✅ | 浏览器截图 |

## 4. 与 Sim 的差距

| 特性 | Sim | 千智 | 状态 |
| :--- | :--- | :--- | :--- |
| 主从多智能体 | 12 个子智能体 | workflow 子智能体已实现 | 🔶 1/12 |
| 工具路由 | 4 种（go/sim/client/subagent） | 2 种（registry/subagent） | 🔶 |
| 子智能体追踪 | OpenTelemetry span | spanId + 日志 + 进度事件 | 🔶 基本对齐 |
| 子智能体流式输出 | subagent_text + subagent_thinking | activity events | 🔶 |
| 工具并行执行 | Promise.allSettled | 串行 | ❌ |
| 凭据管理 | 完整 credential 管理 | 无 | ❌ |
| 文件操作 | 完整 VFS | 无 | ❌ |
| 知识库子智能体 | 已实现 | 有后端能力，缺封装 | 🔶 |
| 浏览器子智能体 | 已实现 | 有工具，非子智能体模式 | 🔶 |
| 搜索子智能体 | 已实现 | 无 | ❌ |
| 部署子智能体 | 已实现 | 无 | ❌ |
| 数据表子智能体 | 已实现 | 无 | ❌ |
| 媒体生成子智能体 | 已实现 | 无 | ❌ |
| 定时任务子智能体 | 已实现 | 无 | ❌ |
| 跨工具协调子智能体 | 已实现 | 无 | ❌ |
| 自定义工具管理子智能体 | 已实现 | 无 | ❌ |

## 5. 当前排期

1. ~~~~ 会话上下文闭环~~ ✅
2. ~~LLM Tool Planner~~ ✅
3. ~~edit_workflow 单工具架构~~ ✅
4. ~~AutoLayout + 自动连线~~ ✅
5. ~~多智能体框架 + workflow 子智能体~~ ✅
6. 子智能体追踪 + 前端渲染 ✅
7. ~~默认模型配置~~ ✅
8. ~~画布全屏 + 浮动节点库~~ ✅
9. knowledge 子智能体封装
10. browser 封装为子智能体
11. Tool 执行上下文（userId + envVars）
12. Tool Trace 持久化
13. SSE 流式 tool call 输出
14. 异步 Run + Checkpoint / Resume

## 6. 关键文件

| 文件 | 职责 |
| :--- | :--- |
| `backend/app/core/agent/subagent.py` | 子智能体框架（定义、注册、执行引擎） |
| `backend/app/core/agent/agents/__init__.py` | 子智能体注册中心 |
| `backend/app/core/agent/agents/workflow_agent.py` | workflow 子智能体定义 |
| `backend/app/core/agent/runtime.py` | 主智能体运行时（子智能体调度） |
| `backend/app/core/agent/copilot_payload.py` | System prompt + 工具 schema 生成 |
| `backend/app/core/agent/tools/registry.py` | 工具注册、schema、执行 |
| `backend/app/core/agent/tools/workflow.py` | 工作流查询/编辑工具 |
| `backend/app/api/v1/workflow_generate_stream.py` | SSE 流式端点（子智能体事件转发） |
| `apps/web/hooks/use-generate-stream.ts` | 前端 SSE 事件处理 |
| `apps/web/components/workspace/copilot-panel.tsx` | 前端 Activity 渲染 |
