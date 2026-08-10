# Graph RAG 与知识图谱进度台账

更新时间：2026-08-10
对应方案：[知识图谱与 Graph RAG 技术方案](../tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md)

## 当前基线

- **状态**：P0 最小闭环、P1 混合检索功能闭环和 P2 文档版本/生产治理基础闭环已完成；真实答案质量验收、孤儿事实自动修复、LLM 抽取和专用图存储评估仍待后续阶段。
- **现有基础**：千智已有文档解析、分段、Embedding、关键词检索、混合检索、重排、元数据过滤、异步索引和查询日志。
- **当前能力**：已新增 PostgreSQL 图实体/关系/事实/构建任务表、显式三元组离线构建服务、来源片段绑定、工作区隔离和只读 Graph RAG 调试 API；PgVector 仍负责原有向量召回，图谱结果可按来源 segment 与向量命中合并，并支持最多两跳扩展、关系问题路由、带去重引用的上下文合并和 `hop/vector_overlap` 标记。
- **当前缺口**：尚无 LLM 实体关系抽取、语义级实体消歧、模糊相对时间推断、社区摘要和正式质量样本；已具备大小写/全半角归一化、别名保留及受控绝对日期抽取，复杂同名实体仍待产品化治理。
- **设计原则**：图谱作为现有 RAG 的可选增强层，不替换现有检索链路；所有图事实必须保留来源和工作区权限边界。
- **版本边界**：V1 先做单知识库、有限文档和离线/灰度验证；生产级增量更新、时间事实和全局社区摘要进入后续阶段。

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
| P1 | 混合检索闭环 | 关系问题路由、一/两跳扩展、上下文合并、引用和日志 | 关系型评测集的引用覆盖率和答案质量优于纯向量基线，且有超时/节点/token 限制 | 功能闭环已完成：默认检索、融合引用、预算降级和离线指标已完成；人工答案集及真实质量/延迟/成本验收待补 |
| P2 | 时间与生产治理 | 增量更新、事实冲突、时间有效期、版本、成本和质量监控 | 重建、删除、权限变更和历史事实查询可验证；具备回滚和审计 | 基础闭环已完成：删除/增量重建、时间事实、冲突裁决、作用域一致性、成功版本快照、失败审计、生产监控和按文档回滚已完成；孤儿事实自动修复待补 |
| P3 | 专用图存储评估 | Neo4j/FalkorDB 等规模评估与迁移方案 | 仅在 PostgreSQL 图表无法满足规模/延迟时引入，完成压测和运维评审 | 未开始 |

## 下一步工作

1. 导入真实知识库样本与人工答案标签，执行纯向量/混合检索的引用覆盖、答案质量、P95 延迟和 token 成本验收。
2. 实现孤儿事实的受控自动修复：仅处理可安全判定的失效来源，保留修复前后审计和人工复核入口。
3. 在评测集和成本门禁稳定后，引入可灰度的 LLM 实体/关系抽取和语义级实体消歧。
4. 仅当 PostgreSQL 图表的规模、遍历延迟或社区分析需求超过当前边界时，评估 Neo4j/FalkorDB 等专用图存储。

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
- 台账已区分已完成的 P0/P1/P2 基础闭环与尚未完成的真实答案质量验收、孤儿事实自动修复、LLM 抽取和 P3 专用图存储评估，避免把未实施能力标为完成。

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
| 延迟与 token | 图查询 P50/P95、上下文 token 均值和样本数 | 已支持日志复算与质量门禁；等待真实样本结论 |

### 评测入口与验证

```text
python -m evals.graph_rag_metrics evals/graph_rag_p1_eval.json <results.json> --min-retrieval-recall-lift 0 --max-graph-timeout-rate 0.05 --max-graph-latency-p95-ms 1500 --max-context-token-avg 2000
```

当前自动化测试覆盖 Graph RAG 路由、上下文、指标和请求契约；缺失响应会记录到 `missing_case_ids`，不会静默计为零分。当前仍没有人工标注答案、真实线上响应快照和正式质量结论。

### 统一维护规则

- Graph RAG 的检索、路由、引用、评测和质量指标统一更新本台账。
- 知识图谱/图向量的数据模型、融合策略和存储演进更新 [`KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md`](KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md)。
- 原独立评测记录已合并，本目录不再维护第三份 Graph RAG 台账。

## 风险与未决事项

- LLM 抽取成本可能高于普通向量索引，必须支持按知识库/文档灰度启用。
- 实体消歧和事实冲突比三元组抽取更容易影响答案质量，需要保留候选和来源，不能简单覆盖。
- 图遍历扩大上下文后可能造成 token 和延迟失控，必须有跳数、节点数和预算门禁。
- 迁移到专用图数据库会引入额外部署、权限同步、备份和运维成本，V1 暂不预设。
- GraphRAG 方案和外部参考项目都不是当前实现证据；实施后必须同步 `CODE_SYNC_BASELINE.md`、RAG 台账和测试。
- 四个参考仓库是浅克隆快照，不能直接作为生产依赖；需要单独做许可证、供应链、版本和漏洞评估。
- 当前 P0 的抽取格式是显式 `主体 -- 关系 --> 客体`，仅用于可重复验证数据库和引用闭环，不代表已经具备 LLM 自动知识抽取能力。
- P1 的向量锚定参数必须来自已完成权限过滤的 PgVector 结果，不能接受跨工作区或跨知识库的任意 segment ID；正式接入时需在统一检索服务内生成并校验该参数。
- 当前评测只验证确定性路由、上下文结构和预期来源，不代表答案正确率；下一步需要接入真实 PgVector 检索结果和人工标注答案，计算 Recall@K、引用覆盖率、关系事实准确率、延迟和成本。
