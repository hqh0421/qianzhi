# 参考项目调研索引

创建时间：2026-06-10

## 本地路径

| 项目 | GitHub | 本地路径 | 拉取方式 |
| --- | --- | --- | --- |
| Sim | https://github.com/simstudioai/sim | `reference-projects/sim` | `git clone --depth 1`，代理 `http://127.0.0.1:12334` |
| n8n | https://github.com/n8n-io/n8n | `reference-projects/n8n` | `git clone --depth 1`，代理 `http://127.0.0.1:12334` |
| Dify | https://github.com/langgenius/dify | `reference-projects/dify` | `git clone --depth 1`，代理 `http://127.0.0.1:12334` |

## 初步技术栈观察

### Sim

- 仓库形态：TypeScript monorepo。
- 包管理：Bun，根 `package.json` 声明 `packageManager: bun@1.3.13`。
- 构建编排：Turborepo。
- 主要目录：`apps/`、`packages/`、`docker/`、`helm/`。
- 前端信号：根依赖覆盖中包含 React 19、Next 16。
- 工程质量：Biome、Husky、lint-staged，并有多类契约同步和边界检查脚本。
- 适合作为参考的方向：轻量 AI workflow 产品、现代前端工程、Bun + Turbo monorepo、实时服务拆分、Kubernetes/Helm 部署结构。

### n8n

- 仓库形态：大型 TypeScript monorepo。
- 包管理：pnpm，根 `package.json` 声明 `packageManager: pnpm@10.32.1`。
- 运行要求：Node >= 22.22。
- 构建编排：Turborepo。
- 主要目录：`packages/`、`docker/`、`assets/`、`security/`。
- 开发脚本：明显区分前端、后端、AI、E2E、Docker build、worker、webhook 等工作流。
- 工程质量：Biome、ESLint、Jest、Vitest、Playwright、Lefthook，测试和发布链路很完整。
- 适合作为参考的方向：成熟自动化平台架构、节点/插件生态、工作流编辑器体验、企业级工程治理、CLI + worker + webhook 运行模型。

### Dify

- 仓库形态：Python API + Web 前端 + SDK/CLI 的复合仓库。
- 前端包管理：pnpm，根 `package.json` 声明 `packageManager: pnpm@11.5.2`。
- 运行要求：Node ^22.22.1。
- 后端信号：`api/pyproject.toml`，说明后端主要在 `api/` 下。
- 主要目录：`api/`、`web/`、`sdks/`、`cli/`、`docker/`、`docs/`、`e2e/`。
- 前端工具：Vite / vite-plus，ESLint。
- 适合作为参考的方向：LLM 应用平台、应用编排、数据集/知识库/RAG、模型供应商抽象、Python 后端与前端分离、Docker 化部署。

## 后续重点调研维度

1. 产品定位与信息架构
   - 三者分别如何组织工作流、应用、节点、模型、数据源、运行记录。
   - 新用户首次进入时的主要路径：模板、空白创建、导入、引导任务。

2. 技术栈选择
   - 前端框架、状态管理、工作流画布、组件系统、样式方案。
   - 后端语言与框架、任务调度、队列、实时通信、插件机制。
   - 数据库、缓存、对象存储、向量库、搜索、可观测性。

3. 工作流/节点系统
   - 节点定义格式、参数 schema、执行上下文、错误处理。
   - 可视化编辑器的数据模型、版本管理、导入导出。
   - 插件/集成扩展方式。

4. AI 能力抽象
   - 模型供应商适配层。
   - Agent、工具调用、RAG、知识库、评测、日志追踪。
   - 多租户、配额、凭据管理、安全边界。

5. 工程与部署
   - monorepo 边界、包依赖规则、测试策略、CI/CD。
   - Docker Compose、Helm、环境变量设计、迁移脚本。
   - 开发者体验：本地启动、mock、seed data、调试工具。

6. UI 风格与交互
   - 画布编辑器密度、节点样式、侧边栏结构、属性面板。
   - 空状态、模板库、运行日志、调试面板、错误反馈。
   - 面向开发者还是业务用户的视觉语言差异。

## 下一步建议

- 先分别阅读三个项目的 README、Docker Compose、核心 app/package 结构。
- 再针对“工作流数据模型”和“执行引擎”做代码级对比。
- 最后抽取适合本产品的技术栈建议：前端、后端、数据库、队列、画布库、模型适配层、部署方式。
