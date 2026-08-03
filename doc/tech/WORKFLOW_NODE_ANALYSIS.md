# 工作流节点设计分析报告

> 状态：候选能力分析草稿，不是当前实现完成度清单。本文"当前已有节点"仅表示前后端
> catalog/registry 中已有对应类型或配置壳，不等于运行时已完整可用。当前事实以
> [`NODE_ELEMENTS.md`](NODE_ELEMENTS.md)、[`WORKFLOW_EXECUTION_ENGINE.md`](WORKFLOW_EXECUTION_ENGINE.md) 和
> [`CODE_SYNC_BASELINE.md`](../CODE_SYNC_BASELINE.md) 为准。
>
> 2026-07-31 代码复核边界：`parallel`、`human_in_the_loop`、`tts`、`subflow`、
> `file-search`、`weather` 仍使用明确失败的占位处理器；`error` 仍是简化降级处理。
> `tool` 已通过统一 Agent Tool Registry 真实执行，但后台工作流没有个人 Gmail 所需的
> 可信成员 actor，因此不会加载个人 Connection 动作。以下"建议添加"还需先排除与
> `file_parser`、`variable` / `var-agg`、`list`、`json` 等既有能力的语义重复。

## 1. 概述

本文档分析当前项目的工作流节点设计，对比主流工作流引擎（Dify、Sim、n8n、Langflow）的节点类型，提出补充建议。

## 2. 当前已有节点（40+ 个）

### 2.1 触发器类（Trigger）

| 节点类型 | 名称 | 优先级 | 说明 |
|---------|------|-------|------|
| start | 开始 | P0 | 统一工作流入口，支持对话、手动和 API 触发 |
| webhook | Webhook | P0 | HTTP 触发入口 |

### 2.2 AI 能力类（AI）

| 节点类型 | 名称 | 优先级 | 说明 |
|---------|------|-------|------|
| llm | LLM | P0 | 调用大语言模型生成文本 |
| agent | Agent | P0 | 自主规划并调用工具完成任务 |
| classifier | 分类器 | P0 | 根据输入内容进行意图或类别判断 |
| translate | 翻译 | P1 | 使用 LLM 将文本翻译为目标语言 |
| evaluator | 评估器 | P1 | 使用 LLM 对内容按指标进行评分评估 |
| knowledge | 知识库检索 | P0 | 从知识库检索相关文档 |
| tts | 文本转语音 | P2 | 将文本转换为语音音频 |

### 2.3 逻辑控制类（Logic）

| 节点类型 | 名称 | 优先级 | 说明 |
|---------|------|-------|------|
| condition | 条件分支 | P0 | 按 IF_ELSE 结构配置条件并分流执行 |
| loop | 循环 | P0 | 遍历列表逐项处理 |
| iteration | 迭代 | P0 | 循环体内部执行节点 |
| parallel | 并行 | P1 | 多分支并行执行后汇合 |
| error | 错误处理 | P1 | 异常降级处理节点 |
| router | 智能路由 | P1 | 使用 LLM 分析输入，自动选择最佳分支路径 |
| wait | 等待 | P1 | 暂停工作流执行一段时间 |
| human_in_the_loop | 人工审批 | P1 | 暂停工作流等待人工审批后继续 |
| end | 结束 | P0 | 工作流出口，定义最终输出 |

### 2.4 数据处理类（Core）

| 节点类型 | 名称 | 优先级 | 说明 |
|---------|------|-------|------|
| template | 文本处理 | P0 | 模板渲染、文本拼接和格式化 |
| variable | 变量赋值 | P0 | 设置或更新变量值 |
| var_agg | 变量聚合 | P1 | 聚合多个分支输出 |
| param_extract | 参数提取 | P1 | 从文本中提取结构化参数 |
| datetime | 日期时间 | P1 | 获取当前时间，按指定格式和时区输出 |
| calculator | 计算器 | P2 | 计算表达式 |
| json | JSON 处理 | P2 | JSON 解析和转换 |
| list | 列表处理 | P2 | 列表拆分、过滤、聚合 |

### 2.5 工具集成类（Integration）

| 节点类型 | 名称 | 优先级 | 说明 |
|---------|------|-------|------|
| api | HTTP 请求 | P0 | 连接任意外部 API |
| tool | 工具调用 | P1 | 调用注册工具或 MCP 工具 |
| table | 数据表 | P0 | 查询、插入、更新或删除工作区数据表行 |
| file | 文件 | P1 | 文件操作：读取、写入、追加、下载、压缩、解压、分享 |
| file_parser | 文件解析 | P1 | 解析 PDF、DOCX、XLSX、PPTX 等文件，提取文本内容 |
| search | 网络搜索 | P1 | 搜索互联网获取实时信息 |
| weather | 天气查询 | P2 | 查询天气信息 |
| subflow | 子流程 | P2 | 调用另一个工作流 |

### 2.6 通信通知类（Communication）

| 节点类型 | 名称 | 优先级 | 说明 |
|---------|------|-------|------|
| slack | Slack 通知 | P1 | 发送 Slack 消息 |
| gmail | 邮件 | P1 | 发送邮件 |
| wecom | 企业微信 | P1 | 发送企业微信消息 |
| discord | Discord | P2 | 发送 Discord 消息 |
| email | 邮件 | P1 | 兼容邮件节点类型 |

---

## 3. 主流工作流引擎节点对比

### 3.1 Dify 节点（来自 reference-projects/dify）

**已有节点**：
- LLM、Knowledge Retrieval、Agent、Question Classifier、Code、Template Transform、Variable Assigner、Document Extractor、Assigner、Parameter Extractor、HTTP Request、List Operator、Tool、Human Input、If Else、Iteration、Loop、Start

**Dify 特有节点**：
- Document Extractor（文档提取）
- Assigner（变量分配器）
- List Operator（列表操作）
- Template Transform（模板转换）
- Variable Assigner（变量分配器）

### 3.2 Sim 节点（来自 reference-projects/sim）

**Sim 有 300+ 个集成节点**，主要包括：
- AI/ML：OpenAI、Hugging Face、Replicate 等
- 云服务：AWS、GCP、Azure、Vercel、Railway、Supabase 等
- 数据库：PostgreSQL、MySQL、MongoDB、Redis、Elasticsearch、Neo4j、DynamoDB 等
- SaaS：Slack、Discord、Notion、Airtable、Linear、Jira、HubSpot、Salesforce、Stripe 等
- 开发者工具：GitHub、GitLab、Docker、Kubernetes 等
- 社交媒体：Twitter、LinkedIn、Reddit 等
- 文件存储：Google Drive、Dropbox、Box 等
- CRM/ERP：Salesforce、HubSpot、Pipedrive 等
- 支付：Stripe、PayPal 等
- AI 工具：Mem0、Deepgram、ElevenLabs、Cartesia 等
- 工作流工具：n8n、Zapier、Make 等

### 3.3 n8n 节点（来自 Web 搜索）

**核心节点类型**：
- **触发器**：Schedule、Webhook、Manual、Email、Database、App Triggers、File Triggers
- **动作**：HTTP Request、Send Email、Database Operations、File Operations、App Actions、Social Media
- **数据转换**：Set、Function、Item Lists、Code、Merge、SplitInBatches、Aggregate、XML/JSON Convert、Extract、Edit Fields、Filter、Sort、Move Binary Data、Read/Write Binary Files
- **辅助节点**：NoOp、Execute Command

### 3.4 Langflow 节点（来自 Web 搜索）

**核心节点类型**：
- LLMs：OpenAI、Anthropic 等
- Agents：决策型节点
- Tools：特定能力工具
- Memory：会话记忆
- Prompts：提示词模板
- Chains：组件链

---

## 4. 建议添加的节点（按优先级排序）

**重要**：根据 NODE_ELEMENTS.md 策略，**不应该**添加大量新的核心节点类型（如 Gmail、Slack 等具体 SaaS 集成）。这些能力更适合通过 `tool` 节点、`agent.tools` 或 MCP 协议来实现。

### 4.1 P0 优先级：完善现有 stub 节点

| 节点类型 | 名称 | 当前状态 | 说明 |
|---------|------|---------|------|
| parallel | 并行 | 明确失败 stub | 多分支并行执行后汇合 |
| human_in_the_loop | 人工审批 | 明确失败 stub | 暂停工作流等待人工审批后继续 |
| tts | 文本转语音 | 明确失败 stub | 将文本转换为语音音频 |
| subflow | 子流程 | 明确失败 stub | 调用另一个工作流 |
| error | 错误处理 | 简化降级处理 | 异常降级处理节点 |

### 4.2 P0 优先级：增强现有核心节点能力

| 节点 | 当前能力 | 增强建议 |
|------|---------|---------|
| `list` | normalize、length、first、last、join、slice、filter_empty | 增加 map、filter、reduce、sort、unique、group 等 |
| `json` | parse、extract/get、set、stringify | 增加 JSONPath、JSON Schema 验证、合并、差异比较等 |
| `variable` / `var-agg` | 基础变量赋值/聚合 | 增加类型转换、深度合并等 |

### 4.3 P0 优先级：补充真正缺失的核心数据处理节点

（谨慎添加，先评估是否可被现有节点覆盖）

| 节点类型 | 名称 | 类别 | 说明 | 参考来源 |
|---------|------|------|------|---------|
| merge | 合并节点 | logic/core | 合并多个数据源的输出，支持多种合并策略 | n8n |
| extract | 数据提取 | core | 从文本中按正则、JSONPath、XPath 提取数据 | n8n |
| aggregate | 数据聚合 | core | 聚合数据（计数、求和、平均、最大、最小） | n8n |
| edit_fields | 字段编辑 | core | 添加、删除、重命名字段 | n8n |
| filter | 数据过滤 | core | 根据条件过滤数据项 | n8n |
| sort | 数据排序 | core | 对数据进行排序 | n8n |
| xml_json_convert | XML/JSON 转换 | core | XML 和 JSON 格式互转 | n8n |
| move_binary_data | 二进制数据处理 | integration | 处理二进制数据转换 | n8n |
| read_write_binary_files | 二进制文件读写 | integration | 读写二进制文件 | n8n |

### 4.4 P1 优先级：SaaS 集成的正确实现方式

以下能力**不应该**做成新的核心节点类型，而应该通过以下方式实现：

1. **通过 `tool` 节点**：统一工具调用入口
2. **通过 `agent.tools`**：让 Agent 自主选择调用
3. **通过 MCP 协议**：动态工具发现和调用
4. **通过 `skill`**：封装成可复用的工作流技能

包括但不限于：
- IM/邮件：Gmail、Slack、Discord、企业微信、钉钉、飞书
- 文档/表格：Google Sheets、Airtable、Notion
- 开发工具：GitHub、GitLab
- 数据库：PostgreSQL、MySQL、MongoDB、Redis
- 支付：Stripe、PayPal
- AI 服务：Hugging Face、Replicate
- 等等...

---

## 5. 实施路线图（按 NODE_ELEMENTS.md 策略修正）

### 5.1 Phase 1：完善现有 stub 节点（P0）

- `parallel` 并行分支汇合
- `human_in_the_loop` 人工审批
- `tts` 文本转语音
- `subflow` 子流程调用
- `error` 错误处理增强

### 5.2 Phase 2：增强现有节点能力（P0）

- `list` 节点能力增强
- `json` 节点能力增强
- `variable` / `var-agg` 能力增强

### 5.3 Phase 3：补充核心数据处理节点（可选，P0）

评估哪些能力真的需要独立节点，哪些可以被现有节点覆盖：
- `merge` 合并节点（可被 `list` + `code` 覆盖？）
- `extract` 数据提取（可被 `json` + `code` 覆盖？）
- `aggregate` 数据聚合（可被 `list` + `code` 覆盖？）
- `edit_fields` 字段编辑（可被 `variable` + `code` 覆盖？）
- `filter` 数据过滤（可被 `list` 覆盖？）
- `sort` 数据排序（可被 `list` 覆盖？）
- 等等...

### 5.4 Phase 4：工具生态建设（P0-P1）

- 完善 `tool` 节点
- 集成 MCP 协议
- 建设 SaaS Connector 生态
- 完善 Skill 机制

---

## 6. 总结

当前项目已有 **40+ 个节点**，覆盖了基本的工作流需求。根据 NODE_ELEMENTS.md 的策略：

1. **不要**添加大量新的 SaaS 集成节点（Gmail、Slack、Notion 等）
2. **优先**完善现有的 stub 节点（`parallel`、`human_in_the_loop`、`tts` 等）
3. **增强**现有核心节点的能力（`list`、`json`、`variable` 等）
4. **谨慎**添加新的核心节点，先评估是否可被现有节点覆盖
5. **重点**建设工具生态（`tool` 节点、MCP、SaaS Connector、Skill）

通过这种方式，可以保持节点体系的简洁，同时通过工具生态提供强大的外部集成能力。
