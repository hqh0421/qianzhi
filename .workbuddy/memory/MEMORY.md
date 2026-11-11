# Qianzhi 项目长期约定

## 分支分工（2026-11-11 用户明确）
- 当前项目/会话**只负责 `v2` 分支**（工作区 `D:\AI\Qianzhi`，跟踪 `origin/v2`）。
- `edu_v1` 分支在**另一个项目**开发（本机工作树 `D:\AI\Qianzhi-edu_v1`）。本会话不跟踪其进度、不 pull、不编辑、不汇报待办；仅在用户明确问起时做只读说明。
- 因此 2026-11-11 提出的「拉平 edu_v1 落后 94 个提交」建议已撤回，不再执行。

## 版本与需求事实源
- `doc/product/00-版本与需求映射.md` 是版本映射唯一事实源；发版纪律见 `omc/references/release-versioning.md`。
- 模块 PRD 在 `doc/prd/v2/`，未闭环专项台账在 `doc/progress/`；状态一律以文档+代码+测试为准，不在本文件保存易变状态快照。
- V2 当前主线为模块 16（Agent Harness 自我改进 / RSI 期一），后续版本按映射表排期。

## 产品原则（2026-11-11 用户明确）
- **后端一键编排、客户尽量少感知，把引擎做强**：复杂链路（任务集、基线、候选、盲评、报告）收在后端，前端只留最少决定；人工闸门只落在采纳/发布，不落在中间步骤。
- 不编造证据：提案必须基于真实基线 run；基线全绿直接给「无需优化」，过半失败判环境故障并留痕。
- 声称完成必须有本次实跑证据；真实模型/Celery/PostgreSQL/明鉴栈联调未跑时，状态只能写「代码已落地、未端到端验证」。

## 环境
- 远程 `git@gitee.com:xiaohuanghexiaofu/qianzhi.git`；`origin/HEAD` 仍指 `origin/v1`，但本会话不跟 v1/edu_v1。
- `backend/.venv` 已装 pytest / pytest-asyncio / ruff；**缺 `langgraph` 等生产依赖**，`import app.main` 会失败，全量后端套件不能直接在此环境跑。
