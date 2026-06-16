# 千智项目进度台账

更新时间：2026-06-16
对应 PRD：`doc/prd/v1.md`  
当前阶段：MVP 已验证，进入“工作流核心生产化 + 细节补齐”阶段

## 文档维护规则

- `doc/PROJECT_STATUS.md`：项目总台账，只记录模块级状态、前后端分工和当前优先级。
- `doc/FRONTEND_PROGRESS.md`：前端细节台账，小功能迭代完成后优先更新这里。
- `doc/BACKEND_PROGRESS.md`：后端细节台账，小功能迭代完成后优先更新这里。
- `doc/prd/v1.md`：产品需求基线，只在需求边界、优先级或产品定位变化时更新。
- `doc/tech/*`：技术专题文档，执行引擎、节点体系、技术选型等专题方案放这里。

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，但还缺生产化能力 |
| 未完成 | 尚未开始或只有文档规划 |
| 待验证 | 已开发，需要用户重点测试 |

## 当前开发基线

```text
前端：Next.js + React + TypeScript
后端：Python + FastAPI
数据：PostgreSQL + SQLAlchemy + Alembic
任务：Redis + Celery
部署：Docker Compose
架构：Controller -> Service -> Repository -> Model
```

本地入口：

- 前端工作台：http://localhost:3000
- 模型配置：http://localhost:3000/settings/models
- FastAPI：http://localhost:8000
- FastAPI 文档：http://localhost:8000/docs

## 模块总览

| 模块 | 主要负责 | 优先级 | 状态 | 当前判断 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 工作台外壳 | 前端 | P0 | 部分完成 | 主布局、中文导航、工作流列表、模型配置入口可用；顶部“新对话”多轮任务会话待补 |
| 2. 工作流画布 | 前端 | P0 | 部分完成 | 节点、连线、缩放、拖拽、选择等基础交互可用；撤销/前进按钮、保存按钮、节点省略菜单操作待修复 |
| 3. 节点库与节点配置 | 前端 + 后端 | P0 | 部分完成 | 前端节点库和 schema 表单完成，后端执行注册表待统一 |
| 4. 工作流生成 Copilot | 前端 + 后端 | P0 | 部分完成 | 可自然语言生成工作流，增量编辑协议待补 |
| 5. 工作流执行引擎 | 后端 | P0 | 部分完成 | 当前可执行部分节点，已接入 NodeHandler/NodeRegistry、基础 DAG 校验和运行记录写入 |
| 6. 模型配置 | 前端 + 后端 | P0 | 已完成 | 保存、加载、测试连接和后端 API 已打通 |
| 7. Agent 能力 | 后端 + 前端 | P1 | 部分完成 | 有静态 Agent 原型，数据库化和运行历史待补 |
| 8. 插件与工具集成 | 后端 + 前端 | P1/P2 | 部分完成 | 节点外观和配置表单有了，真实插件执行待补 |
| 9. 用户与工作区 | 后端 + 前端 | P1 | 未完成 | 登录、多租户、权限待规划开发 |
| 10. 运维与部署 | 后端/运维 | P1 | 部分完成 | Docker、日志、启动脚本已有，异步 worker 和可观测待补 |

## 前后端分工视图

### 前端负责人

| 模块 | 优先级 | 状态 | 当前任务 | 依赖 |
| :--- | :--- | :--- | :--- | :--- |
| 工作台外壳 | P0 | 部分完成 | 补顶部“新对话”入口和多轮任务会话对话框，后续拆分组件降低 `page.tsx` 复杂度 | 后端会话/消息 API |
| 工作流画布 | P0/P1 | 部分完成 | 修复撤销/前进按钮、补保存工作流按钮、恢复节点省略菜单复制/删除等操作；后续补框选、快捷键、批量操作 | 无 |
| 节点库与节点配置 | P0 | 部分完成 | 继续优化 schema 表单、变量引用、凭据选择、条件显隐 | 后端 NodeRegistry schema |
| 工作流生成 Copilot | P0 | 部分完成 | 增量编辑交互、工具调用过程展示、SSE 展示 | 后端 edit_workflow / SSE |
| 工作流执行入口 | P0 | 部分完成 | 展示运行中/成功/失败/跳过状态，绑定真实 runId | 后端 workflow_runs |
| 模型配置 | P0/P1 | 已完成 | 后续补多 Provider 选择器和默认模型选择 | 后端 Provider 列表 API |
| Agent 页面 | P1 | 未完成 | Agent 模板配置、运行历史页面 | 后端 Agent ORM / runs |
| 插件配置页 | P1 | 部分完成 | 每类插件做专属配置表单，不暴露 JSON | 后端 plugin schema / credentials |

### 后端负责人

| 模块 | 优先级 | 状态 | 当前任务 | 对前端输出 |
| :--- | :--- | :--- | :--- | :--- |
| 工作流执行引擎 | P0 | 部分完成 | NodeHandler、NodeRegistry、DAG 校验、端口/入口基础规则、执行计划和运行记录写入已接入 | run API、node schema、错误结构 |
| 运行记录 | P0 | 部分完成 | `workflow_runs / workflow_step_runs` ORM、Repository、迁移、写入和查询 API 已完成；前端绑定待补 | runId、步骤状态、输入输出、耗时、错误 |
| P0 节点真实执行 | P0 | 部分完成 | LLM/条件/变量/模板/日期时间已真实执行；code/api/classifier/calculator 等仍为模拟 | 节点执行结果和错误详情 |
| 高可用执行 | P0 | 未完成 | Celery/Redis、取消、超时、重试、幂等、并发控制 | 异步运行状态查询 API |
| 模型配置 | P0/P1 | 已完成 | 后续补多 Provider、默认模型、成本记录 | Provider 列表、模型列表、成本字段 |
| Agent 能力 | P1 | 部分完成 | Agent ORM、Repository、运行记录 | Agent 列表、详情、运行历史 API |
| 插件与工具集成 | P1 | 未完成 | HTTP/API、企业微信、邮件、MCP、凭据管理 | plugin schema、credentials API、执行 API |
| 用户与工作区 | P1 | 未完成 | 登录、租户、权限、用量统计 | auth/session/workspace API |
| 运维与部署 | P1 | 部分完成 | Alembic、worker、日志、可观测 | 稳定开发环境和部署脚本 |

### 共享协议/联调项

| 协议项 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 节点定义协议 | P0 | 未完成 | 前端节点库、配置表单、后端 handler、Copilot schema 要统一 |
| 工作流运行响应 | P0 | 部分完成 | 需要统一 `runId/status/steps/error/outputs` |
| 错误结构 | P0 | 未完成 | 统一错误码、用户可读错误、调试详情 |
| 字段命名 | P0 | 部分完成 | 后续统一 camelCase，减少前端转换 |
| SSE/轮询协议 | P1 | 未完成 | 运行状态和 Copilot 流式输出共用事件规范 |
| 凭据引用协议 | P1 | 未完成 | 前端只保存 credentialId，后端负责密钥读取和调用 |
| 多轮任务会话协议 | P0 | 未完成 | “新对话”需要会话、消息、任务上下文、工作流变更建议和确认结果的前后端协议 |

## 1. 工作台外壳

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 中文企业工作台布局 | P0 | 已完成 | 左侧导航、中间画布、右侧助手/配置、底部日志 | http://localhost:3000 |
| 左侧主导航 | P0 | 已完成 | 工作流、智能体、全局搜索、资源入口、帮助、模型配置 | `apps/web/app/page.tsx` |
| 左侧导航折叠 | P0 | 已完成 | 折叠后画布区域扩大 | http://localhost:3000 |
| 工作流列表 | P0 | 已完成 | 显示工作流列表，支持选中工作流 | `apps/web/app/page.tsx` |
| 工作流列表操作 | P0 | 已完成 | 新建、重命名、复制、删除、省略菜单 | `apps/web/app/page.tsx` |
| 顶部“新对话”入口 | P0 | 未完成 | 工作台最上方新增“新对话”按钮/对话框，支持像 Codex 一样围绕任务多轮对话 | 待开发 |
| 多轮任务会话面板 | P0 | 未完成 | 参考 Dify/Sim 成熟前端方案，承载消息流、上下文、工作流生成/编辑确认 | 待开发 |
| 空白工作流初始化 | P0 | 已完成 | 默认进入空白画布，不显示文字说明页阻挡画布 | http://localhost:3000 |
| 页面刷新保持当前子页面 | P0 | 已完成 | 刷新后保持当前模块和工作流，不跳回默认页 | http://localhost:3000 |

下一步：

- 补顶部”新对话”入口和多轮任务会话面板。
- 将 `apps/web/app/page.tsx` 继续拆分为更细的工作台组件，降低单文件复杂度。

## 2. 工作流画布

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| React Flow 画布 | P0 | 已完成 | 画布、节点、边基于 React Flow | `apps/web/app/page.tsx` |
| 节点拖拽移动 | P0 | 已完成 | 移动模式下节点可拖动调整位置 | http://localhost:3000 |
| 选择模式 | P0 | 已完成 | 支持选择节点和连线 | http://localhost:3000 |
| 手动连线 | P0 | 已完成 | 端点拖线连接两个节点 | http://localhost:3000 |
| 连线选中与删除 | P0 | 已完成 | 可单独删除边，不必删除节点 | http://localhost:3000 |
| 节点菜单 | P0 | 待修复 | 节点上方省略按钮的复制、删除、查看详情等操作当前失效，需恢复 | http://localhost:3000 |
| 节点重命名 | P0 | 已完成 | 支持修改节点名称 | http://localhost:3000 |
| 缩放与 Ctrl + 滚轮 | P0 | 已完成 | 支持按钮缩放和快捷缩放 | http://localhost:3000 |
| 全屏画布 | P0 | 已完成 | 支持全屏查看画布 | http://localhost:3000 |
| 撤销/前进按钮 | P0 | 待修复 | UI 已有但当前点击无效，需重新绑定 undo/redo store 并校验 | `apps/web/components/workflow/canvas-toolbar.tsx` |
| 保存工作流按钮 | P0 | 未完成 | 画布工具栏缺明确的手动保存入口，需保存当前节点、连线和配置 | 待开发 |
| 框选/批量操作 | P1 | 未完成 | 后续补批量选择、批量删除、批量移动 | 待开发 |

下一步：

- 修复撤销/前进按钮点击逻辑。
- 补画布“保存工作流”按钮。
- 恢复节点省略菜单里的复制、删除等操作。
- 补框选、快捷键、批量操作。

## 3. 节点库与节点配置

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 默认节点库 | P0 | 已完成 | 5 大类 30 个默认节点 | `apps/web/blocks/registry.ts` |
| 节点库折叠 | P0 | 已完成 | 折叠后画布扩大，按钮位置在顶部 | http://localhost:3000 |
| 节点拖拽添加 | P0 | 已完成 | 从节点库拖到画布添加 | http://localhost:3000 |
| 节点点击添加 | P0 | 已完成 | 点击节点库条目可添加到画布 | http://localhost:3000 |
| 节点库精简展示 | P0 | 已完成 | 只显示名称和图标，不显示长描述 | http://localhost:3000 |
| 点击节点进入配置 | P0 | 已完成 | 画布点击节点后右侧切到配置页 | http://localhost:3000 |
| schema 表单配置 | P0 | 已完成 | 按 subBlocks 渲染表单，不直接展示 JSON | `apps/web/components/workflow/node-panel.tsx` |
| 配置面板滚动 | P0 | 已完成 | 节点配置内容可滚动 | http://localhost:3000 |
| 上下游节点信息 | P1 | 部分完成 | 基础关系可显示，复杂选择器待优化 | `apps/web/components/workflow/node-panel.tsx` |
| 后端节点注册表 | P0 | 已完成 | 已有基础 NodeRegistry 和 NodeHandler，后续补前后端 schema 自动同步 | `backend/app/core/nodes/registry.py` |

下一步：

- 继续把后端 NodeRegistry 输出成前端可消费的节点 schema，避免“前端节点定义”和“后端执行能力”漂移。
- 配置表单继续补条件显隐、凭据选择、变量引用体验。

## 4. 工作流生成 Copilot

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 自然语言生成工作流 | P0 | 已完成 | 输入业务需求后生成节点和连线 | http://localhost:3000 |
| 生成过程动画 | P0 | 已完成 | 分析需求、规划节点、编排流程、连接节点、优化配置 | `apps/web/components/workspace/copilot-panel.tsx` |
| 生成后自动保存 | P0 | 已完成 | 生成结果保存到后端工作流状态 | `apps/web/app/page.tsx` |
| 生成错误处理 | P0 | 已完成 | 绕过 proxy 直连后端，长请求不再 502 HTML 崩溃 | `apps/web/app/page.tsx` |
| 增量编辑工作流 | P0 | 未完成 | 例如“加企业微信通知节点” | 待开发 |
| edit_workflow 工具协议 | P0 | 未完成 | 对标 Sim Copilot 的 add/edit/delete/insert | `doc/prd/v1.md` |
| Copilot 会话持久化 | P1 | 未完成 | 聊天记录和 checkpoint 待入库 | 待开发 |
| SSE 流式输出 | P1 | 未完成 | 后续实时显示生成过程和工具调用 | 待开发 |

下一步：

- 在执行引擎 P0-1/P0-2 后，补 edit_workflow 工具协议。

## 5. 工作流执行引擎

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 整流执行入口 | P0 | 部分完成 | 前端已有“运行流程”，后端可跑部分节点 | `backend/app/services/workflow_service.py` |
| 单节点执行 | P0 | 部分完成 | 前端已有“执行节点/调试节点”，后端支持 target node | `apps/web/app/page.tsx` |
| 激活边执行 | P0 | 部分完成 | 条件分支后只运行激活路径 | `backend/app/services/workflow_service.py` |
| skipped 步骤状态 | P0 | 已完成 | 前后端类型已支持 skipped | `apps/web/lib/workflows.ts` |
| P0 节点真实执行 | P0 | 部分完成 | LLM/条件/模板/变量等部分可用，HTTP/工具/集成仍需真实化 | `doc/tech/WORKFLOW_EXECUTION_ENGINE.md` |
| DAG 校验 | P0 | 部分完成 | 已校验缺失节点、重复 ID、孤儿边、环路、自连接、无 handler、开始/结束节点规则、条件/循环端口；动态端口细化待补 | `backend/app/core/workflow/planner.py` |
| NodeHandler 抽象 | P0 | 已完成 | 已拆出节点执行上下文、统一结果和处理器契约 | `backend/app/core/nodes/base.py` |
| NodeRegistry | P0 | 已完成 | 已注册当前 P0/P1 默认节点的后端处理器，缺 handler 会提前报错 | `backend/app/core/nodes/registry.py` |
| 运行记录落库 | P0 | 部分完成 | ORM、Repository、init.sql、Alembic 迁移、执行后写入和历史查询 API 已完成；前端日志面板绑定待补 | `backend/app/models/workflow_run.py`, `backend/app/repositories/workflow_run_repository.py` |
| 高可用执行 | P0 | 未完成 | Celery/Redis、取消、超时、重试、幂等、并发控制待补 | 待开发 |

详细排期：

- P0-1：执行核心抽象，已完成。
- P0-2：DAG 校验和执行计划，端口/入口基础规则已完成，动态端口细化待补。
- P0-3：运行记录落库，后端写入和查询 API 已完成，前端绑定待补。
- P0-4：P0 节点真实执行，2-3 天。
- P0-5：高可用执行，2-3 天。

详细方案见：`doc/tech/WORKFLOW_EXECUTION_ENGINE.md`

## 6. 模型配置

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 模型配置页面 | P0 | 已完成 | 风格已统一到当前工作台 | http://localhost:3000/settings/models |
| 读取配置 | P0 | 已完成 | 页面进入后加载后端真实配置 | `apps/web/app/settings/models/page.tsx` |
| 保存配置 | P0 | 已完成 | 保存后不会恢复默认值 | `backend/app/api/v1/model.py` |
| 测试连接 | P0 | 已完成 | 走后端真实测试接口 | `backend/app/services/model_service.py` |
| OpenAI-compatible provider | P0 | 已完成 | 支持兼容接口 | `backend/app/core/model/openai_provider.py` |
| 多 Provider 前端选择器 | P1 | 未完成 | 后续支持多模型服务商切换 | 待开发 |

下一步：

- 补 Provider 列表、默认模型选择、模型调用成本记录。

## 7. Agent 能力

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| Agent 列表接口 | P1 | 部分完成 | FastAPI 已有接口，定义仍偏静态 | `backend/app/api/v1/agent.py` |
| Agent 运行接口 | P1 | 部分完成 | 可运行原型，生产化记录待补 | `backend/app/services/agent_service.py` |
| Agent ORM + Repository | P1 | 未完成 | agents 表和仓储待补 | 待开发 |
| Agent 模板配置 | P1 | 未完成 | 输入表单、输出模板、模型选择待补 | 待开发 |
| Agent 运行历史 | P1 | 未完成 | agent_runs 待入库 | `backend/sql/init.sql` |

下一步：

- 等工作流执行记录模式稳定后，复用运行记录思路做 Agent 运行历史。

## 8. 插件与工具集成

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 插件节点外观 | P1 | 已完成 | 节点库已有 HTTP/API、企业微信、邮件等类型 | `apps/web/blocks/registry.ts` |
| 插件配置表单 | P1 | 部分完成 | schema 表单已支持，真实字段还需逐节点细化 | `apps/web/components/workflow/node-panel.tsx` |
| HTTP/API 真实执行 | P1 | 未完成 | 需要 timeout、headers、body、错误映射 | 待开发 |
| 企业微信/邮件真实执行 | P1 | 未完成 | 需要凭据管理和真实服务调用 | 待开发 |
| MCP 工具接入 | P2 | 未完成 | 后续接入外部 MCP server | 待开发 |
| 凭据管理 | P1 | 未完成 | 密钥不能明文放 workflow config | 待开发 |

下一步：

- 插件真实执行依赖 NodeHandler 和 credentials，排在执行引擎 P0-1/P0-3 之后。

## 9. 用户与工作区

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| 用户登录/注册 | P1 | 未完成 | MVP 当前未接入认证 | 待开发 |
| 工作区隔离 | P1 | 未完成 | 当前单工作区体验 | 待开发 |
| 团队协作 | P2 | 未完成 | 后续做团队成员和权限 | 待开发 |
| 用量统计 | P1 | 未完成 | 依赖运行记录和模型成本记录 | 待开发 |

下一步：

- 在执行记录和模型成本记录稳定后，再设计用户与计费模型。

## 10. 运维与部署

| 子功能 | 优先级 | 状态 | 说明 | 测试入口/文件 |
| :--- | :--- | :--- | :--- | :--- |
| Docker Compose | P1 | 部分完成 | nginx/web/api/worker/db/redis 已规划 | `docker/docker-compose.yaml` |
| 本地启动脚本 | P0 | 已完成 | 一键启停本地开发环境 | `dev.ps1`, `dev-stop.ps1` |
| 日志系统 | P0 | 已完成 | 按 api/service/model/db/error 分文件，北京时间 | `backend/app/libs/logging.py` |
| Alembic migration | P1 | 未完成 | 当前还依赖 init.sql，需补正式 migration | 待开发 |
| Celery worker | P0 | 未完成 | 高可用工作流执行依赖 worker | 待开发 |
| 可观测性 | P1 | 未完成 | 指标、告警、trace 待补 | 待开发 |

下一步：

- 执行引擎异步化时同步补 Celery worker 和运行状态可观测。

## 最近验证记录

| 项目 | 结果 |
| :--- | :--- |
| 前端 type-check | 通过 |
| FastAPI app 导入 | 通过 |
| 模型配置 DB 读写 | 通过 |
| 模型连接测试 | 通过 |
| 工作流生成 | 通过，nodes/edges 正确入库 |
| 工作流删除 | 通过，DB 级联删除 |
| auto-save 防护 | 通过，空画布不再覆盖 DB 数据 |
| generate 绕过 proxy 直连 | 通过，长请求不再 502 |
| workflow FK 修复 | 通过，edges 不再引用未入库 nodes |
| 工作流画布 UI | 最近已浏览器检查，右侧操作按钮不再重叠 |
| 页面刷新保持状态 | 通过，刷新后保持当前模块和工作流，无闪烁 |

## 当前优先开发顺序

1. **工作台/画布 P0 补齐**：顶部“新对话”、撤销/前进按钮修复、保存工作流按钮、节点省略菜单复制/删除恢复。
2. **P0-3 前端绑定**：日志面板读取真实 run/step 数据。
3. **P0-4 P0 节点真实执行**：LLM、HTTP、条件、变量、模板、Webhook。
4. **P0-5 高可用执行**：Celery、取消、超时、重试、幂等。
5. **P1 动态端口细化**：分类器动态分支、插件自定义输出端口、禁用节点策略。

## 后续原则

- 新业务 API 默认写在 `backend/app/api/v1`，不要继续扩展 Next Route Handlers。
- 前端继续使用 `/api/v1/*`，由 Next rewrites 代理到 FastAPI。
- 后端按 `api -> services -> repositories -> models` 分层。
- 新增数据库表时同步建 ORM、Repository 和 migration。
- 新增节点必须同步节点定义、前端 schema、后端 handler、运行测试。
- 文档、接口、页面都要保持 UTF-8 中文，避免乱码扩散。

## 本轮小结

- 前端：运行记录面板已经接到真实 API，等待后端本地库恢复可写后做最终浏览器复测。
- 后端：运行记录结构化字段和兼容建表逻辑已补，当前最该先验的是真实落库和历史查询闭环。
- 下一步优先级：先跑通“运行一次工作流 -> 落库 -> 读取历史 -> 面板展示”，再继续节点真实执行和高可用队列。

## 2026-06-15 当前状态

- 已验证：工作流 `wf_1781243075156` 真实执行成功，生成 `wfr_1781490656567`，5 个节点全部 succeeded。
- 已验证：后端运行记录已落库，run history 和 step detail API 都能读回结构化数据。
- 已验证：Next rewrite 能从 `localhost:3000/api/v1/...` 读取同一条真实运行记录。
- 已验证：前端 type-check、FastAPI 导入检查、后端结构化执行自测均通过。
- 未完成：浏览器自动化截图级验证因 Node REPL 资源路径错误暂未完成；需要人工在页面确认底部日志面板显示。
- 下一步：进入 P0 节点真实执行补强，优先 HTTP/API 节点、节点错误结构、timeout/retry。
## 2026-06-15 更新：运行日志节点级详情

- 前端已补齐底部运行日志的节点级详情交互：点击某个 step 后可查看该节点的输出、输入、错误和原始数据，不再只展示整条工作流的总览输出。
- 已按 Sim 交互继续收窄：日志区移除工作流总览列，默认展示当前工作流节点；节点详情改为字段化渲染，不再直接抛 JSON 文本给用户。
- 已验证：前端 type-check 通过，`localhost:3000` 返回 200，Next rewrite 运行记录接口返回 200。
- 仍需人工复测：浏览器自动化工具当前不可用，需在页面上点击运行日志里的节点，确认右侧详情随节点切换。
## 2026-06-15 新增需求：工作流级助手会话

| 需求 | 负责 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| 每个工作流独立助手会话 | 前端 + 后端 | P0 | 未完成 | 会话必须绑定 workflowId，切换工作流时隔离消息历史 |
| 会话/消息持久化 | 后端 | P0 | 部分完成 | conversations/messages 表、Repository、API 已完成 MVP，前端绑定和 memory 压缩待做 |
| 前端按 workflowId 加载会话 | 前端 | P0 | 未完成 | CopilotPanel 进入当前工作流时加载对应会话，不复用全局 conversationStore |
| 上下文压缩摘要 | 后端 | P1 | 未完成 | 长对话生成 summary，后续请求带 summary + 最近消息 |
| 工作流记忆 | 后端 | P1 | 未完成 | 保存业务目标、用户偏好、关键约束、已确认决策 |
| AI 生成可用性兜底 | 后端 | P0 | 部分完成 | 已有规则 fallback 和部分结构修复；还需生成后完整校验、修复、不可修复时模板兜底 |
| Sim Copilot 对标 | 前端 + 后端 | P0/P1 | 未完成 | 参考 Sim 的 workflow 级 chat、checkpoint、edit_workflow 工具调用 |

当前判断：原有“多轮任务会话 / Copilot 会话持久化”已经部分覆盖这个方向，但没有明确到工作流级隔离、上下文压缩、记忆和生成可用性兜底；现在升级为明确 P0/P1 排期。

## 2026-06-15 Agent 核心能力优先级调整

调研 Sim Agent 后，Agent 能力从 P1 上调为 P0。Agent 是 AI 生产工作流的核心运行时，不只是静态智能体页面。

新的优先级顺序：
1. 工作流级会话/消息持久化，按 workflowId 隔离。
2. NodeRegistry schema API，统一前端节点库、后端 handler、Copilot/Agent schema。
3. ToolRegistry MVP，统一工具 schema、执行器、参数校验、工具结果。
4. workflow edit tools，支持 add/edit/delete/connect/validate/preview/apply。
5. AgentRuntime MVP，支持 messages/model/tool loop/response format/tool trace。
6. Agent 节点接入工作流执行器。
7. Agent 运行日志和 toolCalls 可视化。
8. Copilot 从一次性生成 JSON 升级为 Agent 调用工具增量编辑工作流。

技术方案见：`doc/tech/AGENT_TECH_IMPLEMENTATION.md`

## 2026-06-15 更新：NodeRegistry schema API

| 模块 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 后端 NodeRegistry schema API | P0 | 部分完成 | 已提供 `/api/v1/workflows/node-schemas` 与单节点 schema 查询，前端尚未全量改接 |

当前已验证：
- uv/3.12 环境下后端 NodeRegistry 可返回 32 个默认节点定义。
- 节点 schema 路由已注册成功。
- schema 序列化已兼容 `subBlocks` / `handlerAvailable` 输出。

当前未完成：
- 前端节点库与节点配置仍有本地静态定义，尚未完全切到后端 schema。
- 动态端口、凭据字段、变量引用规则尚未进入统一 schema。

## 2026-06-15 更新：ToolRegistry MVP 阶段进度

| 模块 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 后端 ToolRegistry MVP | P0 | 部分完成 | 已有工具注册器、workflow tools、工具执行协议和基础 API；AgentRuntime 与真实 DB 闭环待补 |

当前已完成：
- 工具注册器骨架已落地。
- 首批 workflow tools 已落地。
- Agent tools 查询/调用 API 已落地。
- mutation 工具已支持 dryRun + workflowDiff 预览。

当前已验证：
- uv/3.12 环境下工具列表可正常构建。
- tools 路由已注册。
- 工具结果协议序列化正常。

当前未完成：
- 真实数据库落库闭环自测已完成，旧库 id 字段长度问题已做 Repository 级幂等修复。
- AgentRuntime MVP 已完成内存和真实 DB 最小闭环，但尚未正式接入 Agent 节点与 Copilot。
- 尚未扩展 plugin tools / MCP tools。

## 2026-06-16 更新：后端 AgentRuntime / ToolRegistry 测试闭环

| 模块 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 后端 ToolRegistry MVP | P0 | 已完成最小闭环 | 13 个 workflow tools 已通过内存和真实 DB 闭环测试 |
| 后端 AgentRuntime MVP | P0 | 部分完成 | 已通过内存和真实 DB 闭环测试，可调用 tools 修改工作流；AgentNodeHandler 已接入，Copilot 待改造 |

本轮验证：
- FastAPI 导入和 AgentRuntime 路由注册通过。
- ToolRegistry 注册、schema、内存闭环、真实 DB 闭环通过。
- AgentRuntime 内存闭环、真实 DB 闭环通过。

本轮修复：
- 修复旧库 `workflow_nodes/workflow_edges` 相关 id 字段仍为 `varchar(36)` 导致的保存失败，Repository 保存前会幂等扩容到 `VARCHAR(64)`。

当前未完成：
- Copilot 尚未改成 AgentRuntime + workflow tools 增量编辑。
- OpenAI function/tool calling 完整协议、tool trace 落库和前端展示待补。
- plugin tools / MCP tools 尚未接入 AgentRuntime。

## 2026-06-16 更新：Agent 节点接入 AgentRuntime

| 模块 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| Agent 节点执行 | P0 | 已完成后端最小闭环 | 工作流执行到 Agent 节点时会调用 AgentRuntime，并写回 toolCalls、tokens、structured、errors |
| Agent 工具调用 | P0 | 已完成最小闭环 | Agent 节点可在真实 DB session 下调用 workflow tools，已用 `list_nodes` 验证 |

本轮验证：
- Agent handler 注册检查通过。
- FastAPI 导入通过。
- Agent 节点内存执行闭环通过。
- Agent 节点真实 DB 执行闭环通过。
- Agent 节点调用 workflow tool 真实 DB 闭环通过。

当前未完成：
- Copilot 仍是一次性生成工作流，尚未切换到 AgentRuntime 增量编辑。
- Agent tool trace 前端展示还未优化。
- plugin tools / MCP tools 尚未接入。
