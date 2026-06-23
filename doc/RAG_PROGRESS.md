# 千智 RAG 开发进度台账

更新时间：2026-06-20（代码实现完成）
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

| 模块 | 优先级 | 状态 | Dify 对标完成度 |
| :--- | :--- | :--- | :--- |
| 1. 知识库数据模型 | P0 | ✅ 已完成 | 80% |
| 2. 文档提取器 | P0 | ✅ 已完成 | 60% |
| 3. 文本切分器 | P0 | ✅ 已完成 | 50% |
| 4. 嵌入模型集成 | P0 | ✅ 已完成 | 40% |
| 5. 向量存储（PgVector） | P0 | ✅ 已完成 | 40% |
| 6. 关键词检索（PG 全文） | P0 | ✅ 已完成 | 30% |
| 7. 索引构建管线 | P0 | ✅ 已完成 | 50% |
| 8. 检索服务 | P0 | ✅ 已完成 | 70% |
| 9. 数据后处理（重排/过滤） | P1 | ✅ 已完成 | 70% |
| 10. 知识库管理 API | P0 | ✅ 已完成 | 70% |
| 11. 知识库检索节点 | P0 | ✅ 已完成 | 50% |
| 12. 前端知识库管理 | P1 | ✅ 已完成 | 60% |
| 13. 前端检索测试界面 | P1 | ✅ 已完成 | 40% |
| 14. 异步索引任务 | P1 | ✅ 已完成 | 50% |
| 15. 多模态支持 | P2 | ✅ 已完成 | 50% |
| 16. 重排模型集成 | P2 | ✅ 已完成 | 60% |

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
| BaseEmbedding 抽象基类 | ✅ 已完成 | `core/rag/embedding/embedding_base.py` | 嵌入模型接口 |
| OpenAI Embedding | ✅ 已完成 | — | OpenAI 兼容 API |
| 批量文档向量化 | ✅ 已完成 | `embed_documents()` | 批量编码 |
| 查询文本向量化 | ✅ 已完成 | `embed_query()` | 单次编码 |
| 异步向量化 | ✅ 已完成 | `aembed_documents()` | 异步批量 |

**已实现文件**：`backend/app/core/rag/embedding/`

---

### RP-5：向量存储（PgVector） ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseVectorStore 抽象基类 | ✅ 已完成 | `core/rag/datasource/vdb/vector_base.py` | 向量存储接口 |
| PgVectorStore 实现 | ✅ 已完成 | PostgreSQL + pgvector | 余弦相似度搜索 |
| 向量创建 | ✅ 已完成 | `create()` | 批量创建向量 |
| 向量添加 | ✅ 已完成 | `add_texts()` | 添加新向量 |
| 向量相似度搜索 | ✅ 已完成 | `search_by_vector()` | 余弦相似度 |
| 向量删除 | ✅ 已完成 | `delete_by_ids()` | 按 ID 删除 |
| 集合管理 | ✅ 已完成 | `delete_collection()` | 删除整个集合 |
| VectorFactory | ✅ 已完成 | 工厂模式创建 | 支持扩展 |

**已实现文件**：`backend/app/core/rag/vector_store/`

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
| 关键词索引构建 | ✅ 已完成 | `add_texts()` | 构建倒排索引 |
| 关键词搜索 | ✅ 已完成 | `search()` | 全文匹配 |
| 关键词删除 | ✅ 已完成 | `delete_by_ids()` | 清理索引 |

**已实现文件**：`backend/app/core/rag/keyword/`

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
| 混合检索 | ✅ 已完成 | 语义+全文结果合并 | 简单合并 |
| 关键词检索 | ✅ 已完成 | 纯关键词匹配 | 精确匹配 |
| 检索配置 | ✅ 已完成 | `core/rag/entities/retrieval_config.py` | 检索参数 |
| 多知识库检索 | ❌ 未完成 | 路由检索 | P2 扩展 |

**已实现文件**：`backend/app/core/rag/retrieval/`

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
PUT    /api/v1/knowledge-bases/{id}/segments/{segId}     # 启用/禁用

# 检索
POST   /api/v1/knowledge-bases/{id}/retrieve             # 检索测试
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

## 三、前端模块

### RP-13：前端知识库管理 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 知识库列表页 | ✅ 已完成 | Dify 知识库工作台 | 列表+搜索+创建 |
| 知识库创建对话框 | ✅ 已完成 | 名称/描述 | 表单创建 |
| 知识库详情/管理页 | ✅ 已完成 | 文档列表+索引状态 | 管理入口 |
| 文档上传组件 | ✅ 已完成 | 文件上传 | 支持 PDF/TXT/MD |
| 手动文档录入 | ✅ 已完成 | 文本编辑器 | 纯文本添加 |
| 文档列表+状态 | ✅ 已完成 | 索引进度展示 | 状态标签 |
| 文档删除 | ✅ 已完成 | 操作按钮 | 管理操作 |
| 片段查看 | ✅ 已完成 | 片段列表+内容预览 | 内容检查 |
| 左侧导航入口 | ✅ 已完成 | 导航栏添加"知识库" | 入口集成 |

**已实现文件**：
- `apps/web/app/knowledge/page.tsx` - 知识库列表页
- `apps/web/app/knowledge/[id]/page.tsx` - 知识库详情页
- `apps/web/app/api/knowledge/route.ts` - API 路由
- `apps/web/app/api/knowledge/[id]/route.ts` - 知识库 CRUD API
- `apps/web/app/api/knowledge/[id]/documents/route.ts` - 文档 API
- `apps/web/app/api/knowledge/[id]/retrieve/route.ts` - 检索 API
- `apps/web/app/api/knowledge/documents/[docId]/segments/route.ts` - 片段 API
- `apps/web/app/page.tsx` - 左侧导航入口（已集成）

**页面结构**：

```
apps/web/
├── app/(workspace)/knowledge/
│   ├── page.tsx                    # 知识库列表
│   ├── create/                     # 创建知识库
│   │   └── page.tsx
│   └── [id]/
│       ├── page.tsx                # 知识库管理主页
│       ├── documents/              # 文档管理
│       │   └── page.tsx
│       └── settings/               # 设置
│           └── page.tsx
├── components/knowledge/
│   ├── knowledge-list.tsx          # 知识库列表
│   ├── knowledge-card.tsx          # 知识库卡片
│   ├── create-knowledge-modal.tsx  # 创建对话框
│   ├── document-upload.tsx         # 文档上传
│   ├── document-list.tsx           # 文档列表
│   ├── segment-list.tsx            # 片段列表
│   └── retrieval-config.tsx        # 检索配置
└── service/knowledge.ts            # API 调用
```

**Dify 对标**：

| 功能 | Dify | 千智 MVP |
| :--- | :--- | :--- |
| 知识库工作台 | 完整 | 简化版 |
| 多数据源上传 | 文件/Notion/Web | 仅文件上传 |
| 索引进度可视化 | 进度条+状态 | 状态标签 |
| 片段管理 | 完整编辑 | 仅查看+启用/禁用 |
| 检索测试 | 内置测试框 | MVP 可不包含 |
| 权限管理 | 团队权限 | 工作区隔离 |

---

### RP-14：前端检索测试界面 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 检索测试输入框 | ✅ 已完成 | Dify 知识库测试框 | 输入查询 + Enter 搜索 |
| 检索结果展示 | ✅ 已完成 | 卡片式结果展示 | 内容+分数 |
| 结果元数据展示 | ✅ 已完成 | 来源文档/分数 | 信息展示 |
| 检索参数 | ✅ 已完成 | top_k/方法 | 混合检索 |

**已实现文件**：集成在 `apps/web/app/knowledge/[id]/page.tsx` 检索测试面板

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
| 索引类型 | 段落/QA/父子 | MVP 段落索引 |
| 检索方法 | 语义/全文/混合/关键词 | 语义+混合 |
| 重排 | 模型重排 + 加权分数 | MVP 仅分数阈值 |
| 多模态 | 支持 | P2 |
| 外部知识库 | 支持 | 不支持 |
| 多数据集检索 | Function Call / React 路由 | 固定配置 |
| 前端管理 | 完整知识库工作台 | 简化版管理 |
| 异步索引 | 完整 Celery 任务体系 | 基础 Celery 任务 |

---

## 七、已知问题与待决事项

| 问题 | 状态 | 说明 |
| :--- | :--- | :--- |
| PgVector 安装 | 待确认 | 需确认 PostgreSQL 是否已安装 vector 扩展 |
| 嵌入模型计费 | 待设计 | 向量化会消耗 token，需记录成本 |
| 大文件处理 | 待设计 | 超过一定大小的文件需要分批处理 |
| 并发索引 | 待设计 | 多个文档同时索引时的资源控制 |
| 索引一致性 | 待设计 | 文档更新后如何同步更新索引 |
| 向量维度兼容 | 待确认 | 不同嵌入模型的向量维度可能不同 |

## 2026-06-22 维护更新

- 已将运行时向量存储实现统一回 `backend/app/core/rag/vector_store/pgvector_store.py`，移除临时 `v2` 分叉，避免后续双份代码维护。
- 增加 pgvector 扩展与向量维度保护：建表/写入时按实际 embedding 维度校验；如果旧表维度错误且表内无数据，会自动按正确维度重建。
- 检索阶段的 embedding 配置已与 `model_configs` 对齐：运行时从 `model_configs` 解析 `provider/model/base_url/is_full_url/api_key`，并按完整配置缓存，而不是只按 `provider:model` 缓存。
- `knowledge_bases` 中的 `embedding_provider` / `embedding_model` 继续只承担“知识库选用哪个模型”的绑定作用，实际连接配置仍统一来自 `model_configs`。
- 前端知识库详情页在文档处于 `pending` / `processing` 时会自动轮询，因此上传后的进度与完成状态不再需要手动刷新页面。

## 2026-06-22 MinIO �ϴ���·

- ֪ʶ���ϴ���·�Ѵӱ��� `backend/uploads/` �л��� MinIO������洢�������� `backend/app/config.py` �е� `MINIO_*` ����������
- �ϴ��ӿ� `backend/app/api/v1/knowledge.py` ���ڻ���ļ�ֱ���ϴ��� MinIO������ key ����Ϊ `knowledge_uploads/{kb_id}/{file_id}_{filename}`��
- `backend/app/services/knowledge_service.py` �������¼�ĵ�Ԫ���ݲ�Ͷ�����������ϴ��ĵ��ᱣ�� `file_id`������ɾ���ĵ�ʱ�ɷ��鲢ɾ����Ӧ MinIO ����
- `backend/app/tasks/knowledge_tasks.py` �յ����� `object_name` �����Ǳ��� `file_path`��Worker ���ȴ� MinIO ���ص���ʱ�ļ�������ԭ�н������з֡���������������̡�
- MinIO bucket ���ں������ʱ�Զ�ȷ�����ڣ����λ�� `backend/app/main.py`��
- ���ؿ���Ĭ�� MinIO endpoint �ѵ���Ϊ `localhost:19000`���� `docker/docker-compose.yaml` �еĶ˿�ӳ�䱣��һ�£�����������ʱ����ʹ�� compose ע��� `minio:9000`��

## 2026-06-23 ��ǰ֪ʶ��������

- �����֪ʶ����� CRUD���������б������顢���¡�ɾ�����Ѵ�ͨ����Ӧ��Ϊ `knowledge_bases`��
- �����֪ʶ���ĵ�������֧���ϴ��ļ����ֶ�¼���ı����ĵ��б����ĵ�ɾ������Ӧ��Ϊ `knowledge_documents`��
- ������ĵ��������з֣��ϴ��ĵ�������첽����������ȡ���ĺ�Ĭ�Ϲ����зֳ� chunk����Ӧ��Ϊ `document_segments`��
- ����������洢��ÿ��֪ʶ���Ӧһ�� `rag_vectors_{kb_id}` ������������ά�Ȱ�ʵ�� embedding ����У�顣
- ����ɼ�������ǰ֧�� `semantic_search` / `hybrid_search`����ѯʱ��ʵʱ���� query embedding���ٲ� PgVector + �ؼ��ʽ����
- ����ɶ���洢���ϴ��ļ����л�Ϊ MinIO�������������� `backend/uploads/`��
- �����ɾ��������ɾ���ĵ�ʱ��ͬʱɾ�� `knowledge_documents`��`document_segments`���������еĶ�Ӧ `vector_id` ��¼���Լ� MinIO �ϴ�����
- ǰ��֪ʶ������ҳ������ĵ�״̬�Զ�ˢ�£��ϴ��������ֶ�ˢ��ҳ�漴�ɿ��� `pending -> processing -> completed` ״̬�仯��

## 2026-06-23 ֪ʶ����·˵���Ѳ���

- �Ѳ���ӡ��½�֪ʶ�⡱��ʼ���������������˵�������Ǵ���֪ʶ�⡢�ϴ��ļ����ֶ�¼�롢�첽������������⡢������ɾ���ĵ���ɾ��֪ʶ�⡣
- ����ȷ��ǰʵ�����������ã�`knowledge_bases`��`knowledge_documents`��`document_segments`��`rag_vectors_{kb_id}`��`knowledge_queries`��`knowledge_process_rules`��
- �Ѳ��䵱ǰ��Щ������������ʹ�ã���Щ��ֻ���ѽ�ģ����δ�������������߼�����������Ķ�����ʱ����ʵ�ֽ��ȡ�
- �Ѳ���ɾ���ĵ�ʱ�����������߼�����ͬʱɾ��ҵ�����¼����������¼�� MinIO ���󣬱������������ɾ���ĵ����ݡ�

## 2026-06-23 �����ṹ�ݽ�����

- ��ȷ��һ�������汾����`rag_vectors_{kb_id}` ��ؼ������������������á�ÿ��֪ʶ��һ�ű�������ơ�
- Ŀ�귽���ǰ������洢�͹ؼ��ʴ洢���ع�Ϊͳһ�ܱ��������ɱ����ֶ����� `knowledge_base_id`��`document_id`��`segment_id`��`workspace_id` �ȹ�����Ϣ��
- ����������Ҫԭ�������������¸����ڱ��������ơ�Ǩ��ά����ͳһ��ء���֪ʶ��ͳ�������������չ��
- ��ǰ�汾�ݲ��Ķ�����ʵ�֣�����Ӱ������ͨ���ϴ���������������ɾ����·��������Ϊ����������������

## 2026-06-23 知识库基线冻结

- 当前知识库版本已通过本地联调，作为后续开发基线。
- 已纳入基线的能力：
  - 知识库 CRUD
  - 文件上传到 MinIO
  - 异步解析与切分
  - PgVector 向量写入与检索
  - 文档删除级联清理
  - 知识库删除级联清理
  - 文档主表 `knowledge_documents.path` 持久化 MinIO 对象路径
- 后续迭代重点从“补主链路”切换为“在基线上增强能力”，包括查询日志、处理规则、统一总表存储和可观测性。
