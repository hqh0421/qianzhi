# 千智项目进度台账

更新时间：2026-06-11

## 当前阶段

项目已从 Web MVP 验证推进到“结构化工作流原型”阶段。当前主链路：

```text
模型配置
  -> Agent 运行
  -> 自然语言生成工作流
  -> 工作流节点执行
  -> 本地文件持久化
```

## 已完成

| 类别 | 内容 | 关键文件 |
| :--- | :--- | :--- |
| 工程骨架 | pnpm workspace、Next.js Web 应用、TypeScript 类型检查 | `package.json`, `pnpm-workspace.yaml`, `apps/web/*` |
| Web 工作台 | 类 Sim 的工作流 Studio：左侧工作台导航、中间 Canvas/Terminal、右侧助手/节点库/配置 | `apps/web/app/page.tsx`, `apps/web/app/page.css` |
| 中文企业化 UI | 首页、侧边栏、工作流、智能体、插件库、日志区已中文化，并调整为更适合中国企业用户的蓝绿企业后台风格 | `apps/web/app/page.tsx`, `apps/web/app/page.css` |
| 模型配置 | Provider 选择、Base URL、模型名、API Key、保存、真实测试连接 | `apps/web/app/settings/models/page.tsx`, `apps/web/app/api/model-config/route.ts`, `apps/web/app/api/model-providers/test/route.ts` |
| 模型持久化 | 服务端读取/保存模型配置到本地文件 | `apps/web/lib/server-model-config.ts`, `data/model-config.json` |
| Agent 定义 | 5 个 Demo Agent：小红书、会议纪要、简历优化、探店、情绪树洞 | `apps/web/lib/agents.ts` |
| Agent 执行 | Mock Provider + OpenAI 兼容真实模型调用 | `apps/web/app/api/run/route.ts`, `apps/web/lib/model-runner.ts`, `apps/web/lib/mock-runner.ts` |
| 工作流数据模型 | 支持 `trigger/schedule/webhook/input/llm/tool/http/code/knowledge/condition/email/transform/output` 节点、边、运行结果类型 | `apps/web/lib/workflows.ts` |
| 自然语言生成工作流 | 根据用户描述生成 WorkflowDefinition，失败时规则兜底 | `apps/web/app/api/workflows/generate/route.ts`, `apps/web/lib/workflow-generator.ts` |
| 工作流持久化 | 保存工作流到本地文件，默认数据已清理为可读中文 | `apps/web/lib/server-workflows.ts`, `data/workflows.json` |
| 工作流执行 | 顺序执行节点，插件节点有 MVP 级执行语义，返回每个步骤输出 | `apps/web/app/api/workflows/run/route.ts`, `apps/web/lib/workflow-runner.ts` |
| 插件注册表 | 内置 12 类工作流插件节点，供节点库和生成器使用 | `apps/web/lib/plugins.ts` |
| 参考调研 | 已拉取 Sim、n8n、Dify，并建立参考项目调研文档 | `reference-projects/*`, `doc/reference/reference-projects-research.md` |

## 已验证

| 验证项 | 状态 |
| :--- | :--- |
| `pnpm build` | 通过 |
| 首页 `http://localhost:3000` | 已通过浏览器检查 |
| 首页中文化 | 已检查：主工作台、智能体页、集成插件页无明显乱码 |
| 模型配置页 `/settings/models` | 已保留入口 |
| `/api/model-config` | 可保存和读取配置 |
| `/api/model-providers/test` | Mock 本地成功；真实 Provider 会请求模型服务 |
| `/api/run` | 可执行 Agent，读取服务端模型配置 |
| `/api/workflows/generate` | 可生成工作流 |
| `/api/workflows/run` | 可执行工作流 |

## 进行中

| 工作项 | 当前状态 | 下一步 |
| :--- | :--- | :--- |
| 工作流节点系统 | 已有插件注册表和顺序执行 | 增加配置 Schema、可编辑节点配置、步骤详情 |
| AI 生成工作流 | 已可从自然语言生成 JSON | 增加严格 Schema 校验和“修改当前工作流”能力 |
| 真实模型调用 | OpenAI 兼容接口已跑通 | 抽象统一 Provider 层，记录成本和调用日志 |
| 产品化 UI | 首页已改为中文企业工作台，功能模块分离 | 拆路由、补工作流详情页、节点配置面板 |

## 待做

### P0：生产化基础

- [ ] 迁移本地 `data/*.json` 到 PostgreSQL。
- [ ] 引入 Prisma 或 Drizzle schema 和迁移脚本。
- [ ] 增加 `agents`、`agent_runs`、`workflows`、`workflow_runs`、`workflow_step_runs` 表。
- [ ] API Key 加密存储，不再明文写入本地文件。
- [ ] 运行日志和错误日志落库。

### P0：工作流核心

- [x] 节点注册表：内置基础插件节点。
- [ ] 节点配置 Schema：定义每类节点的输入、输出、配置 schema。
- [ ] DAG 执行器：支持分支、并行、失败中断、重试。
- [ ] 节点运行详情：展示每个节点输入、输出、耗时、错误。
- [ ] 工作流版本管理：保存、发布、回滚。
- [ ] 自然语言修改工作流：例如“加一个审核节点”“把输出改成表格”。

### P1：平台能力

- [ ] 用户登录：手机号/微信。
- [ ] 免费次数、会员状态、用量流水。
- [ ] Agent 和工作流模板市场雏形。
- [ ] 管理后台：用户、运行记录、模型配置、熔断开关。
- [ ] 内容安全和敏感场景限制。

### P1：节点能力

- [x] 工具调用节点原型。
- [x] Webhook 节点原型。
- [x] 知识库 RAG 节点原型。
- [x] HTTP 请求节点原型。
- [x] 邮件节点原型。
- [ ] 文档解析节点。
- [ ] 人工确认节点。
- [ ] 企业微信、钉钉、飞书通知节点。
- [ ] 数据表写入节点。

### P2：交互与体验

- [ ] 真正的画布编辑器。
- [ ] 拖拽连线。
- [ ] 节点搜索和节点库快捷添加。
- [ ] 运行过程动画。
- [ ] 工作流导入/导出。

## 当前架构风险

| 风险 | 说明 | 处理建议 |
| :--- | :--- | :--- |
| 本地 JSON 持久化 | 不支持并发、多用户、权限和审计 | 尽快迁移 PostgreSQL |
| API Key 明文保存 | 仅适合本地开发 | 引入加密、环境变量和密钥管理 |
| Next Route Handler 承载全部后端 | 原型快，但模块边界会变厚 | 中期抽 NestJS API，或至少按模块拆服务层 |
| 工作流执行器过于简单 | 当前只支持顺序执行 | 建立 DAG 调度和步骤状态机 |
| 生成工作流 Schema 不严 | 模型可能生成非法节点 | 增加 Zod Schema 和节点注册表校验 |

## 最近一次验证命令

```bash
pnpm build
```

## 本地入口

- Web 工作台：http://localhost:3000
- 模型配置：http://localhost:3000/settings/models

## 文档索引

- 文档总入口：`doc/README.md`
- 产品 PRD：`doc/prd/v1.md`
- 技术选型：`doc/tech/TECH_STACK_SELECTION.md`
- 参考项目调研：`doc/reference/reference-projects-research.md`
- 项目进度台账：`doc/PROJECT_STATUS.md`
