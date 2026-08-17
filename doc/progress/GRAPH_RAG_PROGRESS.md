# Graph RAG 与知识图谱进度台账

> 本文同时覆盖知识图谱、图向量融合、Graph RAG 检索和存储演进，是该领域唯一主台账。
> 原 `KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md` 已合并；不再单独维护第二份状态表。

## 产品与技术对应

- 产品目标：[V1 知识库与 RAG](../prd/v1/04-knowledge-rag.md)
- 技术架构：[知识图谱与 Graph RAG](../tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md)
- 基础 RAG 台账：[RAG_PROGRESS.md](RAG_PROGRESS.md)

## 图谱与图向量统一状态

| 能力 | 当前状态 | 代码事实 |
| :--- | :--- | :--- |
| PostgreSQL 图谱模型 | 已完成 | 实体、关系、事实、构建运行、文档版本和抽取候选均已落库并按工作区/知识库隔离 |
| 显式三元组与来源回溯 | 已完成 | 图事实绑定来源文档和分段 |
| 关系路由与两跳检索 | 已完成基线 | PgVector 分段作为锚点，图结果受节点数、token 和超时门禁约束 |
| 图向量融合 | 已完成基线 | 复用 PgVector 相似度与图事实置信度，不重复维护独立 embedding |
| LLM 抽取与人工审核 | 灰度完成 | 严格证据校验，只生成待审候选，不自动物化事实 |
| 实体消歧与冲突处理 | 部分完成 | 已有人工反馈审计；同名异义权重仍需真实标签校准 |
| 独立 Graph Embedding / 专用图存储 | 未触发 | 仅当真实生产规模持续超过 PostgreSQL 门禁后再评估 |

更新时间：2026-08-17
对应方案：[知识图谱与 Graph RAG 技术方案](../tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md)

## 当前基线

- **状态**：P0 最小闭环、P1 混合检索闭环和 P2 文档版本/生产治理闭环均已完成；受控 LLM 候选抽取已在真实 PostgreSQL、单知识库/单文档和本机非 mock LLM 上完成灰度运行、人工审核、来源闭环及五条人工评测样本验收。
- **现有基础**：千智已有文档解析、分段、Embedding、关键词检索、混合检索、重排、元数据过滤、异步索引和查询日志。
- **当前能力**：PostgreSQL 已承载图实体、关系、事实、文档版本、构建审计和 LLM 抽取候选；显式三元组与 LLM 候选都绑定来源片段。LLM 抽取按知识库/文档灰度启用，候选默认 `pending`，只有人工接受后才生成事实。PgVector 仍负责原有向量召回；图谱结果支持最多两跳扩展、独立 `graphMaxResults` 结果门禁、关系问题路由、预算内上下文合并与去重引用。实体建议支持可审计人工反馈，但反馈不触发别名或事实变更。
- **当前缺口**：真实基线仍只覆盖 1 个知识库、1 份文档、5 个常规问题、1 个低 Top-K 难例和 6 条人工接受事实，尚不足以代表大规模正确率；自动语义级同名实体裁决、模糊相对时间推断和社区摘要仍未实现。当前只允许规范等价名称自动形成别名，人工反馈只用于后续校准，不自动修改实体。
- **设计原则**：图谱作为现有 RAG 的可选增强层，不替换现有检索链路；所有图事实必须保留来源和工作区权限边界。
- **版本边界**：V1 固定使用 PostgreSQL + PgVector，支持单知识库、有限文档和离线/灰度验证；不预设 Neo4j/FalkorDB 等专用图数据库迁移，社区摘要继续后置。

## 开源参考项目

| 项目 | 官方仓库 | 许可证/定位 | 本地状态 | 主要借鉴点 |
| :--- | :--- | :--- | :--- | :--- |
| Microsoft GraphRAG | https://github.com/microsoft/graphrag | MIT；离线抽取、社区发现、全局/局部检索 | 已拉取；HEAD `14a00ad`，v3.1.1 | 抽取流水线、社区摘要、Basic/Local/Global/DRIFT 查询分流 |
| HKUDS LightRAG | https://github.com/HKUDS/LightRAG | MIT；轻量增量图增强 RAG | 已拉取；HEAD `301e715` | `BaseGraphStorage`、workspace namespace、实体/关系双层检索、增量更新 |
| Zep Graphiti | https://github.com/getzep/graphiti | Apache-2.0；时间知识图谱 / Agent Memory | 已拉取；HEAD `7cf0cab` | episode 来源、`valid_at`/`invalid_at`、事实时间线、多图后端和混合搜索 |
| Neo4j GraphRAG for Python | https://github.com/neo4j/neo4j-graphrag-python | Apache-2.0；图检索组件库 | 已拉取；HEAD `5a78f7e` | Retriever 抽象、HybridRetriever、Text2Cypher、KG Builder 和可组合 Pipeline |

仓库实际目录：

- `reference-projects/microsoft-graphrag`
- `reference-projects/lightrag`
- `reference-projects/graphiti`
- `reference-projects/neo4j-graphrag-python`

许可证、版本、供应链与漏洞结论见[参考项目合规审计](../reference/GRAPH_RAG_REFERENCE_PROJECTS_COMPLIANCE.md)。四个目录均为研究快照，未进入千智运行时依赖。

### 2026-08-03 评测能力补充

- `backend/evals/graph_rag_metrics.py` 新增精确关系三元组命中率 `relation_triple_accuracy`。
- 评测结果支持采集 `latency_ms`/`latencyMs` 和 `token_count`/`usage.total_tokens`，汇总输出 P50、P95、平均 token 数及样本数。
- 未采集延迟或 token 的结果输出 `null` 和 `*_sample_count=0`，不将缺失观测误报为零性能。
- 本轮 Graph RAG 相关测试共 13 个通过；真实线上质量数值仍需导入检索响应样本后生成。

### 评测执行入口（2026-08-03）

新增 `backend/evals/graph_rag_metrics.py` 文件评测入口，计算路由准确率、Recall@K、引用覆盖率和关系事实准确率。缺失检索结果会单独列入 `missing_case_ids`，不会误算为零分。

```powershell
cd backend
$env:PYTHONPATH = "."
python -m evals.graph_rag_metrics evals/graph_rag_p1_eval.json <results.json> --min-retrieval-recall-lift 0 --max-graph-timeout-rate 0.05 --max-graph-latency-p95-ms 1500 --max-context-token-avg 2000
```

本轮验证：Graph RAG 相关测试 `12 passed`，Python 编译检查通过，`alembic check` 报告无新的迁移操作。尚未生成真实线上结果文件，因此不虚构 Recall@K 等质量数值。

## 2026-08-03 本轮台账更新

- P1 已接入 `KnowledgeService.retrieve()`：关系问题自动路由到图谱增强，复用已授权的 PgVector 命中段作为锚点，支持 `graphEnabled` / `graphHops`。
- 已使用 `backend/evals/graph_rag_metrics.py`：提供 Recall@K、引用覆盖率、关系事实精确率、关系三元组准确率、路由准确率、缺失样本报告和聚合指标；新增测试后图谱相关测试共 10 个通过。指标函数已就绪，尚未用人工标注答案和线上真实查询计算正式质量结论。
- Agent 知识工具已接入 Graph RAG 响应：`knowledge_search` 支持图谱开关/跳数，并向知识库 Agent 透传 `retrievalRoute`、`graphResults`、合并 `context` 与 `citations`；Agent 提示上下文优先使用合并结果。
- 新增 `backend/evals/graph_rag_metrics.py`：可对真实检索响应计算路由正确率、Recall@K、引用覆盖率和关系事实准确率；当前指标只评价检索证据，不宣称生成答案正确率。
- `RetrieveResponse` 与 `knowledge_queries.retrieval_config` 记录路由、置信度、原因、图谱命中数、引用数和合并上下文；图谱异常自动降级为向量结果。
- 新增离线指标实现 `backend/evals/graph_rag_metrics.py`，支持路由准确率、Recall@K、引用覆盖率、关系事实准确率和缺失样本报告；当前图谱/指标测试共 10 个通过。人工答案集、真实 PgVector 运行样本、延迟和 token 成本仍列为下一阶段指标。

本次使用本机 Hiddify 混合代理完成浅克隆。以上 commit 是本次调研快照，不代表千智运行时依赖；后续引用代码时应固定版本并重新检查许可证与安全公告。

## 代码级调研结论

### Microsoft GraphRAG

- `docs/index.md` 将流程拆为 TextUnit → 实体/关系/claims → Leiden 社区层级 → 社区报告 → 查询上下文。
- 查询层明确区分 Basic、Local、Global 和 DRIFT；Global 适合全局性问题，但资源消耗明显更高。
- 配置支持 file/memory/blob/cosmosdb 等输出存储，向量默认可使用 LanceDB；这说明它更像可配置的离线索引流水线，而不是千智现有 API 的直接替换。
- 对千智的直接借鉴应限于“问题类型路由”和“社区摘要按需构建”，不能默认对所有知识库执行昂贵的全量社区计算。

### LightRAG

- `lightrag/base.py` 定义了 KV、Vector、Graph 三类存储接口，并通过 namespace/workspace 组织索引空间。
- `lightrag/types.py` 明确区分 extracted entity、extracted relationship、knowledge graph node/edge，适合作为千智最小图谱 schema 的参考。
- 仓库同时提供 JSON、向量、Neo4j、Memgraph 等实现，并包含文档状态、源冲突和恢复相关能力；这比只保存三元组更接近知识库生命周期。
- 对千智最有价值的是“图存储可插拔 + 工作区命名空间 + 现有向量链路并存”，但其服务端认证和工作区语义仍需按千智权限模型重新实现。

### Graphiti

- `graphiti_core/nodes.py` 将 Episodic 节点作为原始事实来源，保存 `source_description`、原始内容、`created_at` 和 `valid_at`。
- 关系索引还包含 `expired_at`、`valid_at` 和 `invalid_at`，允许事实失效而不是直接删除历史。
- 驱动层提供 Neo4j、FalkorDB、Kuzu 和 Neptune 适配，搜索层组合语义、全文和图关系。
- 对千智的借鉴应落在 `graph_facts + graph_mentions + effective time`，而不是直接把会话 Agent Memory 和知识库事实合并。

### Neo4j GraphRAG for Python

- `src/neo4j_graphrag/retrievers/` 将 Vector、Hybrid、Cypher、Text2Cypher 等检索器拆分，统一输出 RetrieverResult。
- `generation/graphrag.py` 只依赖 Retriever 和 LLM，说明生成层可以与图数据库和检索实现解耦。
- experimental KG Builder 提供 schema、实体/关系抽取及 Pipeline 方向，但引入 Neo4j 后仍需承担数据库部署、权限、备份和同步成本。
- 对千智的直接借鉴是定义内部 `GraphRetriever` 接口，而不是在 V1 直接绑定 Neo4j SDK。

## 实施计划

| 阶段 | 范围 | 交付物 | 验收条件 | 状态 |
| :--- | :--- | :--- | :--- | :--- |
| P0 | Schema 与离线概念验证 | 图实体/关系/事实/来源模型；构建任务；调试查询 | 单知识库样例可重建，事实可回溯到段落，现有 RAG 不受影响 | 已完成 |
| P1 | 混合检索闭环 | 关系问题路由、一/两跳扩展、上下文合并、引用和日志 | 关系型评测集的引用覆盖率和答案质量优于纯向量基线，且有超时/节点/token 限制 | 已完成有限灰度验收：常规 5 条样本混合引用/关系/关键词均为 1.0；新增低 Top-K 难例后，混合 Recall@K 由纯向量 0.5 提升至 1.0，图查询 P95 27.44 ms，全部难例门禁通过 |
| P2 | 时间与生产治理 | 增量更新、事实冲突、时间有效期、版本、成本和质量监控 | 重建、删除、权限变更和历史事实查询可验证；具备回滚和审计 | 基础闭环已完成：删除/增量重建、时间事实、冲突裁决、版本/失败审计、回滚、孤儿修复，以及按知识库/文档灰度的 LLM 候选抽取与人工审核已完成 |
| P3 | 专用图存储评估 | Neo4j/FalkorDB 等规模评估与迁移方案 | 仅在 PostgreSQL 图表无法满足规模/延迟时引入，完成压测和运维评审 | 未开始 |

## 下一步工作

1. 将已验证的低 Top-K 难例扩充到多知识库、多文档和同名异义场景，确认 `Recall lift=0.5` 不是单样本偶然结果。
2. 对本轮修复生成的 3 个候选进行人工接受/拒绝标注，形成“修复后候选质量”样本；继续监控本机 Embedding/LLM 模型切换的冷启动 P95。
3. 通过消歧反馈 API 收集简称、同名异义和类型不匹配标签，再离线校准名称、别名、类型和证据上下文权重；任何反馈仍不得直接自动合并。
4. 在多知识库、多文档和更大事实梯度上持续复测 PostgreSQL；只有真实流量持续超过图查询 P95 1000 ms 门禁、出现不可接受超时/锁竞争或容量证据时，才启动专用图存储评估。

## P0 验证证据（2026-08-03）

- 迁移：`backend/migrations/versions/20260803_0032_add_graph_rag_p0.py`，本机数据库已执行到 `20260803_0032`。
- ORM：`backend/app/models/graph.py`，包含 `GraphEntity`、`GraphRelation`、`GraphFact`、`GraphBuildRun`。
- 服务：`backend/app/services/graph_service.py`，显式三元组解析、构建、来源绑定、隔离查询和 PgVector 命中合并。
- API：`POST /api/v1/knowledge-bases/{kb_id}/graph/build`、`POST /api/v1/knowledge-bases/{kb_id}/graph/search`。
- 自动化测试：`tests/test_graph_rag_p0.py`，3 passed。
- 真实数据库验证：临时知识库写入 1 个分段，构建出 3 个实体、2 个关系、2 个事实；查询 `PostgreSQL PgVector` 返回 2 条带同一 `source_segment_id` 的事实，测试数据已清理。
- 兼容性：现有 `rag_vectors` 表继续存在，P0 不复制向量、不改变默认向量/关键词检索链路。

## P1 首个切片验证证据（2026-08-03）

- `GraphService.search_hybrid()` 接收现有 PgVector 的 `vectorSegmentIds`，在相同工作区/知识库内召回锚定事实并进行最多两跳扩展。
- `GraphSearchRequest` 新增 `vectorSegmentIds`、`hops`；返回结果新增 `hop`、`vector_overlap`。
- 真实 PostgreSQL 验证：3 个连续事实、首个分段作为向量命中，`hops=2` 返回首跳向量重叠事实和第二跳图谱事实，排序及来源分段均正确；临时数据已清理。
- 自动化测试：`tests/test_graph_rag_p0.py` 现为 `4 passed`；`alembic check` 通过。
- 当前仍只是调试 API，不会自动调用 PgVectorStore，也不会改变现有默认检索结果；调用方需要显式传入向量命中的 segment ID。

## P1 路由、引用与评测证据（2026-08-03）

- 路由：`route_graph_query()` 根据关系、依赖、关联、之间、提供等中英文关系词返回 `graph_relation` 或 `vector_first`，并保留原因和置信度。
- 上下文：`build_hybrid_context()` 合并图事实和 PgVector 文本片段，生成带 `G1/V2` 标识的上下文；同一来源分段的图/向量证据只保留一条引用，并合并来源类型。
- API：Graph Search 响应增加 `route`、`route_confidence`、`route_reasons`、`context`、`citations`；请求继续支持 `vectorSegmentIds` 和 `hops`。
- 评测集：`backend/evals/graph_rag_p1_eval.json`，包含 5 条关系型问题和 3 条普通向量型问题，覆盖两类路由和预期来源分段。
- 自动化测试：`tests/test_graph_rag_p0.py` + `tests/test_graph_rag_p1_eval.py` 共 `7 passed`；`alembic check` 和 Python 编译检查通过。

## P2 生命周期治理首个切片（2026-08-03）

- 新增 `GraphService.delete_for_document()`：按工作区/知识库/文档删除 `graph_facts`，再回收不再被事实引用的 `graph_relations` 和 `graph_entities`。
- `KnowledgeService.delete_document()` 已在删除文档和分段前调用图谱清理，避免删除文档后 Graph RAG 继续返回失效引用。
- 真实 PostgreSQL 验证通过：临时文档构建 1 条事实、1 条关系、2 个实体，删除清理后相关三类图数据均为 0，测试数据已提交删除。
- 自动化 Graph RAG 测试当前为 `9 passed`，`alembic check` 和 Python 编译检查通过。

## P2 时间有效性与增量重建首个切片（2026-08-03）

- `GraphBuildRequest` 已支持 `documentIds` 和 `replaceExisting`，构建时仅替换目标文档的旧事实，不影响同一知识库其他文档的图谱数据。
- `GraphSearchRequest` 新增 `asOf`；图谱查询默认按当前时间过滤 `valid_from`/`valid_to`，传入 `asOf` 可查询历史有效事实。
- 真实 PostgreSQL 验证通过：过期事实不出现在当前查询，指定历史时点可以召回；临时数据已清理。
- 自动化 Graph RAG 测试当前为 `11 passed`；冲突事实保留策略、自动时间抽取和正式质量样本仍待补充。

## P2 冲突事实可解释排序（2026-08-04）

- 图谱结果新增 `conflict_rank`、`valid_from`、`valid_to`；冲突事实仍全部保留，不覆盖来源。
- 冲突组内按“向量证据重叠 → 关系置信度 → 生效时间新近度 → 来源分段 ID”稳定排序，供 Agent/生成层解释和评测使用。
- 引用上下文同步携带 `conflict`、`conflict_count`、`conflict_group` 和 `conflict_rank`。
- 真实 PostgreSQL 验证通过：同一主体/关系的两个不同客体均保留并获得唯一 rank；自动化 Graph RAG 测试当前为 `13 passed`。

## P2 显式时间事实抽取（2026-08-04）

- `extract_graph_candidates()` 支持可审计时间标记：`[YYYY-MM-DD..YYYY-MM-DD] 主体 -- 关系 --> 客体`，并将日期写入 `GraphFact.valid_from/valid_to`。
- 不带时间标记的事实保持长期有效；本轮不从普通自然语言日期自动推断，避免把不确定信息写入知识图谱。
- 真实 PostgreSQL 验证通过：2025 年有效事实在 2025 时点可召回，在 2024/2026 时点均被过滤；临时数据已清理。
- 自动化 Graph RAG 测试当前为 `14 passed`；下一步仍是自然语言时间抽取、冲突裁决策略和人工质量样本。

## P2 冲突事实裁决策略首个切片（2026-08-04）

- `GraphSearchRequest` 新增 `conflictPolicy`，支持 `all`、`prefer_vector`、`prefer_latest`；默认 `all`，不改变现有召回行为。
- `RetrieveRequest` 和 Agent `knowledge_search` 同步支持 `graphConflictPolicy`，关系问题可以在保留全部证据、优先向量重叠或优先最新事实之间选择。
- 冲突事实仍保留来源、时间和冲突标记；裁决只发生在返回层，不删除数据库候选，便于审计和后续人工复核。
- 真实 PostgreSQL 验证通过：同一主体/关系的两个客体均保留，`prefer_latest` 仅返回较新事实；自动化 Graph RAG 测试当前为 `15 passed`。

## 2026-08-04 数据库与初始化基线核验

- PostgreSQL 已升级到 `20260804_0037`；当前 45 张业务表均存在表注释，`alembic check` 通过。
- 已确认废弃 `agents`、`agent_runs` 不存在；`workflows.published_version_id`、`workflow_runs.updated_at`、`workflow_step_runs.updated_at` 不存在。当前没有发现其他可在无业务风险下删除的表或字段。
- `dist/qianzhi-stack-latest/volumes/db/init.sql` 已同步清理废弃 Agent 表和旧 workflow 字段，并补入 `graph_entities`、`graph_relations`、`graph_facts`、`graph_build_runs` 及表注释。
- 运行时仍以 Alembic 为唯一数据库初始化/升级来源；`backend/sql/legacy_init.sql` 和 `docker/volumes/db/legacy_init.sql` 继续作为历史归档，不作为部署输入。

## P2 实体消歧首个切片（2026-08-10）

- `normalize_graph_name()` 新增 Unicode NFKC 归一化，避免全角/半角字符差异生成重复实体；`graph_entity_key()` 使用大小写无关的稳定解析键。
- 图谱构建会复用大小写变体对应的已有实体，并把非规范写法保存在 `metadata_json.aliases`，不覆盖最初的规范名称。
- Graph Search 结果新增 `subject_aliases` / `object_aliases`，生成层和审计工具可以展示实体变体来源。
- Graph RAG 自动化测试当前为 `17 passed`；本机 PostgreSQL/Docker 服务未运行，因此本轮未把数据库集成验证误记为通过。

## P2 受控自然语言时间抽取（2026-08-10）

- `extract_graph_candidates()` 新增行首绝对日期表达：`自 YYYY-MM-DD 起`、`截至 YYYY年M月D日`、`YYYY年M月D日至YYYY年M月D日期间`。
- 时间区间结束日期转换为右开区间，确保“截至某日”覆盖完整当天；原始整行仍保留为 `evidence_text`，便于审计。
- “去年”“最近”等模糊相对时间不做自动推断，避免把不确定时间写入图谱事实。
- Graph RAG 自动化测试当前为 `20 passed`；本轮未改动数据库 schema。

## P2 事实冲突标记首个切片（2026-08-03）

- `GraphService.search_hybrid()` 按“主体 + 关系”分组识别不同客体，结果增加 `conflict`、`conflict_count` 和稳定的 `conflict_group`。
- 冲突事实不会互相覆盖，仍保留各自的来源文档、来源分段和证据文本；合并上下文会追加冲突提示，交由生成层结合来源和时间判断。
- 真实 PostgreSQL 验证通过：同一主体/关系指向两个客体时，两条事实均被保留并标记为同一冲突组；临时数据已清理。
- 自动化 Graph RAG 测试当前为 `12 passed`；事实优先级、自动时间抽取和人工质量样本仍待补充。
- 已修复迁移链冲突：保留已落库的 Graph RAG `20260803_0032`，将 workflow target node migration 顺延为 `20260803_0034` 并接在 `20260803_0033` 后；本机已执行 `alembic upgrade head`，当前数据库与唯一 head 均为 `20260803_0034`，`alembic check` 通过。
- 新增 `GraphBuildRequest` 的 `documentIds` / `replaceExisting`，`POST /{kb_id}/graph/build` 支持只重建指定文档；重建前清理旧事实，避免同一分段内容变更后残留旧关系。
- 真实 PostgreSQL 验证通过：两份文档先完整构建，再仅更新其中一份，旧事实被替换、另一份事实保留；本轮增量测试数据已清理。
- 本轮最终图谱测试为 `10 passed`。Alembic 校验受仓库已有重复 `20260803_0032` revision（workflow migration 与 Graph RAG migration）阻断，未将其误记为本次实现通过。

## P1 混合检索预算与降级闭环（2026-08-10）

- GraphService.search_hybrid 新增 max_nodes，默认最多访问 50 个实体、上限 500；首跳和二跳 SQL 同时设置候选行上限，并在结果收集时执行严格的去重节点预算。
- KnowledgeService.retrieve 和 Graph Search 调试 API 使用 asyncio.wait_for 执行图查询，默认超时 1500ms；超时返回 graph_timed_out/timed_out 并保留原 PgVector 结果，不让图谱增强拖垮基础检索。
- build_hybrid_context 新增默认 2000 token 预算，并与 8000 字符上限共同生效；响应返回 context_truncated、token 估算和预算值，被裁掉的证据不再残留在 citations。
- 图事实响应补充 vector_score 和 graph_vector_score；知识库请求、Graph Search 请求和 Agent knowledge_search 已贯通节点、超时和上下文预算参数。
- 查询日志新增图查询耗时、是否超时、预算配置、上下文 token 估算和是否截断，支持后续汇总真实 P50/P95 和成本样本。
- 自动化验证：Graph RAG 专项测试共 22 passed，相关 Python 文件编译检查通过；本轮未修改数据库 schema，无需新增 Alembic migration。
- P1 尚未宣称质量验收完成：仍需导入真实 PgVector 响应和人工标注答案，与纯向量基线比较引用覆盖率、答案正确率、P95 延迟和 token 成本。

## P1 纯向量基线对照与质量门禁（2026-08-10）

- 知识库查询日志新增 vector_source_segment_ids、graph_source_segment_ids、citation_source_segment_ids，查询日志 API 同步返回 hit_results；无需再次执行检索即可复算当次纯向量与混合证据覆盖。
- graph_rag_metrics.py 同时计算 vector_recall_at_k、hybrid_recall_at_k、retrieval_recall_lift 和图谱新增来源数；只对带来源标注的样本计算提升，避免空标注样本虚增分数。
- 运行健康指标新增 graph_timeout_rate、context_truncation_rate、图查询 P50/P95 和上下文 token 均值，可直接读取 RetrieveResponse 或 knowledge_queries 日志快照。
- 新增质量门禁参数：最小召回提升、最大超时率、最大图查询 P95 和最大上下文 token 均值；配置门禁后缺失观测按失败处理，任一门禁未通过时 CLI 返回退出码 2。
- 自动化验证：Graph RAG 指标、路由、上下文和契约测试共 28 passed，相关 Python 编译检查通过；本轮没有数据库 schema 变更。
- 当前仍缺真实知识库样本和人工答案正确率标签，因此只完成“检索证据提升 + 运行健康”的可执行验收，不宣称生成答案质量已经达标。
## P2 作用域一致性与生产治理首个切片（2026-08-10）

- Graph 构建在处理指定 documentIds 前校验文档仍属于当前工作区/知识库且处于启用状态；跨作用域、已删除或已禁用文档统一拒绝，不泄露目标文档细节。
- Graph 查询除图表自身的 workspace/knowledge_base 条件外，实时校验来源文档和来源分段仍存在且启用；权限或文档状态变化后，旧图事实不会继续进入检索上下文。
- 构建异常会先回滚事实、关系和实体变更，再以独立事务写入 failed graph_build_runs，保留来源文档、失败阶段和截断后的错误信息。
- 每次构建会协调超过 30 分钟的陈旧 running 任务；成功响应和构建 stats 返回 stale_runs_reconciled，失败事务也会重新执行协调并持久化结果。
- 新增 GET /api/v1/knowledge-bases/{kb_id}/graph/governance，只读返回图实体/关系/事实规模、孤儿事实数、陈旧任务数、各状态任务计数、最近成功时间和最近构建审计记录。
- 本机 PostgreSQL 只读集成验证通过：首个知识库返回 healthy，entities/relations/facts/orphan_facts/stale_runs 均为 0，治理 SQL 和工作区作用域可执行。
- 全部 Graph RAG 路由、治理和指标测试为 31 passed，相关 Python 编译检查通过；本轮没有 Graph schema 变更。Alembic check 仅报告仓库既有 workflow_tool_api_keys 可空性/索引漂移，不属于本轮 Graph 改动。
- 成功构建版本快照、按文档激活版本和可审计回滚已在下一切片完成；孤儿事实当前可监测但尚未提供自动修复动作。

## P2 文档级版本快照与可审计回滚（2026-08-10）

- 新增 `graph_document_versions`，每个文档维护单调递增版本号、唯一活动版本、前序版本、事实数量及激活/替换/回滚时间；`graph_facts` 关联文档版本与构建任务。
- 默认重建不再硬删除旧事实：旧版本转为 `superseded` 且事实停用，新版本激活；查询链路沿用 `enabled` 过滤，因此不改变 PgVector 和 Graph Search 协议。
- 构建和回滚按工作区/知识库获取 PostgreSQL 事务级 advisory lock，并由“唯一活动版本”部分索引兜底，避免并发任务形成双活动版本。
- 新增 `GET /api/v1/knowledge-bases/{kb_id}/graph/versions` 和 `POST /api/v1/knowledge-bases/{kb_id}/graph/versions/{version_id}/rollback`；仅活动版本可回滚，回滚结果写入独立 `rollback-v1` 构建审计。
- Alembic `20260810_0044` 会将来源仍有效的既有事实回填为版本 1；无效来源事实保持未版本化并继续由孤儿监控暴露，不做静默修复。部署 `init.sql` 已同步表、外键、索引和表注释。
- 本机 PostgreSQL 的 Graph RAG 版本治理结构已完成验证；集成工作流调度迁移后统一以 `20260810_0044` 为 Graph RAG migration revision。真实事务内验证通过：版本 1 命中 PostgreSQL，版本 2 命中 PgVector，回滚后重新命中 PostgreSQL；版本状态为 `2=rolled_back, 1=active`，临时业务数据已回滚。
- Graph RAG 专项测试为 `34 passed`，Python 编译和差异格式检查通过。后续由 `20260810_0045` 前向迁移关闭 `workflow_tool_api_keys` 可空性和 `key_prefix` 索引漂移；当前 `alembic check` 无待生成操作。

## 2026-08-10 Graph RAG 数据库与台账复核

- 本机 PostgreSQL 目标迁移链为 `20260810_0042 → 20260810_0043 → 20260810_0044 → 20260810_0045`；Graph RAG 结构由 `20260810_0044` 提供，`graph_entities`、`graph_relations`、`graph_facts`、`graph_build_runs`、`graph_document_versions` 均存在且已有表注释。
- 版本治理所需的 `graph_facts.document_version_id`、`graph_facts.build_run_id`、事实版本索引和“每文档唯一活动版本”部分唯一索引均已核验。
- 当前数据库图实体、关系、事实、文档版本、running 构建任务和孤儿事实均为 0；不存在临时集成验证数据残留。
- `20260810_0045` 已补齐 `workflow_tool_api_keys` 的两个非空约束和 `key_prefix` 索引；数据库升级后 `alembic check` 返回 `No new upgrade operations detected`，Graph RAG 与其他 ORM 均无 schema 漂移。
- 台账已区分已完成的 P0/P1/P2 基础闭环与尚未完成的真实答案质量验收、LLM 抽取和 P3 专用图存储评估，避免把未实施能力标为完成。

## P2 孤儿事实受控修复闭环（2026-08-11）

- 新增 POST /api/v1/knowledge-bases/{kb_id}/graph/governance/repair，要求 knowledge.edit 与 CSRF 校验；请求默认 dryRun=true，先返回候选事实、来源 ID 和稳定原因码，作为人工复核入口。
- 仅将“来源文档不存在/禁用”或“来源片段不存在/禁用/归属文档不匹配”的活动事实判定为可安全修复；工作区和知识库条件贯穿文档、片段与事实查询，避免跨作用域处理。
- 显式执行时与图谱构建共用 PostgreSQL advisory lock，按 limit 分批把候选事实软隔离为 enabled=false；不硬删除事实、关系或实体。文档版本回滚会跳过带治理隔离记录的事实并审计跳过数量，避免重新启用失效来源。
- 每条事实在 metadata_json.governance_repairs 保存最近 20 次修复记录；每次执行同时写入 graph_build_runs，记录原因计数、事实 ID、服务端可信操作者 ID、操作者说明、修复数量和剩余孤儿数量。
- 治理健康度只统计仍可进入检索的活动孤儿事实，因此隔离后可恢复健康状态；历史隔离事实仍可通过事实元数据和构建审计复核。
- Graph RAG 专项回归为 37 passed，Python 编译和差异格式检查通过。本机 PostgreSQL localhost:15432 当前未启动，真实事务集成验证因连接被拒绝未执行，待数据库服务恢复后补跑，未将其误记为通过。

## P2 LLM 候选抽取灰度与人工审核（2026-08-11）

- `knowledge_bases.graph_extraction_config`、`knowledge_documents.graph_extraction_config` 和候选表由 Alembic `20260811_0046` 管理，`20260811_0047` 补齐候选时间字段注释；策略默认拒绝，必须先启用知识库，再由默认文档策略或文档覆盖显式放行。配置同时限定模型、输入/输出 token、每段候选数和每次分段数。
- `POST /api/v1/knowledge-bases/{kb_id}/graph/extraction/run` 只处理当前工作区、当前知识库、启用且通过灰度策略的文档；使用工作区内已配置的非 mock LLM。构建审计记录 token、成本、失败分段、跳过文档和可信操作者。
- LLM 输出必须是严格 JSON，证据必须逐字存在于来源分段。原始候选载荷、原始实体/关系、来源文档/分段、置信度和抽取器版本写入 `graph_extraction_candidates`；抽取不会自动生成事实，响应固定报告 `auto_materialized_facts=0`。
- 候选通过列表和审核 API 进入 `accept/reject`。人工接受时可覆盖规范化主体/关系/客体；服务再次校验来源权限和证据仍存在，保留原值、审核人、原因和候选 ID。同主体/同关系的不同客体作为冲突事实并存，不做简单覆盖。
- 调用者提供的向量 segment ID 在 `GraphService` 内再次与当前工作区、知识库、启用文档和启用分段求交；统一检索仍由 `KnowledgeService.retrieve()` 从权限过滤后的 PgVector 命中生成锚点。
- 实库已经过 `20260811_0047`，当前已继续执行并行的集成执行审计迁移并处于 `20260811_0049`；候选表 23/23 列均有数据库注释，`alembic check` 无 Graph schema 漂移。`0047` 已不再是待执行项。

## 真实灰度抽取、人工审核与来源闭环（2026-08-11）

- 灰度作用域固定为工作区 `default`、知识库 `2e0c5988-a14e-4333-ae29-1bd7339e7f72`、文档 `34ee8693-dcc2-4cc2-8d50-2fb1ccb04a11`；知识库默认不启用其他文档，只对该文档显式启用。
- 使用本机 Ollama `qwen3.5:9b`（ModelConfig `1955feea-2e7d-4253-a291-989d20bccc3a`）作为非 mock LLM，知识内容不出本机。Ollama provider 改用原生 `/api/chat` 并默认 `think=false`，避免输出预算全部消耗在 thinking，仍保留 JSON、token 和成本观测。
- 构建运行 `gbr_cb81557125bf4cc5a1f70d6375b5d431` 完成：6 个候选、输入 981 token、输出 886 token、合计 1867 token、本地成本 0 分；1 个分段因 malformed JSON 失败，6 个不合规原始输出被拒绝，自动物化事实为 0。
- 6 个候选经人工规范化后全部接受，生成 6 条事实、6 条关系和 7 个实体；6/6 事实均能联结到当前启用来源分段且证据非空。同一“千智—借鉴”谓词下的 Dify 与 Sim 两个客体同时保留，没有覆盖。
- 人工关系方向修正曾暴露把 `Dify`/`Sim` 误并为“千智”别名的问题。现已改为：仅 NFKC 规范等价或审核请求显式 `confirmSubjectAlias`/`confirmObjectAlias` 时合并别名；错误别名已清理并在实体和候选审核元数据中保留修正审计。
- 修复候选审核事务中更新后实体过期导致的 `MissingGreenlet`：审核后先 flush/refresh 再序列化，首次失败事务已回滚，无部分事实写入。

## 真实 PgVector / 混合检索与人工答案验收（2026-08-11）

- `backend/evals/graph_rag_real_eval.json` 包含 5 条真实样本，均带工作区、真实 `knowledge_base_id`、来源分段、人工答案和关键词；其中 2 条关系问题带精确三元组金标准。
- `capture_graph_rag_results.py` 支持 `vector`/`hybrid` 模式，并用同一本机非 mock LLM 基于真实检索上下文生成答案；结果同时记录检索、答案生成、端到端延迟、token 和成本。
- 指标只在带人工关系标签的样本上聚合关系正确率，避免无关系问题默认满分抬高结果；新增引用、关系事实、关系三元组、答案关键词和端到端 P95 门禁，缺失观测仍按失败处理。

| 运行 | Recall@K | 引用覆盖率 | 关系事实/三元组准确率（2 条） | 答案关键词准确率 | 检索 P95 | 答案 P95 | 端到端 P95 | 平均 token | 每问成本 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 纯向量冷态 | 1.00 | 0.00 | 0.00 / 0.00 | 0.85 | 3718.24 ms | 15521.46 ms | 18754.45 ms | 862.0 | 0 分 |
| 纯向量热态 | 1.00 | 0.00 | 0.00 / 0.00 | 0.85 | 88.89 ms | 3774.26 ms | 3845.75 ms | 862.0 | 0 分 |
| 混合检索热态 | 1.00 | 1.00 | 1.00 / 1.00 | 1.00 | 133.72 ms | 4765.43 ms | 4846.09 ms | 1281.2 | 0 分 |

- 混合检索的图查询 P95 为 23.20 ms、图上下文平均 958 token、超时率和截断率均为 0；全部质量门禁通过。纯向量热态在 5 秒端到端门禁下通过，冷态为 18.75 秒并明确失败，说明生产部署必须关注 Ollama 模型预热/驻留，不能把启动顺序误算为图检索收益。
- 两种检索 Recall@K 均为 1.0，召回提升为 0；当前结论仅证明引用闭环和关系答案质量改善，不证明召回率提升。混合平均 token 比纯向量高约 48.6%，需要继续用预算门禁约束。
- 当前只有 6 条事实，尚不能证明 PostgreSQL 大规模容量，但图查询 P95 23.20 ms 远低于 1000 ms 门禁且无超时，因此没有触发专用图存储评估。
- 结果与报告固化在 `backend/evals/results/graph_rag_real_vector.json`、`graph_rag_real_vector_warm.json`、`graph_rag_real_hybrid.json` 及对应 `*_report.json`；冷态报告故意保留 5 秒门禁失败证据。

## 失败分段修复重放与实体建议（2026-08-11）

- 灰度配置新增 `maxJsonRepairAttempts`，默认 0、最大 2；未显式启用时 malformed JSON 只失败一次，不会隐式增加 token 或费用。模型调用、解析错误、原始输出、repair strategy、token 和成本均写入候选或 `graph_build_runs.stats`。
- `POST /api/v1/knowledge-bases/{kb_id}/graph/extraction/runs/{run_id}/retry` 只接受历史运行 ID；服务从该运行的 `failed_segments` 解析分段，再次校验工作区、知识库、启用文档和分段。客户端不能传任意 segment ID，来源失效时记录不可重试失败。
- 修复顺序为“严格解析 → 显式预算开启时保守本地语法修复 → 本地修复失败后才调用 LLM 修复”。本地修复仅处理已知字段缺冒号/缺字符串起始引号，不改变字段值；修复结果仍必须通过 JSON 结构、候选上限和证据逐字存在校验。
- 真实失败运行首次按一次 LLM 修复重放：2 次模型调用、805 token、仍失败；加入解析错误提示后再次重放为 833 token，模型仍确定性复现错误，两次失败均保留审计。随后保守本地修复以 1 次模型调用、346 token 成功，生成 3 个 `pending` 候选、拒绝 1 个不合规候选、自动物化事实为 0。
- 新增候选级只读 `disambiguation` 接口，在当前工作区/知识库最多 1000 个启用实体内有界排序，返回规范名、已有别名、类型、名称/证据相似理由、分数和提及数。只有 NFKC 规范等价且类型兼容标记 `safe_auto_merge=true`；已有别名和语义近似仍要求人工确认，接口固定返回 `automatic_merge_performed=false`。
- 真实数据库验证：修复产生的 3 个新候选因当前图中没有相关实体而返回空建议；既有“千智”候选准确返回同作用域“千智”实体，分数 1.0、规范等价且类型兼容，但未执行任何合并。
- 本轮完整 Graph RAG 专项回归为 `64 passed`，Ruff、Python 编译和 `alembic check` 均通过；该阶段数据库与唯一 head 为 `20260811_0048`；本轮后续已安全升级并行迁移，当前数据库与唯一 head 为 `20260811_0049`。Graph 改动仍只有请求/日志 JSON 契约，无 Graph schema 迁移。

## 独立图结果预算、真实 Recall lift 与消歧反馈（2026-08-11）

- 修复统一检索把图结果上限错误复用向量 `top_k` 的问题。新增 `graphMaxResults`（默认 20、范围 1–100），并在调用图服务时再与 `graphMaxNodes` 取最小值；该字段已贯通 Retrieve schema、Agent `knowledge_search`、真实评测采集器和 `knowledge_queries.retrieval_config`。
- 原实现按向量重叠优先排序后执行 `[:top_k]`，当向量 `top_k=1` 时，图扩展即使找到新来源也必然被截掉。修复后向量结果数量和图事实数量分别受 `top_k` 与 `graphMaxResults` 控制，仍共同受节点、超时和上下文 token 门禁约束。
- 新增真实人工难例 `graph_rag_real_recall_lift_eval.json`：向量 `top_k=1`、图结果上限 8，问题同时询问千智与 Sim、Dify 的关系，金标准包含两个来源分段和三条关系事实。

| 运行 | Vector Recall@K | Hybrid Recall@K | Recall lift | 引用覆盖率 | 关系事实/三元组 | 答案关键词 | 图查询 P95 | 端到端 P95 | token | 成本 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 纯向量 | 0.50 | 0.50 | 0.00 | 0.00 | 0.00 / 0.00 | 0.40 | 0 ms | 15088.03 ms | 158 | 0 分 |
| 混合检索 | 0.50 | 1.00 | **+0.50** | 1.00 | 1.00 / 1.00 | 0.80 | 27.44 ms | 5035.17 ms | 414 | 0 分 |

- 混合检索在 219 token 图上下文内补回第二个来源分段和 Dify/Sim 关系事实，无超时；最小 Recall lift 0.5、引用/关系 1.0、答案关键词 0.8、图 P95 1000 ms、端到端 P95 6000 ms 等门禁全部通过。纯向量基线按相同门禁明确失败。
- 新增 `POST /api/v1/knowledge-bases/{kb_id}/graph/extraction/candidates/{candidate_id}/disambiguation/feedback`，要求 `knowledge.edit` 与 CSRF。反馈包含 subject/object、作用域内实体 ID、`relevant/not_relevant/unsure`、原因、操作者和时间，并写入候选最近 50 条反馈及 `entity-disambiguation-feedback-v1` 构建审计。
- 建议接口回显当前候选对各实体的最新反馈。真实 PostgreSQL 事务验证中反馈可见、审计运行存在、关系数和事实数均未变化、`automatic_merge_performed=false`；验证数据已回滚。
- 本轮 Graph RAG 专项回归 `67 passed`，Agent 知识工具策略另有 `13 passed`；Ruff、Python 编译通过。新增字段属于请求/日志 JSON 契约，不需要数据库迁移。
## 质量评测与指标台账

评测实现统一维护在 `backend/evals/graph_rag_metrics.py`，不再单独维护评测台账文件。

### 已支持指标

| 指标 | 计算内容 | 当前状态 |
| :--- | :--- | :--- |
| 路由准确率 | `graph_relation` / `vector_first` 与评测集预期路由比较 | 已支持离线计算 |
| Recall@K | 预期来源分段是否出现在检索结果中 | 已支持离线计算 |
| 纯向量/混合召回对照 | 同一响应中纯向量来源与图谱增强后来源的 Recall@K 差值 | 已支持离线计算与质量门禁 |
| 引用覆盖率 | 预期来源分段是否被 `citations`、`graph_results` 或向量结果引用 | 已支持离线计算 |
| 关系事实准确率 | 预期关系事实是否被图谱结果召回 | 已支持离线计算 |
| 关系三元组准确率 | 召回三元组与金标准三元组精确匹配 | 已支持离线计算 |
| 超时与上下文截断 | 图查询超时率、上下文截断率 | 已支持日志复算与质量门禁 |
| 延迟与 token | 检索、答案生成、端到端与图查询 P50/P95，上下文与总 token 样本 | 5 条真实样本已采集；冷/热态分开记录并配置门禁 |
| 人工答案质量 | 答案精确匹配、人工关键词覆盖准确率 | 5 条人工标签已执行；热态纯向量 0.85，混合 1.00 |
| 每问成本 | `usage.cost_cents` / `cost_cents` 平均值 | 本机 Ollama 两组均为 0 分；外部计费模型仍需另行校准 |

### 评测入口与验证

```text
python -m evals.capture_graph_rag_results evals/graph_rag_real_eval.json evals/results/graph_rag_real_hybrid.json --workspace-id default --graph-mode hybrid --answer-model-config-id <local-non-mock-model-id>
python -m evals.graph_rag_metrics evals/graph_rag_real_eval.json evals/results/graph_rag_real_hybrid.json --min-retrieval-recall-lift 0 --max-graph-timeout-rate 0 --max-graph-latency-p95-ms 1000 --max-context-token-avg 1200 --max-end-to-end-latency-p95-ms 6000 --min-citation-coverage 1 --min-relation-fact-accuracy 1 --min-relation-triple-accuracy 1 --min-answer-keyword-accuracy 0.95 --max-cost-cents-avg 0 --output-path evals/results/graph_rag_real_hybrid_report.json
```

当前已提交真实人工标签、纯向量/混合响应快照和验收报告。完整 Graph RAG 专项回归为 `67 passed`，Agent 知识工具策略另有 `13 passed`，Ruff 与 Python 编译检查通过；缺失响应会记录到 `missing_case_ids`，缺失人工答案、关系标签、延迟或成本观测不会被质量门禁当作通过。

### 统一维护规则

- Graph RAG 的检索、路由、引用、评测和质量指标统一更新本台账。
- 知识图谱、图向量融合和存储演进统一更新本文，不再拆分第二本台账。
- 原独立评测记录已合并，本目录不再维护第三份 Graph RAG 台账。

## 风险控制与未决事项

| 原风险 | 已落地控制 | 仍需验证 |
| :--- | :--- | :--- |
| LLM 抽取成本 | 默认关闭；知识库/文档灰度限制模型、token、候选和分段；JSON 修复默认 0、上限 2；失败按历史运行重放并完整记账；本地保守修复优先于额外 LLM 调用 | 外部计费模型需单独授权和校准；修复后的 3 个候选仍待人工质量标注 |
| 实体消歧与事实冲突 | LLM 只生成候选；规范等价或审核人显式确认才合并别名；作用域内建议支持可审计人工反馈和回显；反馈不修改别名/事实；同主谓不同客体并存 | 反馈数据尚少，需更多简称、同名异义和类型不匹配样本校准 |
| 图遍历 token/延迟失控 | 跳数、节点数、独立图结果数、图查询超时、上下文 token 和向量降级门禁均已生效；低 Top-K 难例图 P95 27.44 ms、上下文 219 token、无超时 | 样本规模仍小；需继续压测并监控难例混合 token 从 158 增至 414 |
| 专用图数据库运维成本 | V1 固定 PostgreSQL + PgVector，内部接口保持可替换，不引入新数据库运行依赖 | 只有规模/延迟证据触发 P3 评估 |
| 方案与参考项目被误当实现 | 本轮同步代码基线、Graph/RAG/图向量台账和 67 项专项测试 | 后续每次实施仍需持续同步 |
| 浅克隆参考仓库供应链 | 已固定 commit，并完成许可证、版本、锁依赖与 `pip-audit` 审计；未发现生产代码导入 | 四仓库均未获生产准入，未来引入需完整克隆、签名、SBOM、hash pin 和 CI 扫描 |
| P0 显式格式被误认为 LLM 抽取 | 保留显式解析器用于可重复验证；另建 `llm-candidate-v1` 候选审核链，二者在审计中可区分 | 已完成一次真实非 mock 候选运行；仍不允许把显式解析器或有限样本当作通用自动抽取质量证明 |
| 任意 segment ID 绕过权限 | 统一检索从权限过滤后的 PgVector 结果生成锚点；GraphService 对外部 ID 再按工作区、知识库、文档/分段启用状态求交 | 增加真实跨工作区数据库集成用例 |
| 评测只验证结构 | 已采集 5 条常规样本和 1 条低 Top-K 难例；难例证明混合 Recall 0.5→1.0，且执行引用/关系/答案/P95/token/成本门禁 | Recall lift 目前只有单个难例，需跨知识库/文档复现后才能声明总体质量 |

<!-- graph-scale-benchmark-20260811 -->
## PostgreSQL 图遍历规模门禁（2026-08-17）

- `backend/evals/benchmark_graph_postgres.py` 在真实 PostgreSQL 中构造当前工作区内的临时知识库、文档、分段、实体、关系和事实，执行统一 `GraphService.search_hybrid()`；夹具始终在单一事务中回滚，不污染业务数据。压测报告现按权限锚点、实体候选、关系候选、向量/关系 fact ID 预取、种子事实水合和扩张事实水合记录阶段 P95，超时或取消阶段也会保留完成状态。
- 已定位原 5000 条高扇出超时根因：实体和关系候选均在毫秒级，慢点是直接在高扇出事实集合上执行实体连接、来源校验与排序。`GraphService` 现先按权限过滤后的 `source_segment_id` 或作用域内 `relation_id` 有界预取 fact ID，再只对有限 fact 执行实体连接和来源水合；二跳扩张采用同一策略。
- 候选预取同时校验工作区、知识库、事实启用状态、有效时间、启用文档、启用分段和文档归属，最终水合再次执行完整来源校验，避免无效或越权 fact 抢占候选预算。
- 1000 条事实、1001 个实体、2 跳、`top_k=20`、`max_nodes=50`、1500 ms 超时的 30 次正式测量全部完成：P50 78.766 ms、P95 117.265 ms、超时率 0、最小结果数 20；相对优化前 P95 458.023 ms 明显下降。
- 5000 条单中心高扇出事实、5001 个实体、2 跳、`top_k=20`、`max_nodes=50`、3000 ms 超时的 20 次正式测量全部完成：P50 205.582 ms、P95 263.102 ms、最大值 278.440 ms、超时率 0、最小结果数 20；原预热超时门禁已关闭。
- 两档报告均通过 1000 ms P95、零超时和非空结果门禁并确认事务回滚。该合成结果证明当前 PostgreSQL 查询路径仍有可接受余量，但不等同于生产容量承诺；只有真实灰度规模持续超门禁或出现锁竞争/容量证据时才启动 P3 专用图存储评审。
- 证据：`backend/evals/results/graph_postgres_benchmark_1000.json`、`backend/evals/results/graph_postgres_benchmark_5000.json`；Graph RAG 专项回归为 72 passed。
