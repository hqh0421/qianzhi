# 上下文压缩口径对照结论（19/FR-2 / 18/FR-11 落地）

> 文档版本 v1.0｜对应需求：[模块 19 · FR-2](../../prd/modules/19-framework-harness-alignment.md)｜更新时间：2026-11-18｜上级入口：[内核稳定性路线](AGENT_KERNEL_STABILITY_ROADMAP.md)

对照对象（2026-11-18 调研）：Deep Agents SDK context management（offload/summarize/filesystem）、Pi harness compaction（含 fork-from）、Claude Code 类终端 agent 实践、dsh 重复压缩反面案例。口径以「公开文档与社区共识」为准，不引其代码（延续 18 模块零上游纪律）。

## 逐条对照（主流口径 × 千智现状）

| # | 主流口径 | 千智现状 | 结论 |
|---|----------|----------|------|
| 1 | 阈值主动触发（0.75~0.9 预算比） | `agent_harness_compaction_ratio=0.8` → `input_token_budget(context_window, max_tokens, ratio)`，超预算才裁剪、不做渐变 | ✅ 在主流带内；参数保持 0.8 不动 |
| 2 | 近期轮保留原文，旧轮激进压缩 | `SummarizationMiddleware(keep_tail=8)`：尾部 8 条原文保留，早期轮工具结果抽录（digest_chars 摘录 + 「用更窄参数重调工具」指引） | ✅ 结构一致（近真旧压 + 工具输出先压） |
| 3 | 结构化状态（目标/决策/文件路径）跨压缩保留 | todos/计划/计数走 state 通道（不进消息），压缩只动报文层消息；system 提示词不落状态 | ✅ 压缩不触碰状态通道 |
| 4 | 「有进步」护栏：压缩后无进展不得反复触发（dsh 反面案例） | 压缩在报文层（before_model），停滞检测在预算层（`detect_stagnation`：同参重复 3 次即停）——压缩导致的重复回答由停滞检测兜底终止 | ✅ 间接覆盖；量化口径（压缩后步数对比窗口）登记为【待确认】，随 v2.8 观测数据定基线 |
| 5 | fork-from 历史（从指定消息分叉压缩） | 无此机制 | ⚠️ 列 v2.9+ 改善清单（长会话回溯场景价值，非本轮） |
| 6 | offload 到文件系统（Deep Agents 口径） | 文件类工具天然落盘（文件资产域），大工具结果走摘要 + 重调指引 | ✅ 等效覆盖（不经压缩层） |

## 参数登记（现状即结论）

- `agent_harness_compaction_ratio = 0.8`（阈值比，主流带内，不动）
- `SummarizationMiddleware(keep_tail=8, digest_chars=160, max_digest_chars=3000, min_dropped=2)`（近真旧压结构，不动）
- `agent_harness_tool_result_max_chars`（工具结果截断，与压缩层互补，不动）

**结论：核心四条全部达标，参数无需调整**；改善项只有 fork-from 历史（v2.9+，随长会话场景排期）。18/FR-11 的「参数口径结论」以本文档为交付物。

## 18/FR-11 v3.0 复证记录（V30-WP-18-4，2026-12-09）

v3.0 基线上的逐条复证（H03 行为级收口合入后）：

- **复证范围**：6 条主流口径对照 + 3 项参数登记（ratio=0.8 / keep_tail=8 / digest 封顶三值）逐条核对；
- **复证方式**：`tests/test_harness_compaction.py`（14 项既有行为回归 + H03 收口新增「长会话不超窗」端到端与 tool pair 完整性用例）全绿（全量 1556 passed 在案）；参数登记值逐项未变（ratio=0.8、keep_tail=8、digest_chars=160/max_digest_chars=3000/min_dropped=2）；
- **结论**：无增补、不出 v1.1——18/FR-11 维持"以本文档为交付物"（随 19/FR-2 于 v2.10.0 闭环）的认定；v3.0 仅行为级复证，架构零改动；
- **遗留观测项**（不变）：第 4 条量化口径（压缩后步数对比窗口）仍随生产观测定基线；fork-from 历史仍列改善清单。

（映射表 §3 18/FR-11 状态行同步回填：待评估 → 已复证）
