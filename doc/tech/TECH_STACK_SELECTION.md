# 千智技术选型文档

版本：v0.2  
日期：2026-06-11  
适用阶段：MVP 到 v1.0 初版开发，已进入结构化工作流原型阶段

## 1. 选型目标

千智的初版目标不是复制 Dify/n8n 这类完整平台，而是快速验证“小场景、高可控、零部署、开箱即用”的智能体产品定位。

技术选型优先级：

1. **开发速度**：1-2人可以快速做出可上线MVP。
2. **产品体验**：Web端和小程序端交互顺滑，适合C端和小B用户。
3. **可控成本**：模型调用、任务执行、日志和用量必须可追踪。
4. **可演进**：v1.0不做复杂工作流，但数据模型要能演进到模板市场、轻量自定义和后续工作流编辑器。
5. **不过早复杂化**：初版不拆太多服务，不引入K8s、微服务、复杂插件系统。

## 2. 总体结论

| 层级 | 初版推荐 | 结论 |
| :--- | :--- | :--- |
| Web前端 | TypeScript + Next.js + React | 推荐 |
| 小程序 | 微信原生小程序，后续评估 Taro | MVP可先做轻量版本 |
| 后端 | 当前先用 Next.js Route Handlers，后续抽 NestJS API | 原型阶段已采用 |
| AI/Agent执行 | 后端内置配置化执行器 + 工作流节点执行器 | 已实现原型 |
| 数据库 | PostgreSQL | 推荐 |
| ORM | Prisma 或 Drizzle | 推荐 Prisma 优先 |
| 缓存/队列 | Redis + BullMQ | 推荐 |
| 对象存储 | S3兼容存储，国内可用腾讯云COS/阿里云OSS | 推荐 |
| 模型接入 | OpenAI兼容接口 + DeepSeek优先 + 可扩展Provider抽象 | 推荐 |
| 向量库 | MVP先用 PostgreSQL pgvector，后续再评估独立向量库 | 推荐 |
| 部署 | Docker Compose + 云服务器 | MVP推荐 |
| 监控日志 | 结构化日志 + Sentry + 基础调用审计 | 推荐 |

## 2.1 当前实现状态（2026-06-11）

| 模块 | 当前实现 | 生产化目标 |
| :--- | :--- | :--- |
| Web应用 | `apps/web`，Next.js App Router | 保留，后续拆组件和设计系统 |
| API层 | Next.js Route Handlers | 中期可抽成 NestJS API 服务 |
| 模型配置 | `data/model-config.json` 服务端文件 | 数据库存储 + 密钥加密 + 租户隔离 |
| Agent定义 | `apps/web/lib/agents.ts` 静态配置 | 数据库表 `agents` / `agent_versions` |
| Agent运行 | `/api/run` + `model-runner.ts` | 运行记录落库、队列异步执行、成本统计 |
| 工作流定义 | `workflows.ts` 类型 + `data/workflows.json` | PostgreSQL + 版本管理 |
| 工作流生成 | `/api/workflows/generate`，自然语言生成JSON | 增加Schema校验、节点库约束、生成质量评估 |
| 工作流执行 | `/api/workflows/run`，顺序执行节点 | DAG调度、并发/分支、重试、步骤日志 |
| UI | 首页工作台 + 模型配置页 + 工作流Builder | 工作台拆路由，补运行详情页和编辑器 |

## 3. 前端选型

### 3.1 Web端

推荐：

- **语言**：TypeScript
- **框架**：Next.js
- **UI**：React
- **样式**：Tailwind CSS
- **组件库**：shadcn/ui 或 Radix UI + 自定义样式
- **状态管理**：Zustand
- **请求层**：TanStack Query
- **表单**：React Hook Form + Zod

选择理由：

- TypeScript适合Agent配置、用量、订单、模型调用等结构化数据多的业务。
- Next.js适合快速搭建产品官网、登录页、Agent详情页、用户工作台。
- Tailwind + shadcn/ui开发速度快，能做出足够现代的SaaS界面。
- Zustand轻量，避免初版引入复杂状态框架。
- TanStack Query适合处理Agent运行记录、用量统计、异步任务状态轮询。

不建议初版使用：

- 复杂微前端。
- 重型低代码编辑器。
- 过早接入完整设计系统。

### 3.2 小程序端

推荐策略：

- MVP阶段优先做 **Web端主闭环**。
- 小程序端做轻量入口：登录、选择Agent、提交任务、查看结果、分享。
- 技术上先用 **微信原生小程序**，等产品稳定后再评估 Taro。

理由：

- 小程序是增长和裂变入口，但初版业务逻辑变化快，过早追求跨端复用会拖慢开发。
- Web端更适合快速迭代Agent配置、后台管理、用量与支付。

## 4. 后端选型

### 4.1 主后端

推荐：

- **语言**：TypeScript
- **框架**：NestJS
- **运行时**：Node.js LTS
- **API风格**：REST优先，内部保留模块化服务边界

选择理由：

- 前后端都用TypeScript，1-2人团队上下文切换成本低。
- NestJS模块化清晰，适合拆分用户、Agent、任务、支付、模型、日志等业务域。
- BullMQ、Redis、Prisma、OpenAI SDK等生态成熟。
- v1.0主要是配置化Agent和异步任务，不需要马上拆Python服务。

暂不采用 Node + Python 双后端：

- Dify使用Python后端有其历史和生态原因，但千智MVP不需要一开始复制。
- 双后端会增加部署、鉴权、日志、调试、类型同步成本。
- 如果后续需要复杂RAG、文档解析、模型评测、Python工具执行，再拆 `ai-worker` 服务。

### 4.2 模块边界

初版后端建议按以下模块组织：

| 模块 | 职责 |
| :--- | :--- |
| Auth | 微信/手机号登录、会话、用户身份 |
| User | 用户资料、会员状态、配额 |
| Agent | Agent定义、Prompt模板、输入输出Schema、可见性 |
| Run | Agent运行记录、状态机、结果、错误 |
| Model | 模型供应商、模型路由、调用封装、成本统计 |
| Billing | 套餐、订阅、按量计费、用量扣减 |
| Queue | 异步任务、重试、超时、熔断 |
| Audit | 调用日志、输入输出摘要、风控记录 |
| Admin | Agent管理、用户管理、运行监控 |

## 5. Agent执行设计

### 5.1 v1.0形态

v1.0不做完整工作流引擎，采用“配置化Agent”：

```text
Agent = 基础信息 + 输入Schema + Prompt模板 + 模型配置 + 输出格式 + 后处理规则
```

一次运行流程：

```text
用户提交输入
  -> 校验输入Schema
  -> 组装Prompt
  -> 选择模型Provider
  -> 调用模型
  -> 解析输出
  -> 写入运行记录和用量
  -> 返回结果
```

### 5.2 数据模型要预留演进

虽然MVP不做拖拽工作流，但Agent定义建议预留 `steps` 字段：

```json
{
  "id": "xhs-copywriter",
  "name": "小红书文案助手",
  "inputSchema": {},
  "steps": [
    {
      "type": "llm",
      "name": "生成文案",
      "promptTemplate": "...",
      "model": "deepseek-chat"
    }
  ],
  "outputSchema": {}
}
```

这样后续可以自然演进到：

- 多步骤Prompt链。
- 知识库检索步骤。
- 条件分支。
- 外部工具调用。
- 可视化工作流编辑器。

## 5.3 当前工作流节点架构

当前已实现轻量工作流数据模型：

```ts
type WorkflowNodeType =
  | 'trigger'
  | 'schedule'
  | 'webhook'
  | 'input'
  | 'llm'
  | 'tool'
  | 'http'
  | 'code'
  | 'knowledge'
  | 'condition'
  | 'email'
  | 'transform'
  | 'output'

type WorkflowDefinition = {
  id: string
  name: string
  description: string
  prompt: string
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
  createdAt: string
  updatedAt: string
}
```

当前执行流程：

```text
自然语言需求
  -> /api/workflows/generate
  -> 模型生成或规则兜底生成 WorkflowDefinition
  -> 保存到 data/workflows.json
  -> /api/workflows/run
  -> 按节点顺序执行
  -> 返回 WorkflowRun 与每个节点步骤输出
```

当前限制：

- 只支持顺序执行，尚未实现完整DAG调度。
- 已有插件节点注册表，但多数插件节点仍是MVP语义，尚未接真实外部服务。
- 工作流定义只做基础JSON解析，尚无严格节点Schema验证。
- 持久化使用本地JSON文件，尚不支持多用户并发写入。

下一步生产化目标：

- 引入 `workflow_nodes`、`workflow_edges`、`workflow_runs`、`workflow_step_runs` 表。
- 增加节点配置Schema和运行时校验。
- 将执行器改为可观测的步骤状态机。
- 支持自然语言“修改当前工作流”，而不只是生成新工作流。

## 6. 数据库与存储

### 6.1 PostgreSQL

推荐PostgreSQL作为主数据库。

核心表建议：

| 表 | 说明 |
| :--- | :--- |
| users | 用户 |
| accounts | 登录账号，如微信、手机号 |
| memberships | 会员与套餐 |
| agents | Agent定义 |
| agent_versions | Agent版本 |
| agent_runs | Agent运行记录 |
| model_providers | 模型供应商 |
| model_calls | 单次模型调用与成本 |
| usage_ledger | 用量流水 |
| payments | 支付订单 |
| audit_logs | 审计日志 |
| files | 上传文件 |

### 6.2 pgvector

MVP如果需要知识库/RAG，优先使用 PostgreSQL + pgvector。

理由：

- 少部署一个独立向量数据库。
- 对早期小规模知识库足够。
- 业务数据和向量数据可以统一备份。

后续达到以下情况再考虑 Qdrant、Milvus、Elasticsearch/OpenSearch：

- 文档量明显增长。
- 多租户知识库检索压力变大。
- 需要复杂过滤、混合检索、召回评估。

### 6.3 Redis

Redis用于：

- BullMQ任务队列。
- 短期缓存。
- 登录验证码限流。
- Agent运行状态临时缓存。
- 免费次数和限流计数。

## 7. 模型供应商抽象

### 7.1 初版模型策略

推荐顺序：

1. **DeepSeek**：默认模型，控制成本。
2. **OpenAI兼容Provider**：统一接入其他兼容API。
3. **OpenAI / Claude**：复杂任务、评测或高阶套餐再启用。
4. **国产模型备选**：通义、豆包、腾讯混元等根据成本和合规需求接入。

### 7.2 Provider接口

后端业务代码不能直接依赖某个模型SDK，应通过统一接口：

```ts
type ModelRequest = {
  model: string
  messages: Array<{ role: 'system' | 'user' | 'assistant'; content: string }>
  temperature?: number
  maxTokens?: number
}

type ModelResponse = {
  text: string
  inputTokens: number
  outputTokens: number
  costCents?: number
  raw?: unknown
}
```

这样可以实现：

- 模型切换。
- 成本统计。
- 失败重试。
- 降级策略。
- 后续A/B测试。

## 8. 队列与异步任务

推荐：

- **BullMQ + Redis**

使用场景：

- Agent运行任务。
- 音频转写。
- 文档解析。
- 批量生成。
- 支付回调后的权益更新。
- 运行失败重试。

任务状态建议：

```text
pending -> running -> succeeded
                  -> failed
                  -> canceled
                  -> timeout
```

MVP必须记录：

- 任务开始时间。
- 任务结束时间。
- 用户输入摘要。
- 模型调用次数。
- token消耗。
- 错误原因。
- 是否触发重试。

## 9. 支付与计费

MVP计费模型：

- 免费用户：每日固定次数。
- 会员用户：每月固定额度或不限部分Agent。
- 按量用户：按次扣减。

支付渠道：

- 微信支付优先。
- Web端可后续补支付宝。

计费实现建议：

- 使用 `usage_ledger` 做用量流水，不直接只存用户余额字段。
- 每次Agent运行前预校验额度。
- 运行完成后按实际模型成本和产品定价写入流水。
- 失败任务不扣费或按规则退回。

## 10. 内容安全与合规

MVP必做：

- 敏感场景限制：医疗、金融、法律高风险建议不作为首批Agent。
- 输入输出基础审核。
- 用户协议和隐私政策。
- 模型调用日志留痕。
- 人工熔断：管理员可以禁用某个Agent或某个用户。

后续增强：

- 更完整内容安全服务。
- 多级风控策略。
- 企业版审计导出。

## 11. 部署方案

### 11.1 MVP部署

推荐：

- 单台云服务器。
- Docker Compose。
- PostgreSQL。
- Redis。
- Web/NestJS应用。
- Nginx反向代理。

优点：

- 成本低。
- 部署简单。
- 方便快速迭代。

### 11.2 规模化后再升级

达到以下条件再考虑K8s：

- 服务拆分为多个独立进程。
- 队列任务量明显增长。
- 需要多实例自动扩缩容。
- 需要更复杂的灰度发布。

## 12. Monorepo建议

推荐初版使用单仓库：

```text
apps/
  web/          Next.js Web端
  api/          NestJS API
  miniapp/      微信小程序，MVP可后置
packages/
  shared/       共享类型、Zod schema、工具函数
  ui/           Web UI组件，可后续抽取
  config/       ESLint、TSConfig等共享配置
infra/
  docker/
  compose.yaml
docs/
  prd/
  tech/
```

包管理推荐：

- **pnpm** 优先。

理由：

- n8n、Dify都采用pnpm，生态成熟。
- 相比Bun，pnpm在国内团队、CI、部署环境中更稳。
- Bun可以作为后续性能优化选项，不建议MVP押注。

## 13. 与参考项目的取舍

| 参考项目 | 学习 | 不照搬 |
| :--- | :--- | :--- |
| Sim | 现代TS monorepo、AI workflow产品结构、轻量实时服务 | Bun优先、完整workflow能力 |
| n8n | worker/webhook模型、节点生态、执行日志、工程治理 | 大型节点平台、复杂插件市场 |
| Dify | LLM应用抽象、模型Provider、知识库/RAG、Docker部署 | Python主后端、大而全企业平台 |

## 14. 初版开发里程碑

### M0：工程骨架

- [x] pnpm workspace。
- [x] Next.js Web。
- [ ] NestJS API。
- [ ] PostgreSQL + Redis + Docker Compose。
- [ ] Prisma schema。
- [ ] 基础登录占位。

### M1：Agent运行闭环

- [x] 静态Agent定义。
- [x] Agent运行API。
- [x] OpenAI兼容Provider真实调用。
- [x] Mock Provider兜底。
- [ ] Agent定义表。
- [ ] BullMQ异步执行。
- [ ] 运行记录和token统计落库。

### M2：首批Agent

- [x] 小红书文案助手。
- [x] 会议纪要助手。
- [x] 简历优化助手。
- [x] 探店文案助手。
- [x] 情绪树洞。

### M2.5：AI工作流原型

- [x] WorkflowDefinition / Node / Edge 类型。
- [x] 自然语言生成工作流 API。
- [x] 工作流本地持久化。
- [x] 工作流运行 API。
- [x] 工作流Builder UI。
- [ ] 可编辑节点配置面板。
- [ ] 节点执行详情抽屉。
- [ ] 工作流版本管理。
- [ ] DAG调度和条件分支。
- [ ] 工具/MCP/Webhook节点。

### M3：用户与用量

- [ ] 微信/手机号登录。
- [ ] 免费次数。
- [ ] 会员状态。
- [ ] 用量流水。

### M4：支付和运营后台

- 微信支付。
- Agent管理后台。
- 用户运行记录。
- 熔断开关。

### M5：小程序轻量入口

- Agent列表。
- 任务提交。
- 结果查看。
- 分享入口。

## 15. 当前明确不做

MVP不做：

- 完整可视化工作流拖拽编辑器。
- 插件市场。
- Python/JS自定义代码节点。
- 私有化部署。
- 企业组织权限。
- 多渠道深度接入。
- 完整RAG平台。
- K8s。

这些能力不删除，只放到v2.0/v3.0路线图。

当前已提前实现“轻量工作流节点原型”，但它不是完整低代码编辑器，仍属于MVP验证范围。

## 16. 最终建议

初版开发建议采用：

```text
TypeScript 全栈
Next.js Web
NestJS API
PostgreSQL + Prisma
Redis + BullMQ
DeepSeek优先的模型Provider抽象
Docker Compose部署
微信小程序作为第二入口
```

这套方案比“Node + Python + K8s + 完整工作流引擎”更适合千智当前阶段：速度更快、复杂度更低，也不会堵死后续平台化路线。
