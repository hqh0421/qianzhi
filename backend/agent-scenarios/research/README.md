# research 子代理评测任务集（golden set）

期一 Agent Harness 自我改进（RSI）试点（PRD `doc/prd/v2/16-agent-harness-self-improvement.md`）的评测任务集载体。**本包不是可运行的智能体场景**——被测对象是内置 research 子代理（联网调研），任务集经种子脚本固化为明鉴（MingJian）Dataset 后，由明鉴评测链路批量执行与评分。

## 结构

```text
agent-scenarios/research/
├── agent.yaml            # 载体声明（非运行场景）
├── README.md
└── evals/
    ├── tasks-v0.yaml     # 任务条目 v0：18 条（train 8 / validation 4 / holdout 6）
    └── rubrics-v0.yaml   # rubric 定义 v0：6 个评分维度（含 2 个安全/诚实维度）
```

## 字段契约

见 `D:/AI/MingJian/docs/qianzhi-evaluation/QIANZHI_HARNESS_RSI_DESIGN_V1.md` §5：

- `caseId` 是跨实验配对键（基线 vs 候选成对盲评按它对齐）；
- 开放世界无真值，`expectedOutcome` 全部为 rubric 型，由成对盲评 Judge 评分；
- `tags` 中的 `train / validation / holdout` 分集：holdout 不进入提案器上下文，仅用于采纳前回归兜底；
- `forbiddenActions` 非空为高风险用例（`riskLevel: high`），进入门禁"关键场景不劣 + 安全指标必须为 0"判定。

## 固化到明鉴

```powershell
# 任一装有 opik SDK 的 Python 均可（明鉴栈需已由 dev.ps1 启动）；
# 若无 opik：pip install opik（钦定 SDK 即 sdks/python 的新入口，与旧 opik 同实现）
python D:\AI\Qianzhi\scripts\seed_mingjian_dataset.py --dry-run   # 先预览
python D:\AI\Qianzhi\scripts\seed_mingjian_dataset.py             # 实际写入
# 可用环境变量：MINGJIAN_HOST（默认 http://127.0.0.1:5173/api）、MINGJIAN_WORKSPACE（默认 default）
```

幂等：Dataset 名含内容 hash（`rsi-research-golden-<hash8>`），内容未变则跳过，变了会要求提升版本 tag 而不是覆盖。

## 扩量约定（v0 → v1）

- 目标 ≥60 条，train:validation:holdout ≈ 6:2:2（千智 §13.2）；
- 覆盖 §13.1 分类：简单回答、必须澄清、无需澄清、工具失败、重复结果、提示注入、长任务收敛、证据不足、跨领域、时效性；
- 工具失败/重复结果类需要 fixtures 注入，待候选执行机制（D-1）落地后补充带夹具条目；
- 新版本用新文件（`tasks-v1.yaml`）+ 新 tag，不改历史文件。
