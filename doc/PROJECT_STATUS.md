# 千智项目进度总览

更新时间：2026-06-18

对应 PRD：`doc/prd/v1.md`  
当前阶段：MVP 已跑通，进入“对齐 Sim Copilot 生产化逻辑 + 工作流核心能力补齐”阶段。

## 文档维护规则

- `doc/PROJECT_STATUS.md`：项目总台账，只记录模块级状态、前后端分工和当前优先级。
- `doc/FRONTEND_PROGRESS.md`：前端细节台账，小功能迭代完成后优先更新这里。
- `doc/BACKEND_PROGRESS.md`：后端细节台账，小功能迭代完成后优先更新这里。
- `doc/prd/v1.md`：产品需求基线，只在需求边界、优先级或产品定位变化时更新。
- `doc/tech/*`：技术专题文档，执行引擎、节点体系、Agent、Copilot 对齐方案放这里。

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始或只有文档规划 |
| 待验证 | 已开发，需要用户重点测试 |

## 当前开发基线

```text
前端：Next.js + React + TypeScript
后端：Python 3.12 + FastAPI
数据：PostgreSQL + SQLAlchemy + Alembic
任务：Redis + Celery（规划中）
部署：Docker Compose
架构：Controller -> Service -> Repository -> Model
```

本地入口：

- 前端工作台：http://localhost:3000
- 模型配置：http://localhost:3000/settings/models
- FastAPI：http://localhost:8000
- FastAPI 文档：http://localhost:8000/docs

## 模块总览

| 模块 | 责任 | 优先级 | 状态 | 当前判断 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 工作台外壳 | 前端 | P0 | 部分完成 | 中文工作台、工作流列表、模型配置入口可用；新对话/多轮任务入口待补 |
| 2. 工作流画布 | 前端 | P0 | 部分完成 | 节点、连线、缩放、拖拽、选择、节点配置可用；撤销/前进和批量操作待补 |
| 3. 节点库与配置 | 前端 + 后端 | P0 | 部分完成 | 前端节点库和 schema 表单可用；需要彻底统一后端 NodeRegistry schema |
| 4. Copilot 工作流生成/编辑 | 前端 + 后端 | P0 | 部分完成 | 增量编辑 MVP 已打通；下一步对齐 Sim 的会话、工具调用、edit_workflow |
| 5. AgentRuntime | 后端 | P0 | 部分完成 | 可调用 workflow tools 修改工作流；还缺 LLM tool planner、多步循环、memory |
| 6. 工作流执行引擎 | 后端 | P0 | 部分完成 | 部分节点真实执行，run/step 记录已具备；异步、重试、取消待补 |
| 7. 运行日志 | 前端 + 后端 | P0 | 部分完成 | 节点级日志和输入输出详情已有；展示样式还需继续优化 |
| 8. 模型配置 | 前端 + 后端 | P0 | 已完成 | 保存、加载、测试连接和后端 API 已打通 |
| 9. 插件与工具集成 | 前端 + 后端 | P1 | 部分完成 | 外观和配置表单有基础；真实 credentials、MCP、插件执行待补 |
| 10. 用户与工作区 | 前端 + 后端 | P1 | 未完成 | 登录、租户、权限、用量统计待规划开发 |
| 11. 配置体系与密钥管理 | 后端 + 运维 | P0 | 部分完成 | 启动配置已修复；后续按 Sim 分层，env 管系统配置，DB 加密管用户/插件密钥 |

## 前后端分工

### 前端

| 模块 | 优先级 | 状态 | 当前任务 | 依赖 |
| :--- | :--- | :--- | :--- | :--- |
| Copilot 会话 UI | P0 | 部分完成 | 按 workflowId 加载后端历史消息，展示 toolCalls/workflowDiff 详情 | 后端 conversation API |
| 变更预览/确认 | P0 | 未完成 | 展示 Copilot 建议变更，支持确认/取消 | 后端 dryRun/apply |
| 工作流画布 | P0 | 部分完成 | 补撤销/前进、保存、节点菜单、批量操作 | 无 |
| 节点配置 | P0 | 部分完成 | 继续优化 schema 表单、变量引用、凭据选择 | 后端 NodeRegistry schema |
| 运行日志 | P0 | 部分完成 | 继续对齐 Sim 的节点输出渲染，不直接抛 JSON | 后端 step detail |

### 后端

| 模块 | 优先级 | 状态 | 当前任务 | 输出给前端 |
| :--- | :--- | :--- | :--- | :--- |
| Copilot 会话上下文 | P0 | 部分完成 | 每个 workflow 独立会话，AgentRuntime 注入历史消息 | conversationId、messages |
| LLM Tool Planner | P0 | 未完成 | 模型基于工具 schema 规划 toolCalls，规则 planner 仅兜底 | toolCalls、assistant content |
| edit_workflow 工具 | P0 | 部分完成 | 从单节点插入升级为 operation 引擎 | workflowDiff、lint、errors |
| Workflow Lint | P0 | 部分完成 | 校验并修复 AI 生成/编辑后的 workflow | 用户可读错误和建议 |
| AgentRuntime | P0 | 部分完成 | 多步 tool loop、tool result 回灌、trace | tool trace |
| 执行引擎 | P0 | 部分完成 | 节点真实执行、错误结构、timeout/retry | run/step 数据 |
| 配置体系 | P0 | 部分完成 | 梳理 env / DB / public 配置边界，模型 BYOK 和插件凭据加密 | 脱敏配置、凭据引用 |

## 当前优先级排序

当前主线切换为“Sim Copilot 生产化对齐”，按小模块逐个交付：

1. **文档和编码修复**：修复乱码文档、修复后端 Copilot 中文 prompt/错误提示乱码。
2. **Copilot 会话上下文闭环**：按 workflowId 加载历史消息并注入 AgentRuntime。
3. **LLM Tool Planner**：让模型基于工具 schema 输出 toolCalls，规则 planner 只做 fallback。
4. **Sim 风格 `edit_workflow` 工具**：支持 add/edit/delete/connect/disconnect/update/validate operations。
5. **Workflow Lint 与可用性兜底**：编辑后校验、自动修复可修项、返回用户可读错误。
6. **变更预览与确认**：`apply=false` dryRun，确认后 apply。
7. **SSE / checkpoint / resume**：在同步多步循环稳定后再做。
8. **配置体系与密钥管理对齐 Sim**：系统配置走 env，用户模型 Key / 插件凭据走 DB 加密。

详细方案见：`doc/tech/SIM_COPILOT_ALIGNMENT.md`
配置方案见：`doc/tech/CONFIGURATION_STRATEGY.md`

## 最近验证记录

| 项目 | 结果 |
| :--- | :--- |
| 前端 type-check | 通过 |
| FastAPI app 导入 | 通过 |
| Copilot 增量编辑后端 MVP | 通过 |
| Copilot 增量编辑前端接入 | 通过浏览器手测 |
| 工作流 run/step 记录 | 已具备后端查询能力 |
| 日志节点级详情 | 已有基础，样式仍需优化 |

## 当前已知问题

| 问题 | 优先级 | 处理方式 |
| :--- | :--- | :--- |
| 部分文档和后端中文字符串出现乱码 | P0 | 本轮先修文档，下一步修后端代码 |
| Copilot planner 仍是规则兜底 | P0 | 下一步做 LLM tool planner |
| 前端还未加载后端历史会话 | P0 | 会话上下文闭环一起做 |
| `edit_workflow` 不是完整 operation 引擎 | P0 | 按 Sim 拆模块实现 |
| 日志详情渲染仍偏工程化 | P1 | 后续继续对齐 Sim 的字段化展示 |
| 配置体系尚未完全对齐 Sim | P0 | 已记录方案；后续做 API Key 加密、Credentials 表、BYOK 改造 |

## 后续原则

- 新业务 API 默认写在 `backend/app/api/v1`，不继续扩大 Next Route Handlers。
- 前端继续使用 `/api/v1/*`，由 Next rewrites 代理到 FastAPI。
- 后端坚持 `api -> services -> repositories -> models` 分层。
- Agent/Copilot 相关代码必须模块化，避免把 planner、memory、tool loop 都堆到一个文件。
- 新增节点必须同步节点定义、前端 schema、后端 handler、运行测试。
- 文档、接口、页面都保持 UTF-8 中文，避免乱码扩散。

## 2026-06-21：前端 API 配置层对齐 Dify 架构

### 本轮完成
- `lib/api-config.ts` 清理：`publicApiUrl()` 改为返回相对路径，前端统一走 Next.js rewrite 代理
- `lib/api.ts` 新增：对齐 Dify `service/base.ts`，封装 `apiGet/apiPost/apiPut/apiDelete/apiSsePost`
- 迁移 `page.tsx`、`stores/execution.ts`、`lib/workflows.ts` 共 9 处 `fetch(publicApiUrl(...))` 调用
- 修复 `model-providers/test/route.ts` 硬编码 URL

### 架构原则（新增）
- 前端 API 调用统一通过 `lib/api.ts` 的 `apiGet/apiPost/apiPut/apiDelete`，不再直接写 `fetch`
- `publicApiUrl()` 返回相对路径（`/api/v1/xxx`），通过 Next.js rewrite 代理到后端
- `backendApiUrl()` 仅在 API route 服务端调后端时使用

## 2026-06-23��֪ʶ��ģ��״̬����

### ֪ʶ�� / RAG

| ģ�� | ���� | ���ȼ� | ��ǰ״̬ | ˵�� |
| :--- | :--- | :--- | :--- | :--- |
| ֪ʶ�� CRUD | ��� + ǰ�� | P0 | ����� | �ɴ������鿴�����¡�ɾ��֪ʶ�� |
| �ĵ��ϴ����ֶ�¼�� | ��� + ǰ�� | P0 | ����� | �ϴ��ļ��� MinIO���ֶ�¼��ֱд�ĵ��� |
| �첽���� | ��� | P0 | ����� | Celery ������������з֡�����������д״̬ |
| �����洢 | ��� | P0 | ����� | ÿ֪ʶ��һ�� PgVector ������ά�ȱ��� |
| �����ٻ� | ��� + ǰ�� | P0 | ����� | ֧�� `semantic_search` / `hybrid_search` |
| �ĵ�ɾ������ | ��� | P0 | ����� | ��ͬ��ɾ�� chunk��������¼��MinIO �ļ� |
| ��ѯ��־��� | ��� | P1 | δ��� | `knowledge_queries` �ѽ�ģ��������δд�� |
| �Զ��崦������ | ��� + ǰ�� | P1 | δ��� | `knowledge_process_rules` �ѽ�ģ����δ����ʵ���з� |
| ����ģ�� | ��� | P1 | δ��� | ��ǰ���ٻأ�û�� rerank |

### ������Ŀ���仯

- ֪ʶ���ϴ��������л�Ϊ MinIO���Ա��ؿ����������������Ѷ��롣
- ֪ʶ������ҳ�Ѿ߱��ϴ����Զ�ˢ��״̬�������û�����Ҫ�ֶ�ˢ��ҳ�档
- ɾ���ϴ��ĵ���������������������޸���֪ʶ��ɾ����·�ӡ�ɾ�ĵ���¼������Ϊ��ɾҵ���¼ + ɾ���� + ɾ�����ļ�����
- ֪ʶ�⵱ǰ�Ѿ���ԭ��̬���롰�ɳ����������Ľ׶Σ������ص㲻�����ٶѹ��ܣ����ǲ���ѯ��־���зֹ������á����źͿɹ۲��ԡ�

### ֪ʶ������ܹ�����

- ��ȷ�Ϻ�����Ҫ��֪ʶ���������͹ؼ��ʱ��ӡ�ÿ֪ʶ��һ�ű�������Ϊͳһ�ܱ�������
- ������ǰ�Ѽ�¼�������ڱ�����أ����ȼ��������֪ʶ�⹦���ȶ�������ǰ�Ĵ洢�ܹ������׶Ρ�

## 2026-06-23：知识库基线确认

- 知识库模块本轮已达到可持续迭代状态，当前版本作为正式基线。
- 当前基线覆盖后端、对象存储、异步索引、检索、文档删除、知识库删除以及前端状态刷新。
- 后续项目推进中，知识库相关需求默认在该基线上增量开发，不再继续保留旧上传方案或临时分叉实现。
