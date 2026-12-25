# 进度文档索引

> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

更新时间：2026-08-24

`docs/progress/` 只保留项目总览和仍未完成的专项台账。已完成专项不保存逐日开发流水，其最终结论同步到[项目进度总览](PROJECT_STATUS.md)，实现细节归入 `docs/tech/`，产品边界归入 `docs/prd/`。

## 当前入口

| 文档 | 状态 | 关注点 |
| :--- | :--- | :--- |
| [项目进度总览](PROJECT_STATUS.md) | V1 已封板，V2 待推进 | 唯一跨模块状态、V1 验收证据和 V2 承接范围 |
| [Agent 运行时收敛（只留 Native）](AGENT_RUNTIME_CONVERGENCE_TODO.md) | 待执行 | 对话链路收敛 native-only、Native 补委派 max_steps、Legacy 退场分步清单 |
| [edu_v1 可回流能力清单](EDU_V1_BACKFLOW_CANDIDATES.md) | 待评估 | 只读梳理 421 提交差异，按 P0 通用底座/P1 重配套/P2 edu 专属分档 |
| [edu_v1 回流排期与验收](EDU_V1_BACKFLOW_SCHEDULE.md) | 待拍板 | 真实 diff 核实后的批次排期、直接迁移/改逻辑判定与逐项验收标准 |
| [Agent 对齐 LangChain 系列](AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md) | 进行中 | 24 项能力矩阵、实施程度、真实稳定性门槛与逐批闭环 |
| [用户管理](USER_MANAGEMENT_PROGRESS.md) | 继续推进 | ToB 权限、安全运营、对象存储授权和用量治理 |
| [工作流生产化](WORKFLOW_PRODUCTION_PROGRESS.md) | 继续推进 | 持久调度、跨实例恢复、事务、幂等、版本和生产验证 |
| [RAG](RAG_PROGRESS.md) | 继续推进 | 解析质量、引用定位、多模态和生产观测 |
| [Graph RAG 与知识图谱](GRAPH_RAG_PROGRESS.md) | 继续推进 | 真实质量、抽取、规模门禁和专用图存储评估 |
| [Agent 附件 QA](AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | 继续推进 | 异步预解析、长文档复用和附件问答质量 |
| [动态页面抓取](DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | 继续推进 | Docker 冒烟、公开下载试点、指标和产物治理 |

`LEDGER_TEMPLATE.md` 仅作为新专项模板，不是项目状态来源。

## 状态口径

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 代码、迁移、接口或页面已落地，并有可重复的验证证据；结论并入项目总览后删除专项台账 |
| 部分完成 | 已有可用主链，但仍有明确的功能、权限、稳定性或验收缺口 |
| 进行中 | 当前迭代正在实施，必须写明范围和验收条件 |
| 待验收 | 代码已具备，但缺真实租户、浏览器、部署或业务验收证据 |
| 未开始 | 只有产品范围或技术方案，不能写成已支持 |

## 维护规则

1. 先更新代码、迁移和测试，再更新对应产品与技术事实。
2. 跨模块当前状态只写入 `PROJECT_STATUS.md`，专项台账不复制总览。
3. 专项台账只记录未完成范围、验收条件、最新证据和下一步，不保存已完成步骤的长期流水。
4. 专项完成时，把最终结论和下一版本承接项合并到项目总览，删除专项文件并清理全部链接。
5. 场景脚本不作为 V1 退出条件；固定评测集、版本化报告和质量阈值由 V2 产品规划承接。
6. 冲突时以代码、数据库迁移、自动化测试和[代码事实基线](../CODE_SYNC_BASELINE.md)为准。

产品—技术—进度对应关系见[总映射](../TECH_PROGRESS_MAP.md)。
