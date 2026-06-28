# 千智 RAG 开发进度台账

更新时间：2026-06-27（统一向量/关键词总表、命中结果关联、分段预览、查询日志 API 完成）
参考项目：Dify（GitHub）
开发基线：Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL(PgVector) + Redis/Celery
         Next.js 15 + React + TypeScript + Zustand 5

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始 |
| 进行中 | 当前正在开发 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | 对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. 知识库数据模型 | P0 | ✅ 已完成 | 90% |
| 2. 文档提取器 | P0 | ✅ 已完成 | 65% |
| 3. 文本切分器 | P0 | ✅ 已完成 | 55% |
| 4. 嵌入模型集成 | P0 | ✅ 已完成 | 60% |
| 5. 向量存储（PgVector） | P0 | ✅ 已完成 | 75% |
| 6. 关键词检索（PG 全文） | P0 | ✅ 已完成 | 65% |
| 7. 索引构建管线 | P0 | ✅ 已完成 | 60% |
| 8. 检索服务 | P0 | ✅ 已完成 | 85% |
| 9. 数据后处理（重排/过滤） | P1 | ✅ 已完成 | 80% |
| 10. 知识库管理 API | P0 | ✅ 已完成 | 90% |
| 11. 知识库检索节点 | P0 | ✅ 已完成 | 55% |
| 12. 前端知识库管理 | P1 | ✅ 已完成 | 70% |
| 13. 前端检索测试界面 | P1 | ✅ 已完成 | 50% |
| 14. 异步索引任务 | P1 | ✅ 已完成 | 50% |
| 15. 多模态支持 | P2 | ✅ 已完成 | 50% |
| 16. 重排模型集成 | P2 | ✅ 已完成 | 65% |
| 17. 原始文件预览/下载 | P0 | ✅ 已完成 | 80% |
| 18. 查询日志记录 | P1 | ✅ 已完成 | 85% |
| 19. 处理规则配置 | P1 | ✅ 已完成 | 60% |
| 20. Embedding 缓存 | P1 | ✅ 已完成 | 70% |
| 21. 元数据过滤 | P1 | ✅ 已完成 | 70% |
| 22. 知识库统计 API | P1 | ✅ 已完成 | 80% |
| 23. 统一向量总表 | P1 | ✅ 已完成 | 85% |
| 24. 统一关键词总表 | P1 | ✅ 已完成 | 85% |
| 25. 命中结果关联存储 | P1 | ✅ 已完成 | 75% |
| 26. 分段效果预览 API | P1 | ✅ 已完成 | 80% |
| 27. 查询日志列表 API | P1 | ✅ 已完成 | 85% |

---

## 二、后端模块

### RP-1：知识库数据模型 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| KnowledgeBase ORM | ✅ 已完成 | `models/dataset.py::Dataset` | 知识库定义表 |
| KnowledgeDocument ORM | ✅ 已完成 | `models/dataset.py::Document` | 知识库文档表 |
| DocumentSegment ORM | ✅ 已完成 | `models/dataset.py::DocumentSegment` | 文档片段表 |
| KnowledgeProcessRule ORM | ✅ 已完成 | `models/dataset.py::DatasetProcessRule` | 处理规则表 |
| KnowledgeQuery ORM | ✅ 已完成 | `models/dataset.py::DatasetQuery` | 查询记录表 |
| Auto create_all | ✅ 已完成 | — | 启动时自动建表 |

**已实现文件**：`backend/app/models/knowledge.py`

**实体设计**（参考 Dify）：

```python
class KnowledgeBase(Base):
    id: str                    # 知识库 ID
    workspace_id: str          # 工作区 ID
    name: str                  # 知识库名称
    description: str           # 描述
    embedding_model: str       # 嵌入模型名称
    embedding_provider: str    # 嵌入模型提供者
    retrieval_config: dict     # 检索配置（JSON）
    indexing_technique: str    # high_quality / economy
    created_at / updated_at

class KnowledgeDocument(Base):
    id: str
    knowledge_base_id: str     # 所属知识库
    workspace_id: str
    name: str                  # 文档名称
    content: str               # 原始内容
    file_id: str               # 关联文件 ID
    source_type: str           # upload / url / manual
    status: str                # pending / processing / completed / error
    word_count / token_count
    error_message: str

class DocumentSegment(Base):
    id: str
    knowledge_base_id: str
    document_id: str
    workspace_id: str
    content: str               # 片段内容
    token_count: int
    keywords: list[str]        # 关键词
    vector_id: str             # 向量存储中的 ID
    hit_count: int             # 命中次数
    enabled: bool
```

**对标差距分析**：

| Dify 能力 | 千智 MVP | 说明 |
| :--- | :--- | :--- |
| 多租户 + 权限 | workspace_id | 简化为工作区隔离 |
| 多种数据源 | upload + manual | MVP 不支持 Notion/Web |
| 索引状态机 | 简化状态 | pending/processing/completed/error |
| 外部知识库 | 不支持 | 仅内部知识库 |
| 归档功能 | 不支持 | MVP 仅启用/禁用 |

---

### RP-2：文档提取器 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseExtractor 抽象基类 | ✅ 已完成 | `core/rag/extractor/extractor_base.py` | 提取器接口定义 |
| ExtractProcessor 统一调度 | ✅ 已完成 | `core/rag/extractor/extract_processor.py` | 按文件类型路由提取器 |
| PDF 提取器 | ✅ 已完成 | `core/rag/extractor/pdf_extractor.py` | PyMuPDF |
| TXT 提取器 | ✅ 已完成 | `core/rag/extractor/text_extractor.py` | 纯文本读取 |
| Markdown 提取器 | ✅ 已完成 | `core/rag/extractor/markdown_extractor.py` | MD 解析 |
| Word 提取器 | ✅ 已完成 | `core/rag/extractor/docx_extractor.py` | python-docx |
| Excel 提取器 | ✅ 已完成 | `core/rag/extractor/excel_extractor.py` | openpyxl |
| HTML 提取器 | ✅ 已完成 | `core/rag/extractor/html_extractor.py` | HTML→文本 |
| CSV 提取器 | ✅ 已完成 | `core/rag/extractor/csv_extractor.py` | CSV 解析 |
| CleanProcessor 清洗 | ✅ 已完成 | `core/rag/cleaner/clean_processor.py` | 预处理规则 |

**已实现文件**：`backend/app/core/rag/extractor/`

**目录结构**：

```
backend/app/core/rag/extractor/
├── __init__.py
├── base.py              # BaseExtractor 抽象类
├── extract_processor.py # 统一调度器
├── pdf_extractor.py     # PDF 提取
├── text_extractor.py    # TXT 提取
└── markdown_extractor.py # MD 提取
```

**Dify 对标能力**：

| Dify 支持格式 | 千智 MVP | 后续扩展 |
| :--- | :--- | :--- |
| PDF ✅ | MVP | — |
| TXT ✅ | MVP | — |
| Markdown ✅ | MVP | — |
| Word (.docx) | 后续 | P1 |
| Excel (.xlsx) | 后续 | P1 |
| HTML | 后续 | P1 |
| CSV | 后续 | P2 |
| PPT/PPTX | 后续 | P2 |
| Web 抓取 | 后续 | P2 |
| Notion | 后续 | P3 |

---

### RP-3：文本切分器 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseSplitter 抽象基类 | ✅ 已完成 | `core/rag/splitter/text_splitter.py` | 切分器接口 |
| RecursiveCharacterSplitter | ✅ 已完成 | `RecursiveCharacterTextSplitter` | 递归字符切分 |
| 分隔符配置 | ✅ 已完成 | `separators=["\n\n", "。", ". ", " "]` | 中英文分隔符 |
| chunk_size / chunk_overlap | ✅ 已完成 | 可配置 | 块大小和重叠 |
| 文档→片段转换 | ✅ 已完成 | `split_documents()` | 生成 Document 列表 |

**已实现文件**：`backend/app/core/rag/splitter/`

**Dify 切分模式对标**：

| 模式 | Dify 实现 | 千智 MVP |
| :--- | :--- | :--- |
| automatic | 系统预设规则 | ✅ 支持 |
| custom | 用户自定义规则 | ✅ 支持 |
| hierarchical | 父子文档 | P2 |

**处理规则实体**：

```python
class ProcessingRule(BaseModel):
    mode: str                    # automatic / custom
    pre_processing_rules: list   # 预处理规则
    segmentation: Segmentation
        separator: str           # 分隔符
        max_tokens: int          # 最大 token 数
        chunk_overlap: int       # 重叠数
```

---

### RP-4：嵌入模型集成 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseEmbedding 抽象基类 | ✅ 已完成 | `core/rag/embedding/embedding_base.py` | 嵌入模型接口定义 |
| OpenAI Embedding | ✅ 已完成 | — | OpenAI 兼容 API |
| 批量文档向量化 | ✅ 已完成 | `embed_documents()` | 批量编码 |
| 查询文本向量化 | ✅ 已完成 | `embed_query()` | 单次编码 |
| 异步向量化 | ✅ 已完成 | `aembed_documents()` | 异步批量 |
| CachedEmbedding | ✅ 已完成 | `core/rag/embedding/cached_embedding.py` | Redis + DB 双层缓存 |
| EmbeddingCache 模型 | ✅ 已完成 | `models/dataset.py::Embedding` | 向量缓存表 |

**已实现文件**：
- `backend/app/core/rag/embedding/base.py`
- `backend/app/core/rag/embedding/openai_embedding.py`
- `backend/app/core/rag/embedding/cached_embedding.py`
- `backend/app/models/embedding_cache.py`

**缓存策略**：
- 查询向量：Redis 缓存，TTL 10 分钟
- 文档向量：DB 缓存表，永久存储
- 缓存键：文本 MD5 hash，相同文本始终命中同一缓存

---

### RP-5：向量存储（PgVector） ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseVectorStore 抽象基类 | ✅ 已完成 | `core/rag/datasource/vdb/vector_base.py` | 向量存储接口 |
| PgVectorStore 实现 | ✅ 已完成 | PostgreSQL + pgvector | 余弦相似度搜索 |
| 统一向量总表 | ✅ 已完成 | `rag_vectors` 单表 + kb_id 隔离 | 替代按 KB 建表方案 |
| 向量创建 | ✅ 已完成 | `create()` | 批量创建向量 |
| 向量添加 | ✅ 已完成 | `add_texts()` | 添加新向量 |
| 向量相似度搜索 | ✅ 已完成 | `search_by_vector()` | 余弦相似度 |
| 向量删除 | ✅ 已完成 | `delete_by_ids()` | 按 ID 删除 |
| 集合管理 | ✅ 已完成 | `delete_collection()` | 删除整个集合 |
| VectorFactory | ✅ 已完成 | 工厂模式创建 | 支持扩展 |
| 元数据过滤 | ✅ 已完成 | `metadata_filter` 参数 | JSONB 条件过滤 |

**已实现文件**：`backend/app/core/rag/vector_store/`

**统一总表架构**：
- 所有知识库共享 `rag_vectors` 单表，通过 `knowledge_base_id` 字段隔离
- 统一 HNSW 索引，支持跨库全局向量检索
- 删除知识库时仅删除该库的向量数据，不影响其他库

**PgVector 依赖**：

```
# 数据库扩展
CREATE EXTENSION IF NOT EXISTS vector;

# Python 依赖
pip install pgvector psycopg2-binary
```

**Dify 对标能力**：

| 能力 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 向量数据库支持 | 20+ 种 | 1 种（PgVector） |
| 相似度算法 | 余弦/内积/L2 | 余弦相似度 |
| 混合检索 | 向量+全文 | 向量+PG 全文 |
| 多模态向量 | 支持 | P2 |

---

### RP-6：关键词检索（PG 全文） ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseKeywordStore 抽象基类 | ✅ 已完成 | `core/rag/datasource/keyword/keyword_base.py` | 关键词检索接口 |
| PG 全文检索实现 | ✅ 已完成 | `core/rag/datasource/keyword/jieba/` | tsvector + tsquery |
| 统一关键词总表 | ✅ 已完成 | `rag_keywords` 单表 + kb_id 隔离 | 替代按 KB 建表方案 |
| 关键词索引构建 | ✅ 已完成 | `add_texts()` | 构建倒排索引 |
| 关键词搜索 | ✅ 已完成 | `search()` | 全文匹配 |
| 关键词删除 | ✅ 已完成 | `delete_by_ids()` | 清理索引 |

**已实现文件**：`backend/app/core/rag/keyword/`

**统一总表架构**：
- 所有知识库共享 `rag_keywords` 单表，通过 `knowledge_base_id` 字段隔离
- 统一 GIN 索引，支持跨库全局关键词检索

**PG 全文检索方案**：

```sql
-- 利用 PostgreSQL 内置全文检索
ALTER TABLE document_segments ADD COLUMN tsv tsvector;
UPDATE document_segments SET tsv = to_tsvector('chinese', content);
CREATE INDEX idx_segments_tsv ON document_segments USING GIN(tsv);

-- 搜索
SELECT * FROM document_segments
WHERE tsv @@ to_tsquery('chinese', '查询词');
```

---

### RP-7：索引构建管线 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseIndexProcessor 抽象基类 | ✅ 已完成 | `core/rag/index_processor/index_processor_base.py` | 索引处理器接口 |
| ParagraphIndexProcessor | ✅ 已完成 | 段落索引 | 完整管线 |
| extract（提取） | ✅ 已完成 | 调用 ExtractProcessor | 文档内容提取 |
| transform（转换） | ✅ 已完成 | 清洗+切分 | 生成文档片段 |
| load（加载） | ✅ 已完成 | 向量+关键词存储 | 写入索引 |

**已实现文件**：`backend/app/core/rag/index_processor/`

**完整索引流程**（对标 Dify）：

```
1. extract()   → 读取文档内容（PDF/TXT/MD）
      ↓
2. clean()     → 预处理（去除停用词/空白/URL）
      ↓
3. transform() → 切分文档（RecursiveCharacterSplitter）
      ↓
4. embed()     → 向量化每个 chunk（OpenAI Embedding）
      ↓
5. load()      → 存储到向量库 + 关键词索引
      ↓
6. save_segments() → 保存片段到 PostgreSQL
```

---

### RP-8：检索服务 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| RetrievalService | ✅ 已完成 | `core/rag/datasource/retrieval_service.py` | 检索服务主类 |
| 语义检索 | ✅ 已完成 | `search_by_vector()` | 向量相似度搜索 |
| 全文检索 | ✅ 已完成 | `search_by_full_text()` | PG 全文搜索 |
| 混合检索 | ✅ 已完成 | 语义+全文加权重排合并 | 完整实现 |
| 关键词检索 | ✅ 已完成 | 纯关键词匹配 | 精确匹配 |
| 检索配置 | ✅ 已完成 | `core/rag/entities/retrieval_config.py` | 检索参数 |
| 重排配置 | ✅ 已完成 | `reranking_config` | 加权/模型重排 |
| 元数据过滤 | ✅ 已完成 | `metadata_filter` | JSONB 条件过滤 |
| 多知识库检索 | ❌ 未完成 | 路由检索 | P2 扩展 |

**已实现文件**：`backend/app/core/rag/retrieval/`

**检索配置增强**：
```python
class RetrievalConfig:
    search_method: RetrievalMethod       # 检索方法
    top_k: int                           # 返回数量
    score_threshold: float               # 分数阈值
    reranking_config: RerankingConfig    # 重排配置
    metadata_filter: MetadataFilter      # 元数据过滤
```

**重排模式**：
- `weighted_score`: 向量分数和关键词分数按权重合并
- `reranking_model`: 使用外部重排模型（待接入）

**Dify 检索方法对标**：

```python
class RetrievalMethod(StrEnum):
    SEMANTIC_SEARCH = "semantic_search"     # 语义检索
    FULL_TEXT_SEARCH = "full_text_search"   # 全文检索
    HYBRID_SEARCH = "hybrid_search"         # 混合检索
    KEYWORD_SEARCH = "keyword_search"       # 关键词检索
```

**检索配置**：

```python
class RetrievalConfig(BaseModel):
    search_method: str           # 检索方法
    top_k: int                   # 返回结果数量
    score_threshold: float       # 分数阈值
    reranking_enable: bool       # 是否启用重排
    reranking_model: dict        # 重排模型配置
```

---

### RP-9：数据后处理（重排/过滤） ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| ScoreFilter | ✅ 已完成 | `core/rag/rerank/base.py` | 分数过滤+截断 |
| 分数阈值过滤 | ✅ 已完成 | 基础能力 | 低于阈值的结果过滤掉 |
| Top-K 截断 | ✅ 已完成 | 基础能力 | 只保留前 K 条 |
| 加权重排 | ❌ 未完成 | P2 | 混合检索时需要 |
| 模型重排 | ❌ 未完成 | P2 | 需要额外模型 |

**已实现文件**：`backend/app/core/rag/rerank/base.py`

**增强能力**：

| 能力 | 状态 | 说明 |
| :--- | :--- | :--- |
| 分数阈值过滤 | ✅ | 基础能力 |
| Top-K 截断 | ✅ | 基础能力 |
| 加权重排 | ✅ | `weighted_rerank.py` - 向量+关键词加权 |
| 模型重排 | ✅ | `rerank_model.py` - Cohere API 兼容 |
| 混合检索分数标注 | ✅ | semantic_score/keyword_score 标注 |

**已实现文件**：
- `backend/app/core/rag/rerank/base.py` - ScoreFilter
- `backend/app/core/rag/rerank/weighted_rerank.py` - WeightedReranker
- `backend/app/core/rag/rerank/rerank_model.py` - ModelReranker

---

### RP-10：知识库管理 API ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 创建知识库 | ✅ 已完成 | `POST /datasets` | 创建知识库 |
| 知识库列表 | ✅ 已完成 | `GET /datasets` | 分页列表 |
| 知识库详情 | ✅ 已完成 | `GET /datasets/{id}` | 详情信息 |
| 更新知识库 | ✅ 已完成 | `PATCH /datasets/{id}` | 修改配置 |
| 删除知识库 | ✅ 已完成 | `DELETE /datasets/{id}` | 删除+清理索引 |
| 上传文档 | ✅ 已完成 | `POST /datasets/{id}/documents/upload` | 文件上传+触发索引 |
| 文档列表 | ✅ 已完成 | `GET /datasets/{id}/documents` | 文档列表 |
| 删除文档 | ✅ 已完成 | `DELETE /datasets/{id}/documents/{docId}` | 删除+清理索引 |
| 手动添加文档 | ✅ 已完成 | `POST /documents/manual` | 纯文本创建 |
| 检索测试接口 | ✅ 已完成 | `POST /datasets/{id}/retrieve` | 检索知识库 |

**已实现文件**：
- `backend/app/api/v1/knowledge.py`（API 路由）
- `backend/app/services/knowledge_service.py`（Service 层）
- `backend/app/repositories/knowledge_repository.py`（Repository 层）
- `backend/app/schemas/knowledge.py`（请求/响应 Schema）

**API 设计**：

```
# 知识库管理
POST   /api/v1/knowledge-bases                           # 创建
GET    /api/v1/knowledge-bases                           # 列表
GET    /api/v1/knowledge-bases/{id}                      # 详情
PATCH  /api/v1/knowledge-bases/{id}                      # 更新
DELETE /api/v1/knowledge-bases/{id}                      # 删除

# 文档管理
POST   /api/v1/knowledge-bases/{id}/documents/upload     # 上传文件
POST   /api/v1/knowledge-bases/{id}/documents/manual     # 手动添加
GET    /api/v1/knowledge-bases/{id}/documents            # 列表
GET    /api/v1/knowledge-bases/{id}/documents/{docId}    # 详情
DELETE /api/v1/knowledge-bases/{id}/documents/{docId}    # 删除

# 片段管理
GET    /api/v1/knowledge-bases/{id}/documents/{docId}/segments  # 片段列表
PUT    /api/v1/knowledge-bases/{id}/segments/{segId}     # 更新片段内容/关键词/状态

# 检索
POST   /api/v1/knowledge-bases/{id}/retrieve             # 检索测试

# 统计
GET    /api/v1/knowledge-bases/{id}/statistics           # 知识库统计信息

# 分段预览
POST   /api/v1/knowledge-bases/segmentation/preview      # 分段效果预览

# 查询日志
GET    /api/v1/knowledge-bases/{id}/queries              # 查询日志列表
```

**统计 API 响应**：
```json
{
  "document_count": 10,
  "completed_document_count": 8,
  "segment_count": 45,
  "total_token_count": 12500,
  "total_word_count": 25000
}
```

**检索 API 增强**：
```json
{
  "query": "如何退款",
  "search_method": "hybrid_search",
  "top_k": 5,
  "score_threshold": 0.5,
  "score_threshold_enabled": true,
  "reranking_config": {
    "reranking_enabled": true,
    "reranking_mode": "weighted_score",
    "vector_weight": 0.7,
    "keyword_weight": 0.3
  },
  "metadata_filter": {
    "logical_operator": "and",
    "conditions": [
      {"field": "source", "operator": "eq", "value": "doc1"}
    ]
  }
}
```

---

### RP-11：知识库检索节点 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| KnowledgeNodeHandler | ✅ 已完成 | `core/workflow/nodes/knowledge_retrieval/` | 检索节点处理器 |
| 节点注册 | ✅ 已完成 | NodeRegistry | 已注册到节点系统 |
| 节点配置 Schema | ✅ 已完成 | subBlocks JSON | 知识库选择/top_k/阈值/检索方法 |
| 查询输入 | ✅ 已完成 | 从上游节点获取 query | 支持变量引用 |
| 检索结果输出 | ✅ 已完成 | documents 列表 | 结构化输出 |

**已实现文件**：
- `backend/app/core/nodes/handlers.py`（KnowledgeNodeHandler）
- `backend/app/core/nodes/catalog.py`（节点 Schema 更新为 P0 + 完整 subBlocks）

**节点配置**：

```json
{
  "type": "knowledge-retrieval",
  "name": "知识库检索",
  "config": {
    "knowledgeBaseId": "kb_xxx",
    "query": "{{starter.query}}",
    "topK": 5,
    "scoreThreshold": 0.5,
    "retrievalMethod": "hybrid_search"
  }
}
```

**节点 Handler**：

```python
class KnowledgeRetrievalNodeHandler(NodeHandler):
    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        # 1. 获取查询文本
        # 2. 调用检索服务
        # 3. 格式化结果
        # 4. 返回 outputs
```

**与 Dify 对标**：

| 能力 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 多知识库检索 | 支持 | 单知识库 |
| 元数据过滤 | 支持 | P2 |
| 检索路由 | Function Call / React | 固定配置 |
| 结果格式 | 结构化 | 纯文本列表 |

---

### RP-12：异步索引任务 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| Celery 索引任务 | ✅ 已完成 | `tasks/document_indexing_task.py` | 异步索引任务 |
| 批量索引任务 | ✅ 已完成 | `batch_index_documents_task` | 批量处理 |
| 索引进度更新 | ✅ 已完成 | 实时更新状态 | pending→processing→completed/error |
| 索引失败重试 | ✅ 已完成 | max_retries=3 | 自动重试 |
| Celery 不可用回退 | ✅ 已完成 | Service 层 fallback | 同步执行兜底 |

**已实现文件**：`backend/app/tasks/knowledge_tasks.py`

**Dify 异步索引流程**：

```
上传文档 → 创建 Document 记录(status=pending)
    → 触发 Celery 任务
    → Document.status = processing
    → Extract → Clean → Split → Embed → Store
    → Document.status = completed
    → 失败则 status = error + error_message
```

---

### RP-17：原始文件预览/下载 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 文件下载 API | ✅ 已完成 | `GET /datasets/{id}/documents/{docId}/download` | MinIO 读取原始文件 |
| 文件预览 | ✅ 已完成 | 浏览器内联预览 | PDF/TXT/MD 等格式 |
| 前端下载按钮 | ✅ 已完成 | 文档列表操作列 | 仅上传类型文档显示 |
| Content-Type 适配 | ✅ 已完成 | 按文件后缀设置 | PDF/DOCX/XLSX 等 |
| 手动文档限制 | ✅ 已完成 | — | 手动文档无下载功能 |

**已实现文件**：
- `backend/app/api/v1/knowledge.py`（`GET /{kb_id}/documents/{doc_id}/download`）
- `apps/web/app/api/knowledge/[id]/documents/[docId]/download/route.ts`（前端代理）
- `apps/web/app/knowledge/[id]/page.tsx`（下载按钮）

**对标 Dify**：

| 能力 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 文件预览 | 支持在线预览 | 浏览器内联预览/下载 |
| 多种格式 | PDF/DOCX/XLSX/图片 | PDF/TXT/MD/DOCX/XLSX |
| 缩略图 | 支持 | 不支持 |
| 页码导航 | 支持 | 不支持 |

---

### RP-18：查询日志记录 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| KnowledgeQuery ORM | ✅ 已完成 | `models/dataset.py::DatasetQuery` | 查询记录表 |
| 检索时记录日志 | ✅ 已完成 | 每次检索自动记录 | 查询内容/来源/结果数 |
| 查询日志 API | ✅ 已完成 | `GET /{kb_id}/queries` | 分页查询列表 |
| 前端查询记录页 | ✅ 已完成 | Dify 命中测试日志 | 查询历史展示 |
| 分页支持 | ✅ 已完成 | — | 前后端分页 |

**已实现文件**：
- `backend/app/models/knowledge.py`（KnowledgeQuery ORM）
- `backend/app/services/knowledge_service.py`（retrieve 方法中记录查询）
- `backend/app/api/v1/knowledge.py`（`GET /{kb_id}/queries`）
- `apps/web/app/api/knowledge/[id]/queries/route.ts`（前端代理）
- `apps/web/app/knowledge/[id]/page.tsx`（查询记录 Tab）

**查询记录实体**：

```python
class KnowledgeQuery(Base):
    id: str
    knowledge_base_id: str
    workspace_id: str
    content: str               # 查询内容
    source: str                # api / test / workflow
    source_app_id: str         # 来源应用 ID
    created_by_role: str       # user / end_user
    created_by: str
    created_at / updated_at
```

**对标 Dify**：

| 能力 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 查询记录 | 完整 | 基础记录 |
| 来源追踪 | 完整 | 简化 |
| 命中结果关联 | 支持 | 待实现 |
| 查询统计面板 | 支持 | 待实现 |

---

### RP-19：处理规则配置 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| KnowledgeProcessRule ORM | ✅ 已完成 | `models/dataset.py::DatasetProcessRule` | 处理规则表 |
| 规则存储 | ✅ 已完成 | JSONB 存储规则配置 | 切分参数配置 |
| 处理模式切换 | ✅ 已完成 | automatic / custom | 自动/自定义模式 |
| 切分参数配置 | ✅ 已完成 | max_tokens/chunk_overlap/separator | 可配置切分规则 |
| 前端规则配置 UI | ✅ 已完成 | Dify 分段设置 | 模式切换+参数输入 |

**已实现文件**：
- `backend/app/models/knowledge.py`（KnowledgeProcessRule ORM）
- `backend/app/schemas/knowledge.py`（processing_rule 字段）
- `backend/app/services/knowledge_service.py`（规则应用）
- `backend/app/api/v1/knowledge.py`（PATCH 更新规则）
- `apps/web/app/knowledge/[id]/page.tsx`（设置页处理规则配置）

**处理规则配置**：

```python
class ProcessingRule(BaseModel):
    mode: str                    # automatic / custom
    rules: dict
        segmentation:
            separator: str       # 分隔符
            max_tokens: int      # 最大 token 数
            chunk_overlap: int   # 重叠 token 数
```

**对标 Dify**：

| 能力 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 自动分段规则 | 多种预设规则 | 系统默认规则 |
| 自定义分段 | 支持 | 支持 max_tokens/overlap/separator |
| 预览分段效果 | 支持实时预览 | 不支持 |
| 父子文档切分 | 支持 | P2 |
| QA 切分 | 支持 | P2 |

---

## 三、前端模块

### RP-13：前端知识库管理 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 知识库列表页 | ✅ 已完成 | Dify 知识库工作台 | 列表+搜索+创建 |
| 知识库创建对话框 | ✅ 已完成 | 名称/描述 | 表单创建 |
| 知识库详情页（Dify 风格） | ✅ 已完成 | 顶部栏+左侧导航+表格 | UI 重构为 Dify 风格 |
| 文档表格展示 | ✅ 已完成 | Dify 文档列表表格 | 名称/分段模式/字符数/命中次数/时间/状态/操作 |
| 文档上传组件 | ✅ 已完成 | 文件上传 | 支持 PDF/TXT/MD |
| 手动文档录入 | ✅ 已完成 | 文本编辑器 | 纯文本添加 |
| 文档状态 | ✅ 已完成 | 索引进度展示 | 状态标签 |
| 文档删除 | ✅ 已完成 | 操作按钮 | 管理操作 |
| 片段查看（右侧面板） | ✅ 已完成 | Dify 片段面板 | 内容预览 |
| 原始文件下载/预览 | ✅ 已完成 | Dify 文件预览 | 点击按钮预览/下载 |
| 顶部操作栏 | ✅ 已完成 | Dify 顶部栏 | 返回+标题+添加文件按钮 |
| 左侧导航 | ✅ 已完成 | Dify 左侧导航 | 文档/召回测试/设置 |

**已实现文件**：
- `apps/web/app/knowledge/page.tsx` - 知识库列表页
- `apps/web/app/knowledge/[id]/page.tsx` - 知识库详情页（Dify 风格）
- `apps/web/app/knowledge/[id]/page.css` - 详情页样式
- `apps/web/app/api/knowledge/route.ts` - API 路由
- `apps/web/app/api/knowledge/[id]/route.ts` - 知识库 CRUD API
- `apps/web/app/api/knowledge/[id]/documents/route.ts` - 文档 API
- `apps/web/app/api/knowledge/[id]/documents/[docId]/download/route.ts` - 文件下载代理
- `apps/web/app/api/knowledge/[id]/queries/route.ts` - 查询记录 API
- `apps/web/app/page.tsx` - 左侧导航入口（已集成）

**页面结构**（Dify 风格）：

```
apps/web/
├── app/knowledge/
│   ├── page.tsx                    # 知识库列表
│   ── [id]/
│       ├── page.tsx                # 知识库详情（文档/设置）
│       ├── page.css                # 详情页样式
│       └── hit-testing/
│           ├── page.tsx            # 召回测试独立页面
│           └── page.css            # 召回测试样式
── app/api/knowledge/
    ├── [id]/
    │   ├── route.ts                # 知识库 CRUD
    │   ├── documents/route.ts      # 文档列表
    │   ├── documents/[docId]/
    │   │   ├── route.ts            # 文档删除
    │   │   └── download/route.ts   # 文件下载代理
    │   ── queries/route.ts        # 查询记录
    └── documents/[docId]/segments/route.ts  # 片段列表
```

**Dify 对标**：

| 功能 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 知识库工作台 | 完整 | 简化版 |
| 文档列表表格 | 完整表格 | ✅ 已实现 |
| 顶部操作栏 | 完整 | ✅ 已实现 |
| 左侧导航 | 完整 | ✅ 已实现 |
| 右侧片段面板 | 支持 | ✅ 已实现 |
| 索引进度可视化 | 进度条+状态 | 状态标签 |
| 片段管理 | 完整编辑 | 仅查看 |
| 权限管理 | 团队权限 | 工作区隔离 |

---

### RP-14：前端召回测试界面 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 召回测试独立页面 | ✅ 已完成 | Dify 召回测试页 | /knowledge/[id]/hit-testing |
| 查询输入框 | ✅ 已完成 | Dify 测试框 | 大文本输入区+字符计数 |
| 检索参数配置 | ✅ 已完成 | 检索方法/Top-K/阈值 | 混合/语义/全文/关键词 |
| 测试结果展示 | ✅ 已完成 | Dify 结果面板 | 段落列表+来源文档 |
| 查询历史记录 | ✅ 已完成 | Dify 记录表格 | 查询内容/数据源/时间 |
| 结果数量显示 | ✅ 已完成 | 标题显示数量 | N 个召回段落 |

**已实现文件**：
- `apps/web/app/knowledge/[id]/hit-testing/page.tsx` - 召回测试页面
- `apps/web/app/knowledge/[id]/hit-testing/page.css` - 召回测试样式
- `apps/web/app/api/knowledge/[id]/retrieve/route.ts` - 检索 API
- `apps/web/app/api/knowledge/[id]/queries/route.ts` - 查询记录 API

**页面布局**（Dify 风格）：

```
┌─────────────────────────────────────────────────────┐
│  顶部栏: 返回 | 知识库名称 | 召回测试               │
├──────────────┬──────────────────────────────────────┤
│ 左侧导航     │  召回测试              │  召回结果   │
│ 文档         │  ┌──────────────────┐  │  3个段落    │
│ ●召回测试    │  │ 查询文本输入区    │  │             │
│ 设置         │  │ 检索配置          │  │  段落1      │
│              │  │ [测试] 按钮       │  │  段落2      │
│              │  └──────────────────  │  段落3      │
│              │                        │             │
│              │  记录                  │             │
│              │  查询内容|数据源|时间  │             │
└──────────────┴──────────────────────────────────────┘
```

**Dify 对标**：

| 功能 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 召回测试页面 | 独立页面 | ✅ 独立页面 |
| 查询输入 | 大文本框 | ✅ 已实现 |
| 检索配置 | 完整配置 | 检索方法/Top-K/阈值 |
| 结果展示 | 卡片式结果 | ✅ 卡片式结果 |
| 查询记录 | 表格+分页 | 表格展示 |
| 命中高亮 | 支持 | P2 |

---

## 四、实施路径

### 第一阶段：基础管线（P0）

| 任务 | 依赖 | 说明 |
| :--- | :--- | :--- |
| RP-1 数据模型 | — | ORM + Migration |
| RP-2 文档提取器 | RP-1 | PDF/TXT/MD 提取 |
| RP-3 文本切分器 | RP-2 | RecursiveCharacterSplitter |
| RP-4 嵌入模型 | — | OpenAI Embedding |
| RP-5 向量存储 | RP-4 | PgVector 实现 |
| RP-7 索引构建管线 | RP-2,3,4,5 | 完整索引流程 |

### 第二阶段：检索与 API（P0）

| 任务 | 依赖 | 说明 |
| :--- | :--- | :--- |
| RP-6 关键词检索 | — | PG 全文检索 |
| RP-8 检索服务 | RP-5,6 | 语义/混合检索 |
| RP-9 数据后处理 | RP-8 | 过滤+截断 |
| RP-10 知识库 API | RP-1,7,8 | 完整 API |
| RP-11 检索节点 | RP-10, 现有节点系统 | 工作流集成 |

### 第三阶段：前端与异步（P1）

| 任务 | 依赖 | 说明 |
| :--- | :--- | :--- |
| RP-12 异步索引 | RP-7,10 | Celery 任务 |
| RP-13 前端知识库 | RP-10 | 管理界面 |
| RP-14 检索测试界面 | RP-10 | 测试工具 |

### 第四阶段：增强能力（P2）

| 任务 | 说明 |
| :--- | :--- |
| RP-15 多模态支持 | 图片提取+多模态向量化 |
| RP-16 重排模型集成 | Cross-Encoder 重排 |
| 更多文档格式 | Word/Excel/HTML |
| 父子文档索引 | Hierarchical indexing |
| 元数据过滤 | 按元数据筛选检索 |

---

## 五、技术依赖

### Python 依赖

```toml
# pgvector
pgvector = ">=0.2.0"
psycopg2-binary = ">=2.9.0"

# PDF 提取
pymupdf = ">=1.23.0"  # PyMuPDF

# 中文分词
jieba = ">=0.42.1"

# 向量化（复用现有 provider）
# 无需额外依赖，使用 OpenAI SDK
```

### 数据库扩展

```sql
-- PostgreSQL 扩展
CREATE EXTENSION IF NOT EXISTS vector;  -- pgvector
-- 全文检索为内置功能，无需额外扩展
```

### 前端依赖

```json
// 可能新增
"react-dropzone": ">=14.0.0"  // 文件上传
```

---

## 六、与 Dify 的差异分析

| 维度 | Dify | 千智（目标） |
| :--- | :--- | :--- |
| 文档格式 | 15+ 种 + Web 抓取 | MVP 3 种（PDF/TXT/MD） |
| 向量数据库 | 20+ 种 | 1 种（PgVector） |
| 向量表架构 | 统一总表 | 统一总表（已完成） |
| 索引类型 | 段落/QA/父子 | MVP 段落索引 |
| 检索方法 | 语义/全文/混合/关键词 | 四种均支持 |
| 重排 | 模型重排 + 加权分数 | 加权重排已接入，模型重排待接入 |
| Embedding 缓存 | 支持 | 支持（Redis + DB 双层） |
| 元数据过滤 | 支持 | 支持（JSONB 条件过滤） |
| 多模态 | 支持 | P2 |
| 外部知识库 | 支持 | 不支持 |
| 多数据集检索 | Function Call / React 路由 | 固定配置 |
| 分段预览 | 支持 | 支持（预览 API） |
| 查询日志 | 完整 | 基础（含命中关联） |
| 前端管理 | 完整知识库工作台 | 简化版管理 |
| 异步索引 | 完整 Celery 任务体系 | 基础 Celery 任务 |

---

## 七、已知问题与待决事项

| 问题 | 状态 | 说明 |
| :--- | :--- | :--- |
| PgVector 安装 | ✅ 已解决 | PostgreSQL 已安装 vector 扩展 |
| 嵌入模型计费 | 待设计 | 向量化会消耗 token，需记录成本 |
| 大文件处理 | 待设计 | 超过一定大小的文件需要分批处理 |
| 并发索引 | 待设计 | 多个文档同时索引时的资源控制 |
| 索引一致性 | 待设计 | 文档更新后如何同步更新索引 |
| 向量维度兼容 | ✅ 已解决 | 不同嵌入模型的向量维度已自动识别 |

---

## 八、当前基线补充

| 能力 | 状态 | 说明 |
| :--- | :--- | :--- |
| MinIO 文件存储 | ✅ 已完成 | 上传文件已从本地 `uploads/` 切换到 MinIO |
| 文档路径落库 | ✅ 已完成 | `knowledge_documents.path` 保存 MinIO object name，后续用于原始文件回溯 |
| embedding 配置统一 | ✅ 已完成 | 知识库只保存 provider/model 绑定，运行时连接配置从 `model_configs` 解析 |
| 文档删除清理 | ✅ 已完成 | 删除文档时同步清理 `document_segments`、向量记录和 MinIO 对象 |
| 知识库删除清理 | ✅ 已完成 | 删除知识库时同步清理文档、片段、向量、关键词表和 MinIO 对象 |
| 前端状态轮询 | ✅ 已完成 | 上传后文档状态可自动从 pending/processing 刷新到 completed/error |

### 后续结构调整

| 需求 | 优先级 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| 原始文件回溯展示 | P0 | ✅ 已完成 | 基于 `knowledge_documents.path` 从 MinIO 读取原始文件，支持预览/下载 |
| 查询日志写入 | P1 | ✅ 已完成 | 检索时自动写入 `knowledge_queries`，前端可查询历史 |
| 自定义切分规则 | P1 | ✅ 已完成 | 前端支持配置 max_tokens/chunk_overlap/separator |
| rerank 接入 | P1 | ✅ 已完成 | 加权重排已接入检索流程，支持向量/关键词权重配置 |
| Embedding 缓存 | P1 | ✅ 已完成 | Redis + DB 双层缓存，避免重复向量化 |
| 元数据过滤 | P1 | ✅ 已完成 | 支持 JSONB 条件过滤，多种操作符 |
| 知识库统计 API | P1 | ✅ 已完成 | 文档数/片段数/token 数统计 |
| 统一向量总表 | P1 | ✅ 已完成 | 所有 KB 共享 `rag_vectors` 单表 + kb_id 隔离 |
| 统一关键词总表 | P1 | ✅ 已完成 | 所有 KB 共享 `rag_keywords` 单表 + kb_id 隔离 |
| 命中结果关联 | P1 | ✅ 已完成 | 查询记录存储命中 segment_id + score |
| 分段效果预览 | P1 | ✅ 已完成 | 配置规则后实时预览分段效果 |
| 查询日志列表 API | P1 | ✅ 已完成 | GET /{kb_id}/queries 分页查询日志 |
| 查询统计面板 | P2 | 未完成 | 查询次数/热门查询/命中统计 |
| 多知识库检索 | P2 | 未完成 | Function Call / React 路由 |
| 多模态支持 | P2 | 未完成 | 图片/音频解析 |
