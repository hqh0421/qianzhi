# 知识图谱与图向量进度台账

更新时间：2026-08-11

## 台账范围

本台账将知识图谱和图向量融合拆成两条可独立验收的能力线：

- 知识图谱：实体、关系、事实、来源分段、工作区隔离、构建和关系查询。
- 图向量：不复制现有 embedding，使用 PgVector 文本相似度作为向量证据，与图事实置信度按来源分段融合；未来可替换为实体/关系 embedding。

## 当前进度

| 能力 | 阶段 | 状态 | 当前实现 | 验收证据 |
| :--- | :--- | :--- | :--- | :--- |
| 图谱 PostgreSQL Schema | P0/P2 | ✅ 完成 | `graph_entities`、`graph_relations`、`graph_facts`、`graph_build_runs`、`graph_document_versions`、`graph_extraction_candidates` | 实库已执行经过 0047，当前为并行的集成执行审计迁移 0049；候选表 23/23 列有注释，来源闭环 6/6 |
| 显式三元组构建 | P0 | ✅ 完成 | `主体 -- 关系 --> 客体` 解析、来源绑定、工作区/知识库隔离 | Graph RAG P0 测试与本地 PostgreSQL 验证 |
| 关系问题路由 | P1 | ✅ 完成 | `route_graph_query()`，关系问题进入图谱增强 | 路由评测集覆盖 `graph_relation` / `vector_first` |
| 图谱多跳检索 | P1 | ✅ 完成 | PgVector 命中分段作为锚点，最多两跳扩展；`graphMaxResults` 与向量 top_k 独立并受节点/token/超时门禁约束 | 低 Top-K 真实难例补回第二来源，Recall@K 0.5→1.0，图 P95 27.44 ms |
| 图向量融合评分 | P1 | ✅ 完成 | `fuse_graph_vector_evidence()` 融合图事实置信度与向量分数 | 共享来源分段的融合排序单元测试 |
| 引用上下文合并 | P1 | ✅ 完成 | 图事实与向量片段去重合并，输出 `G1/V2` 引用 | `context`、`citations` 返回并写入查询台账 |
| Agent 知识检索接入 | P1 | ✅ 完成 | `knowledge_search` 透传图谱开关、跳数、上下文和引用 | Agent 工具契约与服务链路代码 |
| LLM 实体/关系抽取 | P2 | ✅ 灰度验证完成 | 按知识库/文档灰度；严格 JSON/证据校验；修复默认 0、上限 2；失败按历史运行重放；本地语法修复优先；只写待审候选 | 原失败分段以 1 次调用、346 token 修复成功，生成 3 个 pending、拒绝 1 个不合规候选，自动物化 0 |
| 实体消歧、别名与冲突 | P2 | 🟡 部分完成 | 候选保留原值/来源/载荷；只读建议支持作用域内实体排序、人工相关性反馈与回显；仅规范等价或人工确认才合并 | 真实事务验证反馈审计存在且关系/事实不变；同名异义权重仍待更多人工标签校准 |
| 独立实体/关系 Graph Embedding | P3 | ⏸️ 未触发 | 暂不复制 embedding，继续复用 PgVector 融合层 | 真实小样本图查询 P95 23.20 ms、无超时；尚无 PostgreSQL 不足证据 |

## 本轮代码变更

- `GraphService` 新增 `fuse_graph_vector_evidence()`，按来源 segment 对齐图事实和 PgVector 命中，输出 `graph_vector_score`、`graph_score`、`vector_score`。
- `build_hybrid_context()` 使用融合分数排序图事实，引用仍保留来源分段、跳数和重叠标记。
- 质量评测保留路由准确率、Recall@K、引用覆盖率、关系事实/三元组准确率，并支持人工答案精确/关键词准确率、延迟、token、每问成本和缺失观测门禁。
- LLM 抽取新增知识库/文档灰度策略、候选表和人工审核 API；候选不会自动生成图事实，审核时再次校验来源权限与证据。
- `GraphService` 对调用者提供的 PgVector segment 锚点执行工作区、知识库、启用文档/分段交集校验，避免跨作用域扩展。
- 统一检索新增独立 `graphMaxResults` 门禁，修复图结果被向量 `top_k` 截断、无法补充新来源的问题；字段贯通 Agent、查询日志和评测采集器。
- 消歧建议新增人工 `relevant/not_relevant/unsure` 反馈审计与回显；反馈只写候选元数据和构建审计，不修改实体、别名、关系或事实。

## 验收口径

1. 所有图事实必须能回溯到 `source_document_id` 和 `source_segment_id`。
2. 图谱查询必须同时校验 `workspace_id` 与 `knowledge_base_id`。
3. 图向量融合不得绕过 PgVector 原有权限范围，图谱异常必须降级为向量检索。
4. 已完成首批 5 条人工答案与 2 条关系三元组金标准；进入 P3 前继续扩大样本并对比 PgVector-only、融合层和独立 Graph Embedding 的 Recall@K、P95、token/存储成本。

## 下一步

1. 将已得到 +0.5 Recall lift 的低 Top-K 难例扩展到多知识库、多文档，验证收益可重复。
2. 人工审核本轮修复生成的 3 个候选，评估修复是否只改善格式而未降低事实质量；继续监控模型冷启动 P95。
3. 通过反馈 API 收集简称、同名异义和类型不匹配样本，离线校准排序权重；默认不自动合并。
4. 仅在 PostgreSQL 持续超过图查询 P95 1000 ms 门禁或出现容量/锁竞争证据时，评估 Graph Embedding 或专用图存储。

<!-- graph-scale-benchmark-20260811 -->
## 2026-08-11 PostgreSQL 规模验证补充

回滚式真实库压测已形成两档证据：1000 条事实的两跳查询 P95 为 458.023 ms、无超时并通过 1000 ms 门禁；5000 条单中心高扇出事实在 3000 ms 预热门禁超时并明确失败。P1 新增查询计划与候选扩张优化任务，P3 仍未启动：合成极端夹具不等同于生产迁移证据，需在真实灰度规模复现持续超限后再评估 Graph Embedding 或专用图存储。
