# 知识图谱与图向量进度台账

更新时间：2026-08-03

## 台账范围

本台账将知识图谱和图向量融合拆成两条可独立验收的能力线：

- 知识图谱：实体、关系、事实、来源分段、工作区隔离、构建和关系查询。
- 图向量：不复制现有 embedding，使用 PgVector 文本相似度作为向量证据，与图事实置信度按来源分段融合；未来可替换为实体/关系 embedding。

## 当前进度

| 能力 | 阶段 | 状态 | 当前实现 | 验收证据 |
| :--- | :--- | :--- | :--- | :--- |
| 图谱 PostgreSQL Schema | P0 | ✅ 完成 | `graph_entities`、`graph_relations`、`graph_facts`、`graph_build_runs` | Alembic `20260803_0032`，`alembic check` 通过 |
| 显式三元组构建 | P0 | ✅ 完成 | `主体 -- 关系 --> 客体` 解析、来源绑定、工作区/知识库隔离 | Graph RAG P0 测试与本地 PostgreSQL 验证 |
| 关系问题路由 | P1 | ✅ 完成 | `route_graph_query()`，关系问题进入图谱增强 | 路由评测集覆盖 `graph_relation` / `vector_first` |
| 图谱多跳检索 | P1 | ✅ 完成 | PgVector 命中分段作为锚点，最多两跳扩展 | `hop`、`vector_overlap`，真实 PostgreSQL 链路验证 |
| 图向量融合评分 | P1 | ✅ 完成 | `fuse_graph_vector_evidence()` 融合图事实置信度与向量分数 | 共享来源分段的融合排序单元测试 |
| 引用上下文合并 | P1 | ✅ 完成 | 图事实与向量片段去重合并，输出 `G1/V2` 引用 | `context`、`citations` 返回并写入查询台账 |
| Agent 知识检索接入 | P1 | ✅ 完成 | `knowledge_search` 透传图谱开关、跳数、上下文和引用 | Agent 工具契约与服务链路代码 |
| LLM 实体/关系抽取 | P2 | ⏳ 待实现 | 保留候选与证据，尚未接入 LLM 抽取器 | 需要标注集、失败重试和成本上限 |
| 实体消歧与别名 | P2 | ⏳ 待实现 | 当前以规范化名称去重 | 需要别名表、人工审核和冲突策略 |
| 独立实体/关系 Graph Embedding | P3 | ⏳ 评估中 | 暂不复制 embedding，先复用 PgVector 融合层 | 需要规模、延迟、成本和收益基线 |

## 本轮代码变更

- `GraphService` 新增 `fuse_graph_vector_evidence()`，按来源 segment 对齐图事实和 PgVector 命中，输出 `graph_vector_score`、`graph_score`、`vector_score`。
- `build_hybrid_context()` 使用融合分数排序图事实，引用仍保留来源分段、跳数和重叠标记。
- 质量评测保留路由准确率、Recall@K、引用覆盖率、关系事实准确率、关系三元组准确率，并支持延迟/token 样本统计。

## 验收口径

1. 所有图事实必须能回溯到 `source_document_id` 和 `source_segment_id`。
2. 图谱查询必须同时校验 `workspace_id` 与 `knowledge_base_id`。
3. 图向量融合不得绕过 PgVector 原有权限范围，图谱异常必须降级为向量检索。
4. 进入 P2 前补充人工答案集与关系三元组金标准；进入 P3 前对比 PgVector-only、融合层和独立 Graph Embedding 的 Recall@K、P95 延迟、token/存储成本。

## 下一步

1. 采集真实 `/retrieve` 响应快照，运行质量评测并回填指标。
2. 增加图谱构建增量更新、删除和失败重试台账。
3. 设计实体别名与人工审核流程，再评估 LLM 抽取。
4. 只有在融合层无法满足规模或延迟目标时，才引入独立 Graph Embedding 存储。
