# 知识图谱与 Graph RAG 技术方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-17
状态：P0/P1/P2 基础闭环、真实灰度验收、失败修复重放和 5000 条合成规模门禁已完成；自动同名异义裁决与生产规模复现待完成
对应台账：[Graph RAG 进度台账](../../progress/GRAPH_RAG_PROGRESS.md)

## 1. 背景与边界

当前千智知识库已在既有文档解析、分段、Embedding、关键词/向量混合检索、重排和查询日志之上建立可选的实体、关系、事实、时间、版本与来源连接。首批单知识库/单文档真实灰度已验证来源和关系答案闭环，但 5 条样本不足以代表总体答案质量。

知识图谱在本方案中不是替换现有 RAG 的新数据库，而是为知识库增加一层可追溯的结构化事实和关系检索能力。第一阶段只服务于复杂问题、关系型问题和需要多跳证据的问题；普通关键词/向量问答继续走现有链路。

本方案不把 PRD 或外部项目的能力当成当前已实现能力。当前实现事实以代码、迁移、测试和 [`CODE_SYNC_BASELINE.md`](../../CODE_SYNC_BASELINE.md) 为准。

## 2. 开源项目调研结论

| 项目 | 主要价值 | 适合借鉴的部分 | 不直接照搬的部分 |
| :--- | :--- | :--- | :--- |
| [Microsoft GraphRAG](https://github.com/microsoft/graphrag) | 离线从非结构化文本抽取实体/关系，做社区发现和分层摘要 | 抽取流水线、社区摘要、全局问题与局部问题分流、成本提示 | 默认批处理成本高，Parquet 输出和独立向量存储不适合直接替换千智现有工作区 RAG |
| [HKUDS LightRAG](https://github.com/HKUDS/LightRAG) | 轻量图增强 RAG，强调实体关系与向量检索结合 | 增量插入、实体/关系双层检索、低侵入的混合召回 | 不能直接采用其服务边界和存储方式，需重新接入千智工作区权限与来源模型 |
| [Zep Graphiti](https://github.com/getzep/graphiti) | 面向 Agent 的时间知识图谱和上下文图 | 事实有效期、事件/episode 来源、增量更新、时间查询、混合检索 | 其图数据库和 Agent Memory 运行边界不同于千智知识库，不能把对话记忆和工作区知识默认混为一体 |
| [Neo4j GraphRAG for Python](https://github.com/neo4j/neo4j-graphrag-python) | 官方可组合的图检索、Cypher、向量和 KG Builder 组件 | Retriever 抽象、图遍历与向量检索组合、可测试的组件边界 | 引入 Neo4j 会增加部署、权限同步和运维成本，V1 不应因为参考项目而强制新增图数据库 |

调研判断：四个项目均值得作为参考样本。千智最适合采用“LightRAG 的增量混合检索 + Graphiti 的来源/时间事实模型 + Microsoft GraphRAG 的社区摘要思路 + Neo4j GraphRAG 的 Retriever 接口边界”，而不是复制任一项目的完整实现。

本地代码快照位于 `reference-projects/`：`microsoft-graphrag`（HEAD `14a00ad`）、`lightrag`（HEAD `301e715`）、`graphiti`（HEAD `7cf0cab`）和 `neo4j-graphrag-python`（HEAD `5a78f7e`）。这些快照用于架构研究，不是千智的运行时依赖；许可证、版本、供应链与漏洞扫描见[参考项目合规审计](../../reference/GRAPH_RAG_REFERENCE_PROJECTS_COMPLIANCE.md)。

代码级调研进一步确认：LightRAG 已将 KV、Vector、Graph 存储抽象和 workspace namespace 分开；Graphiti 将 episode 作为事实来源，并在节点/边上保留创建时间和有效/失效时间；Microsoft GraphRAG 将 Basic、Local、Global、DRIFT 查询分流；Neo4j GraphRAG 则把 Retriever、HybridRetriever、Text2Cypher、KG Builder 和生成层拆成可组合组件。这些事实支持千智先定义内部 `GraphRetriever` 与 `GraphBuildRun` 边界，再决定是否引入专用图数据库。

## 3. 千智目标架构

```text
知识库文档
  → 现有解析 / 分段 / 清洗
  → Governed Graph Extractor（知识库/文档灰度、模型/token/分段预算）
  → Candidate Store（原始候选、逐字证据、来源、置信度）
  → Human Review（接受/拒绝、规范名覆盖）
  → Graph Resolver（实体归一化、别名合并、冲突事实并存）
  → Workspace Graph Store（工作区隔离）
  → Graph Index（实体/关系关键词、向量、邻接索引）

用户问题
  → Query Planner 判断普通问题 / 关系问题 / 多跳问题 / 全局问题
  → 现有向量、关键词、重排检索
  → 图谱实体召回与邻居扩展
  → 证据合并、去重、来源过滤
  → Agent / RAG 生成答案和引用
```

### 3.1 图谱最小数据模型

第一版建议将图谱数据按工作区和知识库隔离，并保留原始证据，不只保存 LLM 生成的三元组：

- `graph_entities`：实体名称、规范名称、类型、摘要、Embedding、`workspace_id`、`knowledge_base_id`。
- `graph_relations`：源实体、目标实体、关系类型、置信度、状态和唯一性键。
- `graph_facts`：关系对应的事实文本、有效起止时间、来源段落、来源文档、文档版本和构建任务。
- `graph_document_versions`：文档级不可变事实快照、唯一活动状态、前序版本和回滚时间线。
- `graph_mentions`：实体/关系在文档段落中的出现位置，用于引用和回溯；当前以 `graph_facts.source_segment_id` 满足最小闭环，独立 mention 表待语义抽取阶段评估。
- `graph_build_runs`：抽取模型、提示版本、输入文档版本、状态、错误、成本和统计；回滚也作为独立任务审计。

当前 PostgreSQL 已落地 `graph_entities`、`graph_relations`、`graph_facts`、`graph_document_versions`、`graph_build_runs`；PgVector 仍由现有向量表负责，不在图表重复存储。

### 3.2 来源与权限

- 每条实体、关系和事实必须能回溯到一个或多个 `knowledge_document` / `document_segment`。
- 图谱查询必须先按 `workspace_id`、知识库授权和文档可见性过滤，再做邻居扩展；禁止先查全局图再在结果层过滤。
- 删除或重建文档时，相关 fact、无引用 relation 和无引用 entity 进入可回收状态，不允许残留跨知识库事实；当前已在文档删除路径落地首个清理切片。
- 生成答案仍使用现有引用模型，图谱只提供结构化检索证据，不直接成为无来源答案。

### 3.3 抽取与一致性

第一阶段采用异步、可重跑的流水线：

1. 从已完成解析的文档段落抽取候选实体、关系和事实。
2. 使用规范化名称、类型和工作区范围做实体解析，保留别名和冲突候选。
3. 关系去重使用确定性自然键，事实不覆盖历史事实，而是记录状态和有效时间；检索阶段对同一主体/关系的不同客体标记冲突组，并支持 `all`、`prefer_vector`、`prefer_latest` 三种返回策略。
4. 失败任务可重试；抽取版本变化时通过 `graph_build_runs` 支持增量重建。
5. 只有通过来源、权限和质量校验的事实才进入检索索引。

不要在第一版允许 LLM 直接修改已经确认的事实；事实写入应由抽取任务产生，人工编辑和治理另行设计。

## 4. 检索策略

### 4.1 查询路由

- **普通事实问答**：沿用现有向量 + 关键词 + 重排链路。
- **实体关系问答**：实体识别后检索一跳或两跳邻居，并与文本证据合并。
- **多跳问答**：限制跳数、节点数量和 token 预算，按来源段落补充证据。
- **全局问题**：在图谱规模和摘要准备充分后，使用社区摘要；V1 默认关闭，避免高成本和不稳定答案。
- **时间问题**：只有存在有效时间字段时才启用时间过滤；当前支持显式 `[YYYY-MM-DD..YYYY-MM-DD]`、受控绝对日期表达（`自…起`、`截至…`、`…至…`）和 `asOf` 查询；模糊相对时间不自动推断。

### 4.2 结果格式

图谱检索结果应统一转换为现有 RAG 上下文格式，至少包含：

```json
{
  "kind": "graph_fact",
  "subject": "实体 A",
  "predicate": "关系",
  "object": "实体 B",
  "evidence_segment_ids": ["segment_x"],
  "confidence": 0.86,
  "valid_from": null,
  "valid_to": null
}
```

这样可以复用现有引用、日志和 Agent 上下文，不让 Agent 感知底层存储差异。

## 5. 分阶段实施建议

### P0：概念验证

- 只针对一个知识库和有限文档启用。
- 定义实体、关系、事实、来源和构建任务 schema。
- 使用现有 PostgreSQL 增加最小图表，暂不引入 Neo4j。
- 提供离线构建和调试查询，不接入默认问答路径。

### P1：混合检索闭环

- 增加关系问题识别和一/两跳图扩展。
- 与现有多知识库检索、重排、引用和查询日志打通。
- 加入图谱召回开关、超时、最大节点数和 token 预算。
- 建立“向量 RAG vs 图增强 RAG”离线评测集。

当前已完成 P1 的首个切片：`GraphService.search_hybrid()` 可以接收已授权的 PgVector 命中分段 ID，召回同一工作区/知识库的图事实，并做最多两跳扩展；`route_graph_query()` 负责关系问题路由，`build_hybrid_context()` 负责图事实与向量片段合并、上下文截断和引用去重。结果保留来源段落和 `hop/vector_overlap` 标记。该能力已接入 `KnowledgeService.retrieve()`；关系问题自动增强，普通问题仍向量优先，且图谱异常自动降级。

### P2：生产化增强

- 增量更新、实体合并治理、事实冲突和时间有效期。
- 评估社区摘要、全局问题和独立图索引。
- 根据规模和查询延迟再评估 Neo4j、FalkorDB 等专用图存储。
- 增加审计、版本、回滚、成本和质量监控。

当前 P2 已完成作用域一致性、生产治理、版本回滚、孤儿事实修复和 LLM 失败分段重放；重放只从历史审计解析分段并重新校验来源。JSON 修复默认关闭、上限 2，本地保守语法修复优先，失败后才调用 LLM，候选仍不自动物化。候选级只读实体建议提供名称、别名、类型和证据上下文排序，但不执行语义近似自动合并。剩余缺口是同名异义人工样本校准与更大规模质量验收。

## 6. 关键约束与验收指标

- 图谱能力必须可关闭，关闭后现有 RAG 行为不变。
- 任意图谱答案必须有可定位的文档/段落证据，不能只展示三元组。
- 跨工作区、跨知识库和未授权文档不可通过图遍历泄露。
- P1 重点评测实体识别准确率、关系事实准确率、引用覆盖率、答案正确率、召回延迟和单问成本。
- 只有当图增强在目标关系型问题集上显著优于现有 RAG，才进入默认路径。

## 7. V1 推荐落地形态

V1 不直接绑定 Neo4j、FalkorDB 或 Graphiti 运行时，而是在现有 PostgreSQL 中增加最小图谱表和服务接口：

```text
GraphBuildService
  → GraphEntityResolver
  → GraphStore（PostgreSQL adapter）
  → GraphRetriever
  → Existing RAG Context / Citation Formatter
```

内部接口建议保持后端无关：

- `build_graph(document_ids, build_run_id)`：从已解析段落构建实体、关系、事实和 mention。
- `search_graph(query, workspace_id, knowledge_base_ids, filters)`：返回带来源段落的结构化事实。
- `expand_graph(entity_ids, hops, limits)`：受限扩展邻居，强制携带工作区和知识库过滤条件。
- `format_graph_evidence(results)`：转换为现有 RAG 上下文和引用格式。

这样可以先验证关系型问题价值；当数据规模、图遍历延迟或社区分析需求证明 PostgreSQL 不足时，再增加 Neo4j/FalkorDB adapter，而不改动 Agent、RAG 和引用层。

## 8. 当前实现状态

P0/P2 数据基线已落地：PostgreSQL 模型包含 `graph_entities`、`graph_relations`、`graph_facts`、`graph_build_runs`、`graph_document_versions` 和 `graph_extraction_candidates`；知识库/文档保存灰度配置。`GraphService` 支持显式三元组、来源绑定、隔离查询、版本治理和 PgVector 融合，`GraphExtractionService` 支持受控 LLM 候选抽取与人工审核。实库已执行经过 `20260811_0047`（当前为并行的集成执行审计迁移 0049），候选表 23/23 列有注释；真实灰度 6 条事实全部具备有效来源和证据。

P2 已具备受控候选抽取、失败重放和实体建议能力，但明确不做自动事实写入或语义近似自动合并；建议支持人工相关性反馈审计与回显，反馈本身不修改实体。P1 将向量 `top_k` 与图事实 `graphMaxResults` 解耦后，真实低 Top-K 难例的混合 Recall@K 从 0.5 提升到 1.0，引用与关系准确率为 1.0、图查询 P95 27.44 ms。普通向量/关键词行为保持不变，当前没有 PostgreSQL 不足证据，V1 不引入专用图数据库。本文件的完整实施状态见[Graph RAG 进度台账](../../progress/GRAPH_RAG_PROGRESS.md)。

<!-- graph-scale-benchmark-20260811 -->
## 9. PostgreSQL 规模基线与迁移判据（2026-08-17）

图检索采用两阶段事实读取：第一阶段通过权限过滤后的 PgVector 分段锚点或作用域内关系 ID，结合工作区、知识库、有效时间、启用文档/分段与文档归属，有界取得 fact ID；第二阶段仅对这些 fact 执行实体连接、来源水合、排序和二跳扩张，并再次验证完整来源范围。这使高扇出查询不再直接扫描和连接大事实集合，同时保持越权事实不能进入候选预算。

事务回滚式合成基线显示：1000 条事实 30 次两跳查询 P95 为 117.265 ms，5000 条单中心高扇出事实 20 次 P95 为 263.102 ms，均无超时并通过 1000 ms 门禁。压测器同时输出每个数据库阶段的 P95，便于继续定位关系候选、fact ID 预取或水合瓶颈。该结果支持 V1 继续使用 PostgreSQL + PgVector；只有真实生产规模持续超门禁或出现容量、锁竞争证据时，才评估 Neo4j/FalkorDB adapter 及其部署、权限同步、备份和运维成本。
