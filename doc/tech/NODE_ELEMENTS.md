# 千智工作流节点体系梳理

版本：v0.2  
日期：2026-06-23  
对照来源：

- `reference-projects/sim/apps/sim/blocks/registry.ts`
- `reference-projects/sim/apps/sim/blocks/types.ts`
- `reference-projects/sim/packages/workflow-types/src/blocks.ts`
- `reference-projects/dify/web/app/components/workflow/types.ts`
- `apps/web/blocks/registry.ts`
- `apps/web/lib/plugins.ts`

## 一、这次梳理的目标

这份文档不再把“当前前端已经注册过的所有节点”直接当成产品节点规划，而是把三个层面分开：

1. `Sim / Dify` 现有代码里，真实有哪些节点形态。
2. 千智现阶段为了覆盖大部分通用业务流程，最应该先稳定哪一组节点。
3. 哪些能力不应该继续内建成核心节点，而应该转成插件化扩展。

核心原则：

- 触发器要独立成一层，不再混在普通节点里理解。
- 核心节点控制在“能覆盖大部分通用场景”的规模，不追求一开始做大而全。
- 外部系统、通知、垂直工具优先走插件化，而不是继续往核心节点注册表里堆。
- 前端节点库、Copilot 节点目录、后端 NodeRegistry、运行时 handler，后续都应围绕同一份节点定义收敛。

---

## 二、Sim 与 Dify 的节点体系差异

### 1. Sim 的特点

Sim 不是简单的“固定十几个工作流节点”，而是明显分成三层：

- `triggers`
  - 如 `starter`、`manual_trigger`、`start_trigger`、`input_trigger`、`chat_trigger`、`api_trigger`、`schedule`、`generic_webhook`
- `blocks`
  - 如 `agent`、`api`、`knowledge`、`loops`、`parallel_ai`、`response`
- `tools`
  - 如 `slack`、`gmail`、各类业务工具、MCP 工具、知识库工具、文件工具

Sim 的关键不是“块很多”，而是它把这三类能力拆开了：

- 触发器负责“怎么进来”
- 核心块负责“流程怎么跑”
- 工具负责“连接什么外部能力”

这套拆法更适合千智后续演进，因为它天然支持：

- 画布里保留少量核心节点
- 外部能力以工具/插件持续扩展
- Copilot 通过 catalog 理解哪些是核心块，哪些是外部工具

### 2. Dify 的特点

Dify 的工作流节点更收敛，重点是“AI 编排工作流”而不是“全量自动化平台”。

从 `BlockEnum` 看，Dify 当前主工作流节点可归纳为：

- 触发入口
  - `start`
  - `trigger-schedule`
  - `trigger-webhook`
  - `trigger-plugin`
- 输出节点
  - `end`
  - `answer`
- AI 核心
  - `llm`
  - `agent`
  - `knowledge-retrieval`
  - `question-classifier`
  - `parameter-extractor`
- 逻辑控制
  - `if-else`
  - `iteration`
  - `loop`
  - `human-input`
- 数据处理 / 集成
  - `code`
  - `template-transform`
  - `http-request`
  - `variable-assigner`
  - `variable-aggregator`
  - `tool`
  - `list-operator`
  - `document-extractor`
- RAG / 数据集相关专用块
  - `datasource`
  - `knowledge-index`

Dify 的启发非常明确：

- 触发器已经不是只有一个 `start`，而是“开始节点 + 外部触发器”并存。
- 通用场景并不需要太多节点，关键是把 AI 主链路做深。
- 知识库、参数提取、分类器、变量聚合，这些都是非常实用的中层节点。

### 3. 对千智的直接结论

千智后续不应该简单照抄 Sim 的“大而全”，也不应该只照抄 Dify 的“AI 编排”。

更合适的方向是：

- 节点体系结构参考 `Sim`
  - 触发器、核心节点、插件能力分层
- 核心节点集合参考 `Dify`
  - 保持收敛，先把高频节点做深做稳
- 面向企业场景补齐千智自己的节点
  - 企业微信、邮件、HTTP、知识库、代码、表单输入、审批/人工介入

---

## 三、推荐的节点分层

现阶段建议把节点体系分成 5 层来管理，而不是继续按“有没有注册过”来堆列表。

### 1. 触发器

负责定义流程从哪里开始。

推荐节点：

- `starter`
- `webhook`
- `schedule`
- `trigger-plugin`

说明：

- `starter` 用于手动调试、表单输入、Copilot 生成后的默认入口。
- `webhook` 用于外部系统推送。
- `schedule` 用于定时任务。
- `trigger-plugin` 用于后续插件化触发器，比如企微消息、邮箱事件、第三方业务事件。

### 2. 核心 AI

负责 AI 生成、推理、检索、结构化理解。

推荐节点：

- `llm`
- `agent`
- `knowledge`
- `classifier`
- `param-extract`

说明：

- `llm` 是最基础、最高频节点。
- `agent` 是更高阶的工具编排节点，但必须控制好可用工具集合。
- `knowledge` 是企业知识库问答、文档摘要、检索增强的核心。
- `classifier` 很适合意图分流、工单分派、命中不同流程。
- `param-extract` 很适合从自然语言里提取结构化字段。

### 3. 逻辑控制

负责流程路由与控制流。

推荐节点：

- `end`
- `condition`
- `loop`
- `iteration`
- `parallel`
- `error`
- `subflow`

说明：

- `end` 是统一出口，不建议一个流程没有明确输出节点。
- `condition` / `classifier` 的职责要分开：
  - `condition` 偏规则判断
  - `classifier` 偏模型分类
- `loop` / `iteration` 适合批量处理数据。
- `parallel` 用于多分支并发。
- `error` 用于降级和补偿链路。
- `subflow` 适合复用公共流程，但可以放到后续阶段。

### 4. 数据处理

负责输入整理、变量转换、格式组装。

推荐节点：

- `template`
- `variable`
- `var-agg`
- `json`
- `list`
- `datetime`
- `code`
- `input`

说明：

- `template` 是最轻量的文本拼装能力。
- `variable` / `var-agg` 解决流程状态管理问题。
- `json` / `list` 是结构化处理刚需。
- `datetime` 是大量企业流程里的高频辅助节点。
- `code` 应保留，但必须放在受控沙箱里。
- `input` 代表表单输入 / 人工输入 / 手动变量补充，适合对照 Dify 的 `human-input`。

### 5. 集成与通知

这层建议尽量插件化，不再把所有外部系统都做成“核心节点”。

推荐节点：

- `api`
- `tool`
- `email`
- `wecom`
- `slack`

后续插件扩展：

- `feishu`
- `discord`
- `sms`
- `database`
- `browser`
- `mcp-tool`
- 行业专用工具

---

## 四、千智现阶段建议的“通用场景基线节点包”

这个基线的目标不是覆盖全部场景，而是覆盖大多数通用企业流程：

- 表单/人工输入
- 定时触发
- Webhook 接入
- LLM 生成
- 知识库检索
- 条件判断
- 数据转换
- HTTP 集成
- 邮件 / 企业微信通知

建议的基线节点包控制在 `15 ~ 18` 个，已经足够支撑大部分场景。

### A. 触发器基线

| 节点 | 类型 | 是否纳入基线 | 原因 |
| :--- | :--- | :--- | :--- |
| 开始 | `starter` | 是 | 默认入口、调试入口、最基础 |
| Webhook | `webhook` | 是 | 外部系统接入高频 |
| 定时触发 | `schedule` | 是 | 自动化任务高频 |
| 插件触发器 | `trigger-plugin` | 否，预留 | 结构要留，但首批不必做很多 |

### B. 核心 AI 基线

| 节点 | 类型 | 是否纳入基线 | 原因 |
| :--- | :--- | :--- | :--- |
| LLM | `llm` | 是 | 所有 AI 流程基础 |
| Agent | `agent` | 是 | 复杂任务、多步规划 |
| 知识库检索 | `knowledge` | 是 | 企业知识问答刚需 |
| 分类器 | `classifier` | 是 | 分流高频 |
| 参数提取 | `param-extract` | 是 | 非结构化转结构化高频 |

### C. 逻辑控制基线

| 节点 | 类型 | 是否纳入基线 | 原因 |
| :--- | :--- | :--- | :--- |
| 结束 | `end` | 是 | 明确输出 |
| 条件分支 | `condition` | 是 | 规则流转基础 |
| 循环 | `loop` | 是 | 列表处理高频 |
| 迭代 | `iteration` | 是 | 和循环配套 |
| 错误处理 | `error` | 是 | 企业流程必须可降级 |
| 并行 | `parallel` | 否，第二阶段 | 重要但不必第一优先 |
| 子流程 | `subflow` | 否，第二阶段 | 复用需求后期更明显 |

### D. 数据处理基线

| 节点 | 类型 | 是否纳入基线 | 原因 |
| :--- | :--- | :--- | :--- |
| 文本处理 | `template` | 是 | 文本拼装高频 |
| 变量赋值 | `variable` | 是 | 流程状态管理基础 |
| 变量聚合 | `var-agg` | 是 | 多分支汇总实用 |
| JSON 处理 | `json` | 是 | 接口数据转换高频 |
| 列表处理 | `list` | 是 | 遍历、筛选、聚合高频 |
| 日期时间 | `datetime` | 是 | 企业流程高频工具 |
| 代码执行 | `code` | 是 | 最后兜底能力 |
| 输入节点 | `input` | 是 | 对齐 Dify human-input，补人工输入场景 |

### E. 集成与通知基线

| 节点 | 类型 | 是否纳入基线 | 原因 |
| :--- | :--- | :--- | :--- |
| HTTP 请求 | `api` | 是 | 所有外部集成基础 |
| 工具调用 | `tool` | 是 | 搜索、数据库、MCP 的统一入口 |
| 邮件 | `email` / `gmail` | 是 | 高通用性 |
| 企业微信 | `wecom` | 是 | 千智企业场景高频 |
| Slack | `slack` | 否，可选 | 海外/技术团队场景 |

### 结论

如果只保留一套“现阶段最值得做深做稳”的核心节点包，建议是下面这一组：

```text
starter
webhook
schedule
llm
agent
knowledge
classifier
param-extract
end
condition
loop
iteration
error
template
variable
var-agg
json
list
datetime
code
api
tool
email
wecom
```

如果再继续收缩成 `MVP 必备包`，建议优先保留这 14 个：

```text
starter
webhook
llm
knowledge
condition
end
template
variable
json
datetime
code
api
email
wecom
```

---

## 五、千智当前代码状态和建议收敛

### 1. 当前前端已经注册的节点

当前 `apps/web/blocks/registry.ts` 已注册：

- `starter`
- `end`
- `llm`
- `agent`
- `condition`
- `code`
- `api`
- `webhook`
- `template`
- `variable`
- `loop`
- `iteration`
- `classifier`
- `parallel`
- `var-agg`
- `param-extract`
- `error`
- `tool`
- `slack`
- `gmail`
- `wecom`
- `datetime`
- `knowledge`
- `subflow`
- `file-search`
- `calculator`
- `weather`
- `list`
- `json`
- `discord`

这说明“前端节点库外观”已经比真正需要的核心节点包更大了。

问题不在于节点数量多，而在于：

- 前端有的节点，后端不一定已经具备真实执行能力
- 有些节点更适合作为插件，而不是长期放在核心节点库里
- 节点注册、Copilot catalog、后端 handler 还没有完全统一

### 2. 当前建议的收敛策略

建议把节点分成三档管理：

#### 第一档：核心内建节点

长期保留在主节点库第一页，必须有：

- 明确 schema
- 明确 handler
- 明确运行日志输出
- 明确测试

建议包含：

- `starter`
- `webhook`
- `schedule`
- `llm`
- `agent`
- `knowledge`
- `classifier`
- `param-extract`
- `end`
- `condition`
- `loop`
- `iteration`
- `error`
- `template`
- `variable`
- `var-agg`
- `json`
- `list`
- `datetime`
- `code`
- `api`
- `tool`

#### 第二档：场景内建节点

对千智业务有价值，但不一定所有用户都高频：

- `wecom`
- `email`
- `slack`
- `subflow`

#### 第三档：插件节点

不建议继续做成“产品核心节点”，优先走插件：

- `weather`
- `calculator`
- `file-search`
- `discord`
- 各类 SaaS 连接器
- 浏览器自动化
- 数据库连接器
- MCP 工具
- 行业专用接口

---

## 六、后续节点体系的产品与技术要求

### 1. 节点定义要统一来源

后续要逐步做到：

- 前端节点库来自统一定义
- 右侧配置面板来自统一 schema
- Copilot 节点目录来自统一定义
- 后端 NodeRegistry / handler 绑定统一定义

避免继续出现：

- 前端能拖出来，后端不能跑
- Copilot 能生成，但前端没有配置表单
- 前端有配置项，后端根本不认

### 2. 触发器要单独治理

触发器不是普通节点，后续应单独管理：

- 入口协议
- 鉴权方式
- 外部回调地址
- 定时配置
- 启停状态
- 运行入口 UI

这块可参考 Dify 对 `TriggerSchedule / TriggerWebhook / TriggerPlugin` 的处理方式。

### 3. 插件能力不要继续硬编码进核心节点表

后续外部系统能力建议统一收敛成：

- `tool` 节点
- `trigger-plugin` 节点
- 插件市场 / 插件配置页
- 凭据管理

也就是说：

- 一个新外部系统如果只是“调用一下接口”，优先作为工具接入
- 一个新外部系统如果既有触发又有动作，优先做成插件包
- 不要每接一个系统就往核心节点库加一个常驻节点

### 4. 新增节点的准入标准

新增一个正式节点，至少要满足：

1. 有统一节点定义
2. 有前端 schema 表单
3. 有后端 handler
4. 有运行日志输入输出
5. 有最小化测试
6. 涉及外部服务时有 timeout / retry / 错误映射
7. 涉及凭据时不能明文放 workflow config

---

## 七、建议的下一步实施顺序

### P0：先把核心基线节点做稳

优先补齐真实执行、配置校验、日志渲染、测试：

- `schedule`
- `knowledge`
- `classifier`
- `param-extract`
- `json`
- `list`
- `error`
- `tool`

### P1：把通知和外部触发做成插件化框架

优先做：

- `trigger-plugin`
- `tool` 的统一协议
- 插件凭据管理
- 企业微信 / 邮件第一批插件

### P2：把“节点库”收敛成两层视图

前端建议改成：

- `核心节点`
- `插件节点`

而不是继续把所有能力混在一个大列表里。

这样用户更容易理解，后续维护成本也更低。

---

## 八、一句话结论

参考 Sim 和 Dify 之后，千智现阶段最合理的路线不是继续扩“大而全节点库”，而是：

- 用 Sim 的分层思路治理节点体系
- 用 Dify 的收敛思路定义核心节点包
- 先把 `15 ~ 20` 个高频节点做深做稳
- 把外部工具、通知、行业能力逐步迁移到插件层

这样才能既满足大部分通用场景，又不把后续维护复杂度做爆。
  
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
