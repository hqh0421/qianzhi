# 千智工作流节点元素调研

版本：v0.1  
日期：2026-06-11  
来源：Sim (56 blocks)、Dify (14+ nodes)、n8n (1000+ nodes / 14 核心)

## 调研结论

三个平台的节点可以归纳为 **5 大类 30 个核心节点**。千智按优先级分三批集成。

---

## 一、三平台节点全景对比

### 1. 流程控制类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 开始节点 | starter | start | Manual Trigger | 需新建 | P0 |
| 结束/输出 | response | end/answer | Respond to Webhook | 需新建 | P0 |
| 条件分支 | condition | IF/ELSE | IF / Switch | 已有基础 | P0 |
| 循环 | loop + iteration | iteration + loop | Split In Batches | 需新建 | P1 |
| 并行执行 | parallel | — | Merge | 需新建 | P1 |
| 子流程 | subflow | — | — | 需新建 | P2 |
| 错误处理 | — | — | Error Trigger | 需新建 | P1 |

### 2. AI/LLM 类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| LLM 调用 | llm | LLM | OpenAI Agent | 已有基础 | P0 |
| Agent | agent | Agent | AI Agent | 需新建 | P0 |
| 分类器 | classifier | Question Classifier | — | 需新建 | P1 |
| 知识库检索 | — | Knowledge Retrieval | Vector Store | 需新建 | P2 |

### 3. 数据处理类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 代码执行 | code | Code | Code | 已有基础 | P0 |
| 文本处理 | text | Template | Edit Fields | 需新建 | P0 |
| 变量赋值 | variable | Variable Assigner | Set | 需新建 | P1 |
| 变量聚合 | — | Variable Aggregator | Merge | 需新建 | P1 |
| 参数提取 | — | Parameter Extractor | — | 需新建 | P1 |
| JSON 处理 | — | — | Code/Edit Fields | 需新建 | P1 |
| 列表处理 | — | List Processor | Split Out/Aggregate | 需新建 | P2 |

### 4. 集成/工具类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| HTTP 请求 | api | HTTP Request | HTTP Request | 已有基础 | P0 |
| Webhook 触发 | webhook | — | Webhook | 需新建 | P0 |
| 工具调用 | tool + tool-input | Tool | — | 需新建 | P1 |
| 计算器 | calculator | — | Code | 需新建 | P2 |
| 天气查询 | weather | — | HTTP Request | 需新建 | P2 |
| 日期时间 | — | — | Code | 需新建 | P1 |
| 文件搜索 | file-search | — | — | 需新建 | P2 |

### 5. 通信/通知类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Slack | slack | Tool Plugin | Slack | 需新建 | P1 |
| 邮件 | gmail | Tool Plugin | Gmail | 需新建 | P1 |
| 企业微信 | — | Tool Plugin | — | 需新建 | P1 |
| 飞书 | — | Tool Plugin | — | 需新建 | P1 |
| Discord | — | Tool Plugin | — | 需新建 | P2 |

---

## 二、千智核心节点清单（30 个）

### 第一批：P0 必须实现（12 个）

产品能跑起来的最小集。

| # | 节点类型 | type | 颜色 | 输入 | 输出 | 说明 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **开始** | `starter` | #4CAF50 | — | output | 工作流入口，定义用户输入变量 |
| 2 | **结束** | `end` | #9E9E9E | input | — | 工作流出口，定义输出变量 |
| 3 | **LLM** | `llm` | #6366f1 | input | output, tokens | 调用大语言模型 |
| 4 | **Agent** | `agent` | #8B5CF6 | input | output | 自主推理的 AI Agent |
| 5 | **条件分支** | `condition` | #F59E0B | input | true, false | 条件判断分流 |
| 6 | **代码执行** | `code` | #10B981 | input | output, error | 执行 JS/Python 代码 |
| 7 | **HTTP 请求** | `api` | #EC4899 | input | response, status | 调用外部 API |
| 8 | **Webhook** | `webhook` | #3B82F6 | — | output | HTTP 触发入口 |
| 9 | **文本处理** | `template` | #06B6D4 | input | output | 模板渲染/文本拼接 |
| 10 | **变量赋值** | `variable` | #F97316 | input | output | 设置/更新变量值 |
| 11 | **循环** | `loop` | #A855F7 | input | item, done | 遍历列表逐项处理 |
| 12 | **迭代** | `iteration` | #7C3AED | input | output | 循环体内部执行 |

### 第二批：P1 体验增强（10 个）

提升可用性和灵活性。

| # | 节点类型 | type | 颜色 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| 13 | **分类器** | `classifier` | #14B8A6 | 根据输入内容自动分类路由 |
| 14 | **并行** | `parallel` | #64748B | 多分支并行执行后汇合 |
| 15 | **变量聚合** | `var-agg` | #D97706 | 收集多个分支的输出合并 |
| 16 | **参数提取** | `param-extract` | #0891B2 | 从文本中提取结构化参数 |
| 17 | **错误处理** | `error` | #EF4444 | 捕获上游错误执行降级逻辑 |
| 18 | **工具调用** | `tool` | #7C3AED | 调用注册的工具（搜索/数据库等） |
| 19 | **Slack 通知** | `slack` | #4A154B | 发送 Slack 消息 |
| 20 | **邮件** | `gmail` | #EA4335 | 发送邮件 |
| 21 | **企业微信** | `wecom` #07C160 | 发送企业微信消息 |
| 22 | **日期时间** | `datetime` | #6366F1 | 获取/格式化当前时间 |

### 第三批：P2 扩展能力（8 个）

长期目标。

| # | 节点类型 | type | 颜色 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| 23 | **知识库检索** | `knowledge` | #22C55E | 从向量库检索相关文档 |
| 24 | **子流程** | `subflow` | #64748B | 调用另一个工作流 |
| 25 | **文件搜索** | `file-search` | #A3E635 | 搜索文件库 |
| 26 | **计算器** | `calculator` | #FBBF24 | 数学表达式计算 |
| 27 | **天气查询** | `weather` | #38BDF8 | 查询天气信息 |
| 28 | **列表处理** | `list` | #FB923C | 列表拆分/聚合/过滤 |
| 29 | **JSON 处理** | `json` | #4ADE80 | JSON 解析/转换 |
| 30 | **Discord** | `discord` | #5865F2 | 发送 Discord 消息 |

---

## 三、节点配置参数（subBlocks 设计）

每个节点的配置项参考 Sim 的 subBlocks JSONB 模式。

### starter 节点

```json
{
  "variables": [
    { "id": "query", "type": "paragraph", "label": "用户输入", "required": true }
  ]
}
```

### llm 节点

```json
{
  "model": { "provider": "openai", "name": "gpt-4", "temperature": 0.7, "maxTokens": 2000 },
  "prompt": [
    { "role": "system", "text": "你是..." },
    { "role": "user", "text": "{{query}}" }
  ]
}
```

### condition 节点

```json
{
  "conditions": [
    { "variable": "{{score}}", "operator": ">", "value": "80" }
  ],
  "logicalOperator": "AND"
}
```

### code 节点

```json
{
  "language": "javascript",
  "code": "return { result: input.data.length }"
}
```

### api 节点

```json
{
  "method": "POST",
  "url": "https://api.example.com/data",
  "headers": { "Content-Type": "application/json" },
  "body": "{{prev.output}}"
}
```

### loop 节点

```json
{
  "listVariable": "{{items}}",
  "iterationLimit": 100
}
```

---

## 四、节点数据持久化（参考 Sim）

```sql
-- workflow_blocks 表存储所有节点
CREATE TABLE workflow_blocks (
  id VARCHAR PRIMARY KEY,
  workflow_id VARCHAR REFERENCES workflow(id),
  type VARCHAR NOT NULL,          -- 'llm' | 'condition' | 'code' 等
  name VARCHAR NOT NULL,
  position_x FLOAT,
  position_y FLOAT,
  enabled BOOLEAN DEFAULT true,
  sub_blocks JSONB DEFAULT '{}',  -- 节点配置（核心字段）
  outputs JSONB DEFAULT '{}',
  data JSONB DEFAULT '{}'
);
```

Zustand Store → debounce 300ms → PUT /api/workflows/{id}/state → PostgreSQL JSONB

---

## 五、集成路线

| 阶段 | 时间 | 节点数 | 内容 |
| :--- | :--- | :--- | :--- |
| 第一批 | 当前 | 12 | starter, end, llm, agent, condition, code, api, webhook, template, variable, loop, iteration |
| 第二批 | +2周 | 10 | classifier, parallel, var-agg, param-extract, error, tool, slack, gmail, wecom, datetime |
| 第三批 | +1月 | 8 | knowledge, subflow, file-search, calculator, weather, list, json, discord |
