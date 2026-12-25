# edu_v1 可回流能力清单（只读梳理，2026-11-24）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 状态：**待评估/待执行**。本文件是只读梳理产物，本轮未改任何代码、未 checkout edu_v1 工作树。
> 事实源：远程只读引用 `origin/edu_v1`（`501c9408`），merge-base = `7125a588`（v1 HEAD, 2026-08-28）。
> 规模：相对 merge-base **421 提交 / 2125 文件 / +50.9 万行**；当前 v2 HEAD 为 `3121cbfc`。

## 0. 分档结论（先看这个）

| 档位 | 含义 | 代表能力 |
| :--- | :--- | :--- |
| **P0 通用底座/真 bugfix** | 与 edu 业务无关，v2 缺且直接受益，优先回流 | session_factory 幂等守卫、后台任务强引用、会话四态治理、文档预览服务、审计日志 append-only |
| **P1 高价值需配套** | 用户点名或价值高，但要带一串后端/迁移/技能包 | **侧边 PPT/课件预览**、模型用量与配额、知识详情改进 |
| **P2 edu 专属** | 绑死备课/Java/学生端业务，不建议回流 v2 | 听记硬件双模鉴权、伴学学情、题库复核、教材结构、教育技能包 |

## 1. P0 —— 通用底座与真 bugfix（建议优先做）

| # | 能力 | edu_v1 位置 / 提交 | 为什么值得回流 | 回流动作 |
| :-- | :--- | :--- | :--- | :--- |
| 1 | `session_factory.configure()` 幂等守卫 | `27ed7b4f`；`backend/app/db/session_factory.py` | poller 每周期重复 configure → 每分钟新建 engine 池 → idle 连接 15 分钟打满 `max_connections`。**v2 的 `configure()` 无守卫，同型风险存在** | 移植守卫（engine 已配置则复用）+ `test_session_factory.py` 38 行测试 |
| 2 | 后台任务持强引用工具 | `58c975df`；新增 `backend/app/libs/background_tasks.py` | asyncio 只对 Task 持弱引用，fire-and-forget 任务在 await 点被 GC 静默回收（无异常无日志），导致快照永久卡 `searching`。v2 也有 fire-and-forget 场景 | 新增 38 行 helper（`_BACKGROUND_TASKS` 集合 + done_callback 留痕），替换 `create_task` 调用点 |
| 3 | 会话四态治理（失败轮次落库 / 问答分域 / 角标） | `b84729a1`，热修 `88d4e1f7`、`e3bc718a`、`9cf1dc61`；`api/v1/conversation.py` + `frontend/features/conversations/*` | v2 侧边栏只有 pinned/replyStatus 缺失；edu 有「生成中/未回复/生成失败/正常」四态 + 失败轮次落库。三个热修分别修原生 SQL 列名 `metadata_`→`metadata`、Row 不可 Pydantic 序列化、React hook 错插事件函数致**发送静默失败** | 后端 `_collect_reply_status` 派生逻辑；前端 `sidebar-conversation-row.tsx` 四态角标；对照排查 v2 是否有同型 hook/序列化问题 |
| 4 | 文档预览服务（用户点名的侧边预览底座） | `backend/app/services/document_preview_service.py` + `api/v1/file.py:675` `/workspace/{id}/preview` | 同源只读预览：MD 走 markdown 渲染，HTML 走 sandbox iframe，PDF 走 blob + `#view=FitH`，Office（docx/pptx）用 LibreOffice 转 PDF。**v2 完全没有 content/preview 端点** | 移植 service + 端点 + 配置 `office_preview_command`；前端 `prep-preview-dialog.tsx` + `files.ts` 的 `content/preview` 路径 |
| 5 | 审计日志 append-only | `backend/migrations/versions/20260910_0062_make_audit_logs_append_only.py` | 数据库触发器禁止 audit_logs 的 UPDATE/DELETE，安全加固；v2 审计表可篡改 | 重新编号迁移后移植（注意 revision id 与依赖链要重排） |
| 6 | 知识库 VLM 图注路由 + 截断修复 | `f0f4383c` | `caption_model` 配置化路由、`max_tokens` 截断修复、截断 JSON 抢救（存量回填 63/65） | 按 v2 知识库现状挑选移植 |
| 7 | 日志时间戳带北京时间 | `b9fdb562` | JSON 日志 `+08:00` 时区，便于国内排障 | 小改动 |
| 8 | Markdown 代码块复制按钮 + 非安全上下文降级 | `frontend/components/ui/markdown.tsx` | `navigator.clipboard` 不存在时回退 `execCommand`；v2 无复制按钮 | 小改动，前端通用 |
| 9 | Composer 发送/停止两态按钮 + 草稿持久化 + 审批选择器可编辑 | `chat-view.tsx`（发送按钮只看输入点亮，生成期间另设停止键；`draftStorageKey` 300ms 防抖；审批菜单去掉 `disabled={generating}`）、`use-agent-approval-controller.ts`（防重提交 ref） | 纯前端 quick-win，零后端依赖；解决「生成中无法停止/无法改审批」体验痛点 | **纯前端直接搬** |
| 10 | 图标静态 PNG → lucide 图标 | `sidebar-conversation-row/group.tsx`、`chat-view.tsx`、`chat-shared.tsx`、`copilot-panel.tsx` 等 | 去掉 `/home-ui/*.png` 依赖，视觉统一；纯前端 | **纯前端直接搬** |
| 11 | 文件 Office 二进制分类修正 | `frontend/features/files/model/files.ts`（`getFileKind`/`isEditable`/`isPreviewableFile`） | openxml mime 含子串 `xml`，原逻辑把 docx/pptx 误判为「数据」、误出编辑按钮、点编辑后 utf-8 解码失败 | **纯前端直接搬**（建议与 P0#4 预览一起做） |

## 2. P1 —— 高价值但需成套配套

### 2.1 侧边 PPT/课件产物预览（用户点名，重点）

用户在主页面侧边看到的「PPT 文件生成预览」不是单个组件，是一整条链：

| 层 | edu_v1 文件 | 说明 |
| :--- | :--- | :--- |
| 侧边容器 | `frontend/app/page.tsx` | 检测对话中 `preparation_*`/`presentation_*` 工具活动 → 浮出 `<aside className="prepContextRail">`；`prepRailDismissed` 自动展开逻辑 |
| 活动识别 | `frontend/features/conversations/model/prep-activity.ts` | `countPrepToolActivities` / `latestPresentationArtifactId` / `messageHasPrepActivity` |
| 产物面板 | `frontend/features/prep/components/prep-artifact-panel.tsx` | 会议优先两级结构；无备课会议时回退文件库分组视图；内嵌下面两个预览 |
| 生成中预览 | `frontend/features/prep/components/midgen-preview-card.tsx` + `hooks/use-midgen-preview.ts` | iframe 实时看草稿；靠 `X-Preview-Status: building` 决定可见性；工具活动计数变化即秒级刷新，12s 轮询兜底 |
| 文件预览 | `frontend/features/files/components/prep-preview-dialog.tsx` | MD/HTML/PDF 内嵌，Office 下载引导 |
| 文件分域 | `frontend/features/files/model/files.ts` | `originFilters` / `prepKindMeta` / `groupPrepFiles` / `isPreviewableFile` |
| 会议/任务 API | `frontend/features/prep/api/prep.ts` + `backend/app/api/v1/lesson_prep.py` | meetings / materials / transcript / tasks / events / revisions 共 20+ 端点 |
| PPT 生成引擎 | `backend/app/core/agent/tools/presentation.py`（75 处工具注册）+ `preparation_agent.py` | outline→slides_write→finalize→render 增量链路 |
| PPT 服务群 | `backend/app/services/pptx_*.py`（30+ 文件） | 版式/公式 OMML/几何 QA/视觉评审/渲染管线/H5/主题抽取 |
| Node 渲染 | `backend/pptx_worker/`（render.js / recipes.js） | PPTX 渲染 worker |
| 迁移 | `0058/0059/0060/0065/0066/0067/0068/0073/0074/0075` | preparation artifacts / presentation artifacts / prep domain / prep meeting / materials / 教材图片 |

**判断**：完整 PPTX 生成是重资产产品线（v2 只有 docx 生成，无 pptx/courseware 工具）。若目标是「侧边能看到 PPT 预览」的体验，可拆两步：
1. 先回流 **P0#4 文档预览底座 + 前端预览壳**（MD/HTML/PDF 立即可用，pptx 走下载引导）；
2. PPTX 生成引擎单独评估是否整套移植（涉及 30+ 服务 + Node worker + 教育内容技能包，不是一次 cherry-pick 能完成）。

### 2.2 模型用量与配额

| 层 | edu_v1 文件 |
| :--- | :--- |
| 用量记录 Provider 装饰器 | `backend/app/core/model/usage_recording.py`（380 行；流式/非流式 usage 捕获、fail-open、配额预检挂点） |
| 用量服务 | `backend/app/services/model_usage_service.py`、`model_usage_quota_service.py` |
| API | `backend/app/api/v1/model_usage.py`（含 `/quota-status`），`main.py:343` 注册 |
| 迁移 | `0079/0080/0081`（usage records / quotas / 用户月度成本） |
| 前端 | `frontend/features/model-settings/api/usage.ts`、`components/usage-panel.tsx`、`conversations/hooks/use-quota-status.ts`（80% warn / 100% exceeded，5 分钟轮询） |

v2 有 `observe_model_usage` 打点但无落库/限额/告警闭环。通用性强，但改动面较大（Provider 工厂出口 + 3 张表 + 前端面板）。

### 2.3 其它 P1

- 文件域多工作区绑定修复、归属显示用户名兜底、超额失败落库可读原因（`f71f4732`、`1fc3b90a`、`fdb42fda`）。
- 知识详情页改进：`frontend/features/knowledge/*` + knowledge API，约 2700 行 diff（需评估 v2 是否已有等价实现）。
- 文件批量删除 + 409 `impactHash` 二次确认弹窗：`files-options.tsx`、`use-files-controller.ts`、`files/api/files.ts`（`batchDeleteFiles` 带 `expectedImpactHash`），需后端 `file.py` 配合 → 强通用，建议纳入 P1。
- 文件分页 + 归属过滤：`files.tsx`、`use-files-controller.ts`、`files/model/files.ts`（新增 page/pageSize/total、归属过滤器）→ 强通用。
- 生成文件卡片增强（版本谱系去重，仅展示每个 versionGroup 最新文件，加预览按钮）：`files-list.tsx` → 强通用。
- 附件上传增加工作区校验：`chat-shared.tsx` 的 `uploadAttachment`（传 `workspaceId`，后端校验附件归属）→ 通用 + 安全。

## 3. P2 —— edu 业务专属（不建议回流 v2）

| 能力域 | edu_v1 位置 | 专属原因 |
| :--- | :--- | :--- |
| AI 听记 / 硬件域 | `api/v1/listening*.py`、`hardware_*.py`、`frontend/features/listening/*`（14 文件）、迁移 `0054-0057/0087-0089` | Java 令牌双模鉴权、设备绑定/指令幂等、ASR 热词——绑死备课前端 + Java worker |
| 学生伴学 / 学情洞察 | `api/v1/tutoring*.py`、`tutoring_agent.py`、迁移 `0063/0076-0078/0091/0092` | B17 问答学情、多课时汇总、题库——学生端契约 |
| 教材结构 / 图片 | 迁移 `0064/0074/0075` | 教材接地，edu 数据模型 |
| 内置技能包 | `backend/builtin_skills/ppt-master/`、`teacher-presentation/` | 教学内容资产（配色参考图、质量 rubric），v2 只需 `rpa-browser` + `skill-creator` |
| 课件质量门禁 | `pptx_geometry_qa` / `pptx_visual_judge` / `pptx_semantic_review` 等 | 与 edu 课件教学场景强绑定 |
| 备课会议流程（会议/资料/逐字稿/任务/版本/revision） | `lesson_prep.py` 20+ 端点、`frontend/features/prep/*` | 教师备课领域契约，v2 无此业务域 |
| 课件主题/元素编辑弹窗 | `courseware-theme-dialog.tsx`、`courseware-element-dialog.tsx`、`courseware/api/courseware.ts` | 依赖 presentation 工具链与备课业务 |

## 4. 回流实施注意事项（必读）

1. **迁移链实测：3 head + 断链（合并硬阻断 / 回流前置条件）**——静态解析全部迁移文件的 revision/down_revision：
   - `v2`：58 个文件，HEADS = [`20260716_0001`, `20261112_0068`]，**无断链**。
   - `origin/edu_v1`：81 个文件，HEADS = [`20260716_0001`, `20261113_0089`, `20261121_0092`]，**DANGLING = [`20261119_0090`]**。
   - `20261119_0091_context_knowledge_overview.py` 的 down_revision 指向 `20261119_0090`，但全树无 0090 文件；`0092_qa_scope_domains` 又挂在 0091 上 → companion 链（0091/0092）祖先缺失，硬件链止于 0089，两链互不相接。
   - 编号错位：v2 已有 `20261112_0068`，edu 另有 `20261014_0068_prep_v53_contract`（同尾号不同 ID、不同链）。
   - **结论**：绝不能整段 cherry-pick 迁移。P1#模型用量（0079/0080/0081）等单独移植时，必须把 `down_revision` 重新接到 v2 的 head `20261112_0068`；若走整体合并，需先决策 merge 节点并补回 0090，否则 `alembic heads` 多 head、`upgrade head` 行为不确定。
2. **命名规范**：v2 已做「去上游化」重命名（`langgraph_runtime.py`→`graph_runtime.py` 等 40 文件）。edu 分支若仍保留旧命名，回流时按 v2 的命名落地，不要把旧名字带回来。
3. **分支纪律**：edu_v1 在另一个项目/工作树开发；本会话只做只读梳理，回流动作需在 v2 分支显式执行并各自跑测试。
4. **证据纪律**：edu 台账自称完成的能力以代码+提交为准；本清单只列有 commit 佐证的项。
5. **验证基线**：回流每项至少跑对应后端单测 + 前端 type-check；P1 大件需真实链路验证后再标完成。

## 5. 建议执行顺序

1. P0#1 session_factory 幂等守卫（最小改动、真实故障风险）
2. P0#2 后台任务强引用（同上）
3. P0#3 会话四态治理（体验 + 顺带排查 v2 同型 bug）
4. P0#4 文档预览服务 + 前端预览壳（用户点名的「侧边预览」先落地可见部分）
5. P0#5~8 安全/日志/前端小改进打包
6. P1 模型用量与配额（单独迭代）
7. P1 PPTX 生成引擎（单独立项，评估工作量后决定）
