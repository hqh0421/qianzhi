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
| 开始节点 | starter | start | Manual Trigger | 已建默认节点 | P0 |
| 结束/输出 | response | end/answer | Respond to Webhook | 已建默认节点 | P0 |
| 条件分支 | condition | IF/ELSE | IF / Switch | 已建默认节点 + 基础配置 | P0 |
| 循环 | loop + iteration | iteration + loop | Split In Batches | 已建默认节点 | P0 |
| 并行执行 | parallel | — | Merge | 已建默认节点 | P1 |
| 子流程 | subflow | — | — | 已建默认节点 | P2 |
| 错误处理 | — | — | Error Trigger | 已建默认节点 | P1 |

### 2. AI/LLM 类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| LLM 调用 | llm | LLM | OpenAI Agent | 已建默认节点 + 基础配置 | P0 |
| Agent | agent | Agent | AI Agent | 已建默认节点 | P0 |
| 分类器 | classifier | Question Classifier | — | 已建默认节点 | P1 |
| 知识库检索 | — | Knowledge Retrieval | Vector Store | 已建默认节点 | P2 |

### 3. 数据处理类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 代码执行 | code | Code | Code | 已建默认节点 + 基础配置 | P0 |
| 文本处理 | text | Template | Edit Fields | 已建默认节点 | P0 |
| 变量赋值 | variable | Variable Assigner | Set | 已建默认节点 | P0 |
| 变量聚合 | — | Variable Aggregator | Merge | 已建默认节点 | P1 |
| 参数提取 | — | Parameter Extractor | — | 已建默认节点 | P1 |
| JSON 处理 | — | — | Code/Edit Fields | 已建默认节点 | P2 |
| 列表处理 | — | List Processor | Split Out/Aggregate | 已建默认节点 | P2 |

### 4. 集成/工具类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| HTTP 请求 | api | HTTP Request | HTTP Request | 已建默认节点 + 基础配置 | P0 |
| Webhook 触发 | webhook | — | Webhook | 已建默认节点 | P0 |
| 工具调用 | tool + tool-input | Tool | — | 已建默认节点 | P1 |
| 计算器 | calculator | — | Code | 已建默认节点 | P2 |
| 天气查询 | weather | — | HTTP Request | 已建默认节点 | P2 |
| 日期时间 | — | — | Code | 已建默认节点 | P1 |
| 文件搜索 | file-search | — | — | 已建默认节点 | P2 |

### 5. 通信/通知类

| 节点 | Sim | Dify | n8n | 千智 | 优先级 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Slack | slack | Tool Plugin | Slack | 已建默认节点 | P1 |
| 邮件 | gmail | Tool Plugin | Gmail | 已建默认节点 | P1 |
| 企业微信 | — | Tool Plugin | — | 已建默认节点 | P1 |
| 飞书 | — | Tool Plugin | — | 需新建 | P1 |
| Discord | — | Tool Plugin | — | 已建默认节点 | P2 |

---

## 二、千智核心节点清单（30 个）

### 第一批：P0 必须实现（12 个）

产品能跑起来的最小集。

当前状态：前端默认节点注册、节点库展示、画布拖拽创建、节点配置表单和 PostgreSQL 持久化已完成；后端 P0 节点真实执行器仍待补齐。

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

## 四、节点数据持久化（参考 Sim，当前已落地）

```sql
-- Sim 参考：workflow_blocks 表存储所有节点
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

千智当前实现采用更贴近 SQLAlchemy Repository 的三表结构：

```text
workflows
workflow_nodes
workflow_edges
```

保存链路：

```text
Zustand workflow store → debounce 保存 → PUT /api/v1/workflows/{id}/state → WorkflowRepository → PostgreSQL
```

已保存内容：节点类型、标题、坐标、启用状态、subBlocks 配置、outputs/data、连线端点和 source/target handle。

---

## 五、集成路线

| 阶段 | 时间 | 节点数 | 内容 |
| :--- | :--- | :--- | :--- |
| 第一批 | 当前 | 12 | starter, end, llm, agent, condition, code, api, webhook, template, variable, loop, iteration |
| 第二批 | +2周 | 10 | classifier, parallel, var-agg, param-extract, error, tool, slack, gmail, wecom, datetime |
| 第三批 | +1月 | 8 | knowledge, subflow, file-search, calculator, weather, list, json, discord |

---

## 六、执行沙箱需求（2026-06-15 新增）

### 沙箱类型

| 沙箱类型 | 适用节点 | 技术方案 | 优先级 |
| :--- | :--- | :--- | :--- |
| **Python 代码沙箱** | code, calculator | Docker 容器 / E2B | P0 |
| **JavaScript 代码沙箱** | code | Docker 容器 / Node.js 沙箱 | P0 |
| **浏览器沙箱** | 新增 browser 节点 | Browserbase + Browser Use | P1 |
| **Java 代码沙箱** | code（扩展） | JVM 沙箱 / Docker | P2 |
| **数据处理沙箱** | 新增 data-processing 节点 | Python + pandas/numpy | P2 |

### 沙箱配置

```yaml
sandbox:
  enabled: true
  provider: docker  # docker | e2b | gvisor
  
  python:
    image: qianzhi/sandbox-python:latest
    timeout: 30
    memory_limit: "512m"
    cpu_limit: "1.0"
    network: false
    
  javascript:
    image: qianzhi/sandbox-node:latest
    timeout: 30
    memory_limit: "256m"
    cpu_limit: "0.5"
    network: false
    
  browser:
    provider: browserbase  # browserbase | local
    api_key: ${BROWSERBASE_API_KEY}
    project_id: ${BROWSERBASE_PROJECT_ID}
    timeout: 60
    stealth: true
    proxies: true
```

### 与 Sim/Dify 对齐

| 功能 | Sim | Dify | 千智（目标） |
| :--- | :--- | :--- | :--- |
| Python 执行 | ✅ E2B | ✅ Docker | ✅ Docker/E2B |
| JavaScript 执行 | ✅ E2B | ✅ Docker | ✅ Docker |
| 浏览器自动化 | ✅ Browser Use（Tool 集成） | ❌ | ✅ Browser Use（Tool 集成） |
| Java 执行 | ❌ | ❌ | ✅（P2） |
| 文件系统 | ✅ 持久化 | ✅ 临时 | ✅ 临时 |
| 网络控制 | ✅ 可配置 | ✅ 禁止 | ✅ 可配置 |
| 资源限制 | ✅ | ✅ | ✅ |

### 当前实现状态（2026-06-20）

| 项目 | 当前状态 | 说明 |
| :--- | :--- | :--- |
| CodeNodeHandler | 已接入 | 后端 code 节点已改为调用 `app.services.code_sandbox`，不再在 FastAPI 主进程直接 `exec`。 |
| Qianzhi sandbox 服务 | 已接入 | v1 采用项目内服务名 `qianzhi-sandbox`，底层复用开源 `langgenius/dify-sandbox:0.2.12`，后端通过 HTTP `/v1/sandbox/run` 调用，不再自写 `docker run` 逻辑。 |
| Python/JavaScript 执行 | 部分完成 | 按 Dify 方式包装 `main(...)` 入口，解析 `<<RESULT>>...<<RESULT>>` 输出。 |
| 本机验证 | 已完成 | `qianzhi-sandbox` 已启动；Python 与 JavaScript 最小代码均已通过 adapter 执行成功。 |
| 输出 schema 校验 | 未完成 | 还未完整迁移 Dify CodeNode 的类型、长度、数字范围和深度校验。 |

---

## 七、Browser Use Tool 实现（2026-06-15）

### 已完成

使用开源 `browser-use` 库（MIT 许可证）实现浏览器自动化工具，作为 Agent 的 Tool 集成。

### 工具列表

| 工具名 | 说明 | 输入参数 |
| :--- | :--- | :--- |
| `browser_use_run_task` | 执行浏览器任务 | task, url, model, maxSteps, headless |
| `browser_use_extract` | 提取网页内容 | url, instruction, model |
| `browser_use_screenshot` | 网页截图 | url, fullPage |

### 依赖

```toml
# pyproject.toml
"browser-use>=0.12.0,<1.0.0"
```

### 安装

```bash
pip install browser-use
playwright install chromium
```
