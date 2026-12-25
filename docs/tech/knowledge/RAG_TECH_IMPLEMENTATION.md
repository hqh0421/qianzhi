# Dify & RAGFlow RAG 技术调研与落地方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

代码校准：2026-07-16
文档性质：前半部分保留 Dify/RAGFlow 调研与目标设计，千智当前实现以本文落地章节、[RAG 进度台账](../../progress/RAG_PROGRESS.md) 顶部总览和[代码事实基线](../../CODE_SYNC_BASELINE.md)为准。调研中列出的外部项目能力不代表千智已经实现。

## 1. RAG 架构总览

### 1.1 Dify RAG 架构

Dify 的 RAG（Retrieval-Augmented Generation）系统是一个完整的知识库检索增强生成平台，核心链路包括：

```
文档上传 → 文档提取 → 文档清洗 → 文本切分 → 向量化 → 存储索引
                                              ↓
用户查询 → 查询向量化 → 多路召回 → 数据后处理（重排/过滤） → 返回上下文 → LLM 生成
```

### 核心模块划分

| 模块 | 职责 | 源码路径 |
| :--- | :--- | :--- |
| 文档提取器 | 多格式文档解析（PDF/Word/Excel/Markdown/HTML 等） | `core/rag/extractor/` |
| 文本切分器 | 文档切分策略（固定长度/递归字符/父子文档） | `core/rag/splitter/` |
| 嵌入模型 | 文本向量化（支持多模态） | `core/rag/embedding/` |
| 索引处理器 | 索引构建、加载、清理（段落/QA/父子） | `core/rag/index_processor/` |
| 向量存储 | 多向量数据库适配（Qdrant/Milvus/Weaviate 等） | `core/rag/datasource/vdb/` |
| 关键词检索 | 全文检索/关键词检索（Jieba 分词） | `core/rag/datasource/keyword/` |
| 检索服务 | 多路召回策略（语义/全文/混合/关键词） | `core/rag/retrieval/` |
| 数据后处理 | 重排序、分数阈值过滤、结果重组 | `core/rag/data_post_processor/` |
| 文档存储 | 文档片段持久化与检索 | `core/rag/docstore/` |

### 1.2 RAGFlow RAG 架构

RAGFlow 是一个基于深度文档理解（Deep Document Understanding, DeepDoc）的 RAG 引擎，核心链路包括：

```
文档上传 → DeepDoc 深度解析（OCR + 版面分析 + 表格识别） → 按解析器分块 → 两级分词 → 混合索引
                                                              ↓
用户查询 → 查询改写（NER + 跨语言同义词） → 混合检索（向量 + 全文 + GraphRAG） → 加权融合重排 → LLM 生成
```

#### 核心模块划分

| 模块 | 职责 | 源码路径 |
| :--- | :--- | :--- |
| DeepDoc 视觉理解 | OCR + 版面识别 + 表格结构识别 | `deepdoc/vision/` |
| 文档解析器 | PDF/Word/Excel 等多格式深度解析 | `deepdoc/parser/` |
| 解析器应用 | 16 种专用解析器（朴素/法律/简历/论文等） | `rag/app/` |
| NLP 处理 | 分词、查询解析、词权重、搜索 | `rag/nlp/` |
| LLM 适配 | Chat/Embedding/Rerank/CV/TTS/OCR 多模型 | `rag/llm/` |
| 流程引擎 | Pipeline 解析/分块流式处理 | `rag/flow/` |
| GraphRAG | 知识图谱构建与检索 | `rag/graphrag/` |
| 文档存储 | Elasticsearch/Infinity/OceanBase 可插拔 | `common/doc_store/` |
| 数据模型 | Peewee ORM 管理的所有数据表 | `api/db/db_models.py` |

#### RAGFlow 解析器类型

RAGFlow 定义了 16 种专用解析器（`ParserType` 枚举），每种对应 `rag/app/` 下的独立模块：

| 解析器 | 说明 | 适用场景 |
| :--- | :--- | :--- |
| `NAIVE`（朴素） | 通用文本分块 | 普通文档 |
| `LAWS`（法律） | 按法规条款分块，保留条款编号层级 | 法律法规、合同 |
| `MANUAL`（手册） | 多级标题结构解析 | 产品手册、操作指南 |
| `PAPER`（论文） | 学术论文解析（标题、摘要、章节） | 学术论文 |
| `RESUME`（简历） | 专门简历解析（教育/工作/技能） | 人力资源 |
| `BOOK`（书籍） | 章节层级解析 | 图书、长文档 |
| `QA`（问答） | 问答对格式 | FAQ、问答库 |
| `TABLE`（表格） | 表格数据解析 | 财务报表、统计 |
| `PRESENTATION`（演示） | PPT/PDF 演示文稿解析 | 演示文稿 |
| `PICTURE`（图片） | OCR/Vision 图片描述 | 图片库 |
| `ONE`（全文） | 全文不分块 | 短文档 |
| `AUDIO`（音频） | Speech2Text 转录 | 音频文件 |
| `EMAIL`（邮件） | 邮件解析 | 邮件归档 |
| `KG`（知识图谱） | 知识图谱构建 | 图谱场景 |
| `TAG`（标签） | 内容-标签对 | 标签分类场景 |

## 2. 文档处理管线

### 2.1 文档提取（Extract）

Dify 支持多种文档格式的提取，通过 `ExtractProcessor` 统一调度：

**支持的文档格式**：

| 格式 | 提取器 | 说明 |
| :--- | :--- | :--- |
| PDF | `PdfExtractor` | PDF 文档解析 |
| Word (.docx) | `WordExtractor` | DOCX 文档解析 |
| Word (.doc) | `UnstructuredWordExtractor` | 老版本 Word |
| Excel (.xlsx/.xls) | `ExcelExtractor` | 表格数据提取 |
| CSV | `CSVExtractor` | CSV 文件解析 |
| Markdown (.md/.mdx) | `MarkdownExtractor` | Markdown 解析 |
| HTML (.htm/.html) | `HtmlExtractor` | HTML 解析 |
| TXT | `TextExtractor` | 纯文本 |
| PPT/PPTX | `UnstructuredPPT(X)Extractor` | 演示文稿 |
| EML/MSG | `UnstructuredEmailExtractor` | 邮件文件 |
| EPUB | `UnstructuredEpubExtractor` | 电子书 |
| XML | `UnstructuredXmlExtractor` | XML 文档 |

**Web 内容提取**：

| 服务 | 说明 |
| :--- | :--- |
| Firecrawl | 网页抓取与解析 |
| Jina Reader | AI 友好的网页内容提取 |
| WaterCrawl | 另一网页抓取方案 |
| Notion | Notion 页面内容提取 |

**提取流程**：

```python
# 1. 根据文件扩展名选择对应提取器
# 2. 下载文件到临时目录
# 3. 调用提取器解析文档内容
# 4. 返回 Document 对象列表（page_content + metadata）
```

### 2.2 文档清洗（Clean）

通过 `CleanProcessor` 对文档内容进行预处理：

**预处理规则**：

| 规则 ID | 说明 |
| :--- | :--- |
| `remove_stopwords` | 去除停用词 |
| `remove_extra_spaces` | 去除多余空白字符 |
| `remove_urls_emails` | 去除 URL 和邮箱地址 |

### 2.3 文本切分（Split）

Dify 提供多种切分策略：

**切分器类型**：

| 切分器 | 说明 | 适用场景 |
| :--- | :--- | :--- |
| `RecursiveCharacterTextSplitter` | 递归字符切分 | 通用文本 |
| `FixedRecursiveCharacterTextSplitter` | 固定分隔符递归切分 | 有明确边界的文档 |
| `EnhanceRecursiveCharacterTextSplitter` | 增强版递归切分 | 自动分段 |

**切分配置**（`Rule` 模型）：

```python
class Rule(BaseModel):
    pre_processing_rules: list[PreProcessingRule]  # 预处理规则
    segmentation: Segmentation  # 切分配置
        - separator: str       # 分隔符
        - max_tokens: int      # 最大 token 数
        - chunk_overlap: int   # 块重叠数
    parent_mode: Literal["full-doc", "paragraph"]  # 父子模式
    subchunk_segmentation: Segmentation  # 子块切分配置
```

**切分模式**：

| 模式 | 说明 |
| :--- | :--- |
| `automatic` | 自动切分，系统预设规则 |
| `custom` | 自定义切分规则 |
| `hierarchical` | 层级切分（父子文档模式） |

### 2.7 RAGFlow 分块策略

RAGFlow 不使用通用分块器，而是按解析器类型执行不同分块逻辑。每个解析器模块（`rag/app/`）都实现统一的 `chunk()` 接口。

#### RAGFlow 分块特点

| 特点 | 说明 |
| :--- | :--- |
| **按文档类型分块** | 不同解析器有专门的分块策略 |
| **保留结构信息** | 法律文档保留条款编号，论文保留章节层级 |
| **两级分词** | 粗粒度分词（`rag_tokenizer.tokenize()`）+ 细粒度分词（`fine_grained_tokenize()`） |
| **Token 化** | 使用 `rag_tokenizer` 基于 Jieba 的中文分词 |

#### RAGFlow Chunk Schema

每个 Chunk 包含丰富的结构化字段：

```python
{
    "doc_id": str,               # 文档ID
    "kb_id": str,                # 知识库ID
    "docnm_kwd": str,            # 文档名（keyword）
    "title_tks": str,            # 标题分词
    "title_sm_tks": str,         # 标题细粒度分词
    "content_with_weight": str,  # 带权重的完整内容
    "content_ltks": str,         # 粗粒度分词
    "content_sm_ltks": str,      # 细粒度分词
    "important_kwd": list,       # 重要关键词
    "tag_kwd": list,             # 标签关键词
    "image_id": str,             # 关联图片ID
    "positions": list,           # 原文档中的位置（页码、行列）
}
```

### 2.4 文档模型

```python
class Document(BaseModel):
    page_content: str                    # 文档内容
    vector: list[float] | None = None    # 向量表示
    metadata: dict[str, Any] = {}        # 元数据（doc_id, doc_hash 等）
    provider: str | None = "dify"        # 提供者
    children: list[ChildDocument] | None = None  # 子文档
    attachments: list[AttachmentDocument] | None = None  # 附件（图片等）

class ChildDocument(BaseModel):
    page_content: str
    vector: list[float] | None = None
    metadata: dict[str, Any] = {}
```

### 2.5 混合文档解析新需求

新的知识库需求不是单纯“支持 DOC/DOCX 上传”，而是要高精度解析混合文档，尤其是同时包含文字、表格、图片的 Word/PDF/扫描件。

典型输入：

- 正文 + 表格 + 内嵌图片 + 页眉页脚的 DOCX
- 含截图、流程图、统计图的 PDF
- 扫描版合同、财报、制度文档
- 表格跨页、合并单元格、标题层级复杂的长文档

如果仍按“纯文本抽取”处理，会有 4 类明显问题：

1. 阅读顺序错乱：多栏、浮动元素、页眉页脚污染正文。
2. 表格结构丢失：只能召回文本，不能准确回答单元格关系。
3. 图片语义缺失：图表、截图、流程图无法进入索引。
4. Chunk 边界错误：切分发生在字符串层，不是语义块/版面块层。

因此需要把该能力定义为"文档理解 + 结构化抽取 + 多模态索引"，而不是继续给现有提取器打补丁。

### 2.6 RAGFlow DeepDoc 深度文档理解

RAGFlow 的核心差异化能力是 DeepDoc 管线，不是简单提取文本，而是理解文档结构。

#### DeepDoc 核心组件

| 组件 | 文件 | 功能 |
| :--- | :--- | :--- |
| **OCR** | `deepdoc/vision/ocr.py` | 基于 PaddleOCR 的文字识别，支持扫描件 |
| **版面识别** | `deepdoc/vision/layout_recognizer.py` | 版面元素分类（标题、段落、表格、图片） |
| **表格结构识别** | `deepdoc/vision/t_recognizer.py` | 表格行列结构识别 |
| **PDF 深度解析** | `deepdoc/parser/pdf_parser.py` | 整合 OCR + 版面 + 表格的完整管线 |

#### DeepDoc 处理流程

```
1. OCR 识别：使用 PaddleOCR 或外部 Vision LLM 识别页面文字
   ↓
2. 版面分析：使用 XGBoost 模型识别标题、段落、表格、图片等版面元素
   ↓
3. 表格结构识别：识别表格的行列结构
   ↓
4. 文本合并与排序：_text_merge() 合并跨页段落，_concat_downward() 向下拼接
   ↓
5. 段落跨页合并：使用 XGBoost 模型判断上下段落是否应该合并
```

#### 段落跨页合并特征

RAGFlow 使用 ML 模型判断段落是否应该跨页合并，特征包括：
- 是否同列
- 垂直距离与段落高度之比
- 跨页距离
- 布局类型是否一致
- 是否以句号等结束符结尾
- 单词/字符边界特征

#### RAGFlow 第三方解析器集成

RAGFlow 的 `rag/app/naive.py` 支持多种 PDF 解析后端：

| 解析器 | 说明 |
| :--- | :--- |
| `plain text` | 纯文本（pypdf） |
| `deepdoc` | RAGFlow 自有 DeepDoc（OCR + 版面 + 表格） |
| `mineru` | MinerU 高精度解析 |
| `paddleocr` | PaddleOCR 解析 |
| `local` | 本地模型 |
| `tcadp` | 腾讯文档处理 |
| `docling` | Docling 解析 |

#### RAGFlow 支持的文档格式

| 格式 | 支持情况 | 解析方式 |
| :--- | :--- | :--- |
| PDF | 深度支持 | OCR + Layout + Table Structure |
| DOCX | 支持 | python-docx 提取 + 图片处理 |
| DOC | 有限支持 | Tika 解析 |
| Excel | 支持 | openpyxl 提取 |
| TXT/MD | 支持 | 直接读取 |
| HTML | 支持 | HTMLParser |
| 图片 | 支持 | OCR / Vision LLM 描述 |
| 音频 | 支持 | Speech2Text LLM 转录 |
| 视频 | 实验性 | Vision LLM 描述 |
| PPT/PPTX | 支持 | pdfplumber 转换后解析 |

## 3. 索引构建管线

### 3.1 索引处理器架构

Dify 采用工厂模式 + 抽象基类的设计：

```
BaseIndexProcessor (抽象基类)
    ├── ParagraphIndexProcessor  # 段落索引（常用）
    ├── QAIndexProcessor         # QA 问答索引
    └── ParentChildIndexProcessor # 父子文档索引
```

**核心接口**：

```python
class BaseIndexProcessor(ABC):
    def extract(self, extract_setting, **kwargs) -> list[Document]    # 提取
    def transform(self, documents, **kwargs) -> list[Document]         # 转换/切分
    def load(self, dataset, documents, **kwargs) -> None               # 加载到存储
    def clean(self, dataset, node_ids, **kwargs) -> None               # 清理索引
    def index(self, dataset, document, chunks) -> None                 # 建立索引
```

### 3.2 索引类型

| 索引类型 | 说明 | 适用场景 |
| :--- | :--- | :--- |
| `paragraph` | 段落索引 | 通用文档检索 |
| `qa` | 问答索引 | FAQ/问答对场景 |
| `parent_child` | 父子索引 | 长文档+精细检索 |

### 3.3 索引技术

| 技术 | 说明 | 特点 |
| :--- | :--- | :--- |
| `high_quality` | 高质量索引（向量化） | 语义检索，准确度高 |
| `economy` | 经济索引（仅关键词） | 关键词检索，成本低 |

### 3.4 段落索引处理流程

```python
# ParagraphIndexProcessor 核心流程
def extract() -> list[Document]:
    # 1. 调用 ExtractProcessor 提取文档内容
    return ExtractProcessor.extract(extract_setting)

def transform() -> list[Document]:
    # 1. 根据处理规则获取切分器
    splitter = self._get_splitter(mode, max_tokens, chunk_overlap, separator)
    # 2. 遍历文档，清洗 + 切分
    for document in documents:
        text = CleanProcessor.clean(document.page_content)
        nodes = splitter.split_documents([document])
        # 3. 为每个 chunk 生成 doc_id 和 hash
        # 4. 提取多模态内容（图片等）
        # 5. 返回切分后的文档列表

def load() -> None:
    # 1. 如果是高质量索引，创建向量存储
    if dataset.indexing_technique == "high_quality":
        vector = Vector(dataset)
        vector.create(documents)
    # 2. 创建关键词索引
    keyword = Keyword(dataset)
    keyword.add_texts(documents)
```

## 4. 向量存储层

### 4.1 向量数据库抽象

```python
class BaseVector(ABC):
    def __init__(self, collection_name: str):
        self._collection_name = collection_name

    @abstractmethod
    def create(self, texts: list[Document], embeddings: list[list[float]]) -> list[str]
    
    @abstractmethod
    def add_texts(self, documents: list[Document], embeddings: list[list[float]]) -> list[str]
    
    @abstractmethod
    def search_by_vector(self, query_vector: list[float], **kwargs) -> list[Document]
    
    @abstractmethod
    def search_by_full_text(self, query: str, **kwargs) -> list[Document]
    
    @abstractmethod
    def delete_by_ids(self, ids: list[str]) -> None
    
    @abstractmethod
    def delete(self) -> None
```

### 4.2 支持的向量数据库

Dify 通过工厂模式支持多种向量数据库：

| 向量数据库 | 说明 |
| :--- | :--- |
| Qdrant | 高性能向量检索 |
| Milvus | 分布式向量数据库 |
| Weaviate | 云原生向量数据库 |
| Chroma | 轻量级向量数据库 |
| PgVector | PostgreSQL 向量扩展 |
| Elasticsearch | 全文+向量混合检索 |
| Redis | 内存向量检索 |
| VikingDB | 火山引擎向量库 |
| Tencent Vector DB | 腾讯云向量库 |
| OceanBase | OceanBase 向量检索 |
| TableStore | 阿里云表格存储 |
| Matrixone | 分布式向量数据库 |
| Byzer | Byzer 向量检索 |
| Upstash | Serverless 向量数据库 |
| Couchbase | 多模型数据库 |
| Baidu Vector DB | 百度向量库 |
| OpenSearch | AWS 向量检索 |
| AnalyticDB | 阿里云分析型数据库 |
| TDSQL | 腾讯云分布式数据库 |
| TiDB | 分布式 HTAP 数据库 |

### 4.3 RAGFlow 向量存储方案

RAGFlow 采用可插拔存储后端设计（`common/doc_store/`），抽象了文档存储接口 `DocStoreConnection`。

#### RAGFlow 支持的存储后端

| 后端 | 文件 | 类型 |
|------|------|------|
| **Elasticsearch** | `es_conn_pool.py` / `es_conn_base.py` | 成熟的全文 + 向量搜索引擎 |
| **Infinity** | `infinity_conn_pool.py` / `infinity_conn_base.py` | 新兴的向量数据库 |
| **OceanBase** | `ob_conn_pool.py` / `ob_conn_base.py` | 分布式关系数据库（向量扩展） |

#### RAGFlow 向量索引操作抽象

```python
class DocStoreConnection(ABC):
    - db_type()           # 返回数据库类型
    - health()            # 健康检查
    - create_idx()        # 创建索引（含向量字段定义）
    - search()            # 支持 MatchTextExpr, MatchDenseExpr, FusionExpr
    - insert()            # 批量插入文档
    - get()               # 按ID获取文档
    - delete()            # 按条件删除
    - update()            # 按条件更新
```

#### RAGFlow vs Dify 向量存储对比

| 维度 | Dify | RAGFlow |
| :--- | :--- | :--- |
| 支持后端数量 | 30+ 种 | 3 种（ES/Infinity/OceanBase） |
| 索引命名 | 按数据集独立索引 | 按租户独立索引（`ragflow_{tenant_id}`） |
| 全文+向量 | 部分 VDB 支持 | ES 原生支持 |
| 插件化 | 入口点注册机制 | 配置切换 |

### 4.4 向量存储工厂

```python
class Vector:
    def __init__(self, dataset: Dataset):
        # 根据配置选择向量数据库类型
        # 支持 config 配置或 dataset 索引结构指定
        
    def create(self, documents: list[Document]) -> list[str]:
        # 1. 调用 Embedding 模型生成向量
        # 2. 调用向量数据库存储
        # 3. 返回文档 ID 列表
        
    def search_by_vector(self, query: str, **kwargs) -> list[Document]:
        # 1. 查询向量化
        # 2. 向量相似度检索
        # 3. 返回文档列表
```

## 5. 关键词检索层

### 5.1 关键词检索抽象

```python
class KeywordBase(ABC):
    @abstractmethod
    def add_texts(self, documents: list[Document], **kwargs) -> list[str]
    
    @abstractmethod
    def search(self, query: str, **kwargs) -> list[Document]
    
    @abstractmethod
    def delete_by_ids(self, ids: list[str]) -> None
```

### 5.2 Jieba 分词

Dify 内置 Jieba 分词作为关键词检索方案：

```python
class Jieba(KeywordBase):
    # 使用 Jieba 进行中文分词
    # 构建倒排索引
    # 支持关键词匹配检索
```

### 5.3 关键词类型

| 类型 | 说明 |
| :--- | :--- |
| `jieba` | Jieba 分词 + 倒排索引 |
| `elastic_search` | Elasticsearch 全文检索 |

### 5.4 RAGFlow 关键词与全文检索

RAGFlow 采用**双层索引架构**：

| 索引类型 | 字段 | 说明 |
|----------|------|------|
| **向量索引** | `q_{dim}_vec` | 根据 embedding 维度动态命名（如 `q_1024_vec`） |
| **全文索引** | `content_ltks` | 粗粒度分词（`rag_tokenizer.tokenize()`） |
| **细粒度全文索引** | `content_sm_ltks` | 细粒度分词（`fine_grained_tokenize()`） |

#### RAGFlow 混合检索评分算法

```
最终相似度 = (vector_similarity * vector_similarity_weight)
           + ((1 - vector_similarity_weight) * term_similarity)
```

检索步骤：
1. **全文匹配**：使用 `MatchTextExpr` 对 `content_ltks` 和 `title_tks` 进行全文检索，计算 BM25-like 词项相似度
2. **向量匹配**：使用 `MatchDenseExpr` 进行 ANN 向量相似性检索
3. **重排序融合**：将两部分得分按权重融合，并考虑：
   - 知识库级别的 PageRank
   - 标签（Tag）相似度加权
   - 跨语言同义词扩展

## 6. 嵌入模型层

### 6.1 嵌入模型接口

```python
class Embeddings(ABC):
    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量文档向量化"""
        
    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """查询文本向量化"""
        
    @abstractmethod
    def embed_multimodal_documents(self, multimodel_documents: list[dict]) -> list[list[float]]:
        """多模态文档向量化"""
        
    @abstractmethod
    def embed_multimodal_query(self, multimodel_document: dict) -> list[float]:
        """多模态查询向量化"""
        
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        """异步批量文档向量化"""
        
    async def aembed_query(self, text: str) -> list[float]:
        """异步查询文本向量化"""
```

### 6.2 缓存嵌入

Dify 支持嵌入缓存（`CachedEmbedding`），避免重复向量化相同内容，提升性能。

## 7. 检索服务

### 7.1 检索方法

```python
class RetrievalMethod(StrEnum):
    SEMANTIC_SEARCH = "semantic_search"    # 语义检索（向量）
    FULL_TEXT_SEARCH = "full_text_search"  # 全文检索（关键词）
    HYBRID_SEARCH = "hybrid_search"        # 混合检索（语义+全文）
    KEYWORD_SEARCH = "keyword_search"      # 关键词检索
```

### 7.2 检索流程

```python
# DatasetRetrieval 核心检索流程
def retrieve():
    # 1. 解析检索配置（检索方法、top_k、分数阈值等）
    # 2. 根据检索方法调用对应服务
    #    - 语义检索：向量相似度搜索
    #    - 全文检索：关键词/全文搜索
    #    - 混合检索：结合语义+全文结果
    # 3. 数据后处理（重排、过滤）
    # 4. 返回检索结果
```

### 7.3 多数据集检索

Dify 支持多知识库检索路由：

| 路由策略 | 说明 |
| :--- | :--- |
| Function Call 路由 | LLM 自主决定检索哪个知识库 |
| React 路由 | Agent 风格的多知识库检索 |

### 7.4 检索配置模型

### 7.5 RAGFlow NLP 与查询处理

RAGFlow 内置了丰富的 NLP 能力（`rag/nlp/`），不依赖外部 LLM 即可完成查询优化。

#### RAGFlow 分词系统

| 功能 | 说明 |
| :--- | :--- |
| **粗粒度分词** | `tokenize()` -- 基于 Jieba 的标准分词 |
| **细粒度分词** | `fine_grained_tokenize()` -- 进一步拆分子词 |
| **POS 标签** | `tag()` -- 词性标注 |
| **词频查询** | `freq()` -- 词频统计 |

#### RAGFlow 查询处理流程

`FullQueryer` 类实现复杂的查询分析：

1. **预处理**：停用词过滤、标点处理
2. **词合并**：单字合并（如 "多 工位" -> "多 工位"）
3. **NER 识别**：基于 `ner.json` 的命名实体识别（公司、地点、学校、股票、函数等）
4. **词权重计算**（`term_weight.py`）：
   - 词频（Term Frequency）
   - 文档频率（Document Frequency）
   - NER 类型权重（地名/公司名权重更高）
   - 词性权重（名词 > 动词 > 介词）
   - 复合 IDF：`0.3 * idf(freq) + 0.7 * idf(df)`

#### RAGFlow 检索流程

```
1. 构建过滤器（kb_ids, doc_ids, metadata）
   ↓
2. 全文检索获取候选词 → 计算 term_similarity
   ↓
3. 查询改写（跨语言同义词扩展）
   ↓
4. 向量检索获取候选 → 计算 vector_similarity
   ↓
5. 混合评分 + 重排序（RRF）
   ↓
6. 可选 Rerank 模型精排
```

### 7.6 RAGFlow GraphRAG 检索

RAGFlow 内置知识图谱检索能力（`rag/graphrag/search.py` - `KGSearch`）：

- **实体检索**：通过关键词向量检索实体
- **关系检索**：通过文本向量检索关系
- **社区报告检索**：按实体关联检索社区摘要
- **评分机制**：`similarity * pagerank` 综合排序

GraphRAG Chunk 扩展字段：

```python
{
    "entity_kwd": str,           # 实体名
    "entity_type_kwd": str,      # 实体类型
    "from_entity_kwd": str,      # 关系起始实体
    "to_entity_kwd": str,        # 关系目标实体
    "knowledge_graph_kwd": str,  # entity / relation / community_report
}
```

### 7.7 Dify vs RAGFlow 检索对比

| 维度 | Dify | RAGFlow |
| :--- | :--- | :--- |
| 检索方法 | 语义/全文/混合/关键词 | 向量 + 全文 + GraphRAG |
| 混合检索 | 多路召回后合并 | 精细加权融合公式 |
| 查询优化 | 依赖 LLM 路由 | 内置 NER + 词权重 + 同义词 |
| 多数据集路由 | React / Function Call | 无（单知识库设计） |
| 元数据过滤 | LLM 自动 / 手动 | 支持标签过滤 |
| 知识图谱 | 无 | 内置 GraphRAG |
| 中文优化 | 通用 | 深度中文 NLP（分词/姓氏/NER） |

### 7.8 检索配置模型

```python
class RetrievalConfig:
    search_method: RetrievalMethod       # 检索方法
    reranking_enable: bool               # 是否启用重排
    reranking_model: dict                # 重排模型配置
    top_k: int                           # 返回结果数量
    score_threshold_enabled: bool        # 是否启用分数阈值
    score_threshold: float               # 分数阈值
```

## 8. 数据后处理

### 8.1 后处理器架构

```python
class DataPostProcessor:
    def __init__(
        self,
        tenant_id: str,
        reranking_mode: str,              # 重排模式
        reranking_model: dict | None,     # 重排模型
        weights: dict | None,             # 权重配置
        reorder_enabled: bool = False     # 是否启用重排序
    ):
        self.rerank_runner = ...   # 重排执行器
        self.reorder_runner = ...  # 重排序执行器

    def invoke(self, query, documents, score_threshold, top_n) -> list[Document]:
        # 1. 执行重排（如果有）
        if self.rerank_runner:
            documents = self.rerank_runner.run(query, documents, score_threshold, top_n)
        # 2. 执行重排序（如果有）
        if self.reorder_runner:
            documents = self.reorder_runner.run(documents)
        return documents
```

### 8.2 重排模式

| 模式 | 说明 |
| :--- | :--- |
| `weighted_score` | 加权分数重排（向量+关键词权重） |
| `reranking_model` | 模型重排（Cross-Encoder 等） |

### 8.3 加权重排配置

```python
class Weights:
    vector_setting: VectorSetting      # 向量权重配置
        - vector_weight: float         # 向量权重
        - embedding_provider_name: str # 嵌入模型提供者
        - embedding_model_name: str    # 嵌入模型名称
    keyword_setting: KeywordSetting    # 关键词权重配置
        - keyword_weight: float        # 关键词权重
```

### 8.4 重排序（Reorder）

重排序是对检索结果进行二次排序的过程，通常基于相关性、时间等因素。

## 9. 数据模型设计

### 9.1 知识库（Dataset）

```python
class Dataset(Base):
    id: str
    tenant_id: str                    # 租户 ID
    name: str                         # 知识库名称
    description: str                  # 描述
    provider: str                     # 提供者（vendor/external）
    permission: str                   # 权限（only_me/all_team_members/partial_members）
    data_source_type: str             # 数据源类型（upload_file/notion_page/website）
    indexing_technique: str           # 索引技术（high_quality/economy）
    index_struct: str                 # 索引结构（JSON）
    embedding_model: str              # 嵌入模型名称
    embedding_model_provider: str     # 嵌入模型提供者
    retrieval_model: dict             # 检索模型配置（JSON）
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime
```

### 9.2 文档（Document）

```python
class Document(Base):
    id: str
    tenant_id: str
    dataset_id: str                   # 所属知识库
    position: int                     # 位置
    data_source_type: str             # 数据源类型
    data_source_info: str             # 数据源信息（JSON）
    dataset_process_rule_id: str      # 处理规则 ID
    batch: str                        # 批次号
    name: str                         # 文档名称
    created_from: str                 # 创建来源
    created_by: str
    created_at: datetime
    processing_started_at: datetime   # 开始处理时间
    file_id: str                      # 文件 ID
    word_count: int                   # 字数
    tokens: int                       # Token 数
    indexing_status: str              # 索引状态（waiting/parsing/indexing/error/completed）
    enabled: bool                     # 是否启用
    archived: bool                    # 是否归档
    error: str                        # 错误信息
    doc_form: str                     # 文档形式（text_model/qa_model/hierarchical_model）
    doc_language: str                 # 文档语言
    segment_count: int                # 片段数量
    hit_count: int                    # 命中次数
```

### 9.3 文档片段（DocumentSegment）

```python
class DocumentSegment(Base):
    id: str
    tenant_id: str
    dataset_id: str
    document_id: str                  # 所属文档
    position: int                     # 位置
    content: str                      # 片段内容
    word_count: int                   # 字数
    tokens: int                       # Token 数
    keywords: list[str]               # 关键词
    index_node_id: str                # 索引节点 ID
    index_node_hash: str              # 索引节点 Hash
    hit_count: int                    # 命中次数
    enabled: bool                     # 是否启用
    disabled_at: datetime             # 禁用时间
    disabled_by: str                  # 禁用人
    status: str                       # 状态（waiting/indexing/completed/error）
    error: str                        # 错误信息
    stopping_error: str               # 停止错误
```

### 9.4 处理规则（DatasetProcessRule）

```python
class DatasetProcessRule(Base):
    id: str
    dataset_id: str
    mode: str                         # 模式（automatic/custom/hierarchical）
    rules: dict                       # 规则配置（JSON）
    created_by: str
    created_at: datetime
```

### 9.5 知识库查询记录（DatasetQuery）

```python
class DatasetQuery(Base):
    id: str
    tenant_id: str
    dataset_id: str
    content: str                      # 查询内容
    source: str                       # 来源（app/explorer）
    source_app_id: str                # 来源应用 ID
    created_by_role: str              # 创建者角色
    created_by: str
    created_at: datetime
```

## 10. 完整 RAG 管线流程

### 10.1 文档索引流程

```
1. 用户上传文档/选择数据源
   ↓
2. 创建 Dataset 和 Document 记录
   ↓
3. 选择处理规则（自动/自定义/层级）
   ↓
4. Extract: 提取文档内容（根据文件格式选择对应提取器）
   ↓
5. Clean: 清洗文档内容（应用预处理规则）
   ↓
6. Split: 切分文档（根据切分配置生成 chunks）
   ↓
7. Embedding: 向量化每个 chunk（如果是高质量索引）
   ↓
8. Store: 
   - 向量存储（高质量索引）
   - 关键词索引（所有索引类型）
   - 文档片段存储到 PostgreSQL
   ↓
9. 更新索引状态为 completed
```

### 10.2 检索流程

```
1. 用户输入查询
   ↓
2. 查询向量化（语义检索/混合检索）
   ↓
3. 多路召回:
   - 语义检索: search_by_vector
   - 全文检索: search_by_full_text
   - 关键词检索: keyword search
   ↓
4. 结果合并（混合检索时）
   ↓
5. 数据后处理:
   - 重排（Rerank）: 模型重排或加权分数重排
   - 重排序（Reorder）: 二次排序
   - 分数阈值过滤
   - Top-K 截断
   ↓
6. 返回检索结果（Document 列表）
   ↓
7. 将结果作为上下文注入 LLM Prompt
   ↓
8. LLM 生成回答
```

### 10.3 检索配置示例

```python
{
    "search_method": "hybrid_search",     # 混合检索
    "reranking_enable": True,             # 启用重排
    "reranking_model": {
        "reranking_provider_name": "cohere",
        "reranking_model_name": "rerank-multilingual-v3.0"
    },
    "top_k": 8,                           # 返回 8 条结果
    "score_threshold_enabled": True,      # 启用分数阈值
    "score_threshold": 0.5                # 阈值 0.5
}
```

## 11. 多模态支持

Dify 支持多模态文档处理：

### 11.1 多模态文档模型

```python
class AttachmentDocument(BaseModel):
    page_content: str
    provider: str | None = "dify"
    vector: list[float] | None = None
    metadata: dict[str, Any] = {}
```

### 11.2 多模态处理

- 从文档内容中提取图片（Markdown 图片解析）
- 图片附件绑定到文档片段
- 多模态向量化（支持图片和文本联合检索）
- 文件引用管理（`build_file_reference`）

### 11.3 对混合文档解析的启发

结合 `reference-projects/dify` 和 `reference-projects/sim`，可以得出一个比较明确的判断：

#### Sim

- Sim 知识库文档已支持 PDF、DOC/DOCX、XLS/XLSX、PPT/PPTX、CSV 等上传。
- Sim 文档明确写了 PDF OCR，支持配置 Azure OCR 或 Mistral OCR 处理扫描件和混合内容 PDF。
- 但本地实现 `apps/sim/lib/copilot/tools/server/files/doc-extract.ts` 仍以 `pdfplumber / python-docx / openpyxl / python-pptx` 的文本与表格提取为主。

结论：Sim 更像“知识库产品能力 + OCR 服务接入”，不是完整的高保真文档理解引擎。

#### Dify

- `word_extractor.py` 已经支持 DOCX 文本、表格、图片抽取。
- `paragraph_index_processor.py` 已经支持 `AttachmentDocument`、`attachments`、`create_multimodal()`。
- 当数据集开启 `is_multimodal` 且模型支持 vision 时，Dify 可以对图片做多模态向量化，并把图片一起送入 summary 生成链路。

结论：Dify 已把“文档中的图片”接入索引和摘要链路，但核心仍是“文本提取 + 附件增强”，并不是完整的版面理解平台。

#### 市面可选方案

按技术路线分 3 类：

1. 云文档智能服务
   - Azure Document Intelligence
   - Google Document AI
   - AWS Textract
2. 开源文档理解引擎
   - Docling
   - MinerU
   - Unstructured
3. SaaS/API 解析服务
   - LlamaParse
   - Mistral OCR / Parse 类能力
   - Reducto 等

综合判断：

- 想快速上线，可以走“高精度外部解析 + 我们自己的索引管线”。
- 想沉淀长期能力，需要建设统一文档解析层，保留版面、表格、图片和阅读顺序。

## 12. 知识库工具集成

Dify 将知识库检索封装为 Agent 工具：

```python
class DatasetRetrieverBaseTool:
    # 将知识库检索封装为 Agent 可调用的工具
    # 支持在 Agent 工作流中自主检索知识库
    # 返回检索结果作为上下文
```

## 13. 对外知识 API

Dify 支持外部知识库集成：

| 集成方式 | 说明 |
| :--- | :--- |
| External Knowledge API | 通过 API 对接外部知识库 |
| External Dataset Service | 外部知识检索服务 |

## 14. 关键设计模式

### 14.1 工厂模式

- `VectorFactory`: 根据配置创建对应向量数据库实例
- `KeywordFactory`: 根据配置创建对应关键词检索实例
- `IndexProcessorFactory`: 根据索引类型创建对应索引处理器
- `RerankRunnerFactory`: 根据重排模式创建对应重排执行器

### 14.2 策略模式

- 检索方法策略：语义/全文/混合/关键词
- 重排策略：加权分数/模型重排
- 切分策略：自动/自定义/层级

### 14.3 管道模式

```
Extract → Clean → Split → Embed → Store → Retrieve → PostProcess
```

每个阶段独立可替换，支持灵活组合。

## 15. 性能优化

### 15.1 嵌入缓存

- 相同内容不重复向量化
- 基于 Hash 检测内容是否已存在

### 15.2 异步处理

- 文档索引异步执行（Celery 任务）
- 支持批量索引

### 15.3 分块处理

- 大文档切分为小 chunk
- 避免单次向量化过大

## 16. 千智落地方案

### 16.1 MVP 阶段目标

基于千智当前架构，实现简化版 RAG 管线：

| 模块 | MVP 方案 | 说明 |
| :--- | :--- | :--- |
| 文档提取 | 轻量提取器 + 高精度混合文档解析层 | 普通文本走轻量链路，复杂文档走高级解析 |
| 文本切分 | RecursiveCharacterTextSplitter | 递归字符切分 |
| 嵌入模型 | OpenAI 兼容 API | 复用现有 Provider 抽象 |
| 向量存储 | PgVector / Qdrant | 优先 PgVector（已有 PostgreSQL） |
| 关键词检索 | PostgreSQL 全文检索 | 利用 PG tsvector |
| 检索方法 | 语义检索 + 混合检索 | 支持向量+全文 |
| 重排 | 分数阈值过滤 | MVP 暂不引入重排模型 |

补充说明：

- 简单文档：TXT / Markdown / 结构简单的 Office 文档，继续走现有轻量提取器。
- 复杂文档：图片、表格、扫描件占比较高的 PDF/DOCX，走高精度解析链路。
- 目标不是所有文档都走重解析，而是按复杂度和文件类型路由。

### 16.2 技术选型

| 组件 | 推荐方案 | 备选方案 |
| :--- | :--- | :--- |
| 向量数据库 | **PgVector** | Qdrant, Chroma |
| 嵌入模型 | OpenAI 兼容 | Cohere, 本地模型 |
| 分词器 | Jieba（中文） | PG 内置分词 |
| 异步任务 | Celery + Redis | 已有基础设施 |
| 文件存储 | 本地存储 / S3 | 已有基础设施 |
| 高精度解析引擎 | **Docling / MinerU** | Unstructured, Azure Document Intelligence |

高精度解析选型建议：

1. 主线优先评估 `Docling` 与 `MinerU`
2. `Unstructured` 作为通用兜底解析器
3. `Azure Document Intelligence` 作为云侧高精度兜底

### 16.3 数据表设计

```sql
-- 知识库表
CREATE TABLE knowledge_bases (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id    VARCHAR(64)   NOT NULL,
    name            VARCHAR(200)  NOT NULL,
    description     TEXT,
    embedding_model VARCHAR(100),
    embedding_provider VARCHAR(100),
    retrieval_config JSONB       DEFAULT '{}',
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 知识库文档表
CREATE TABLE knowledge_documents (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid(),
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id),
    workspace_id    VARCHAR(64)   NOT NULL,
    name            VARCHAR(500)  NOT NULL,
    content         TEXT,
    file_id         VARCHAR(64),
    source_type     VARCHAR(50),  -- upload, url, manual
    status          VARCHAR(20)   DEFAULT 'pending', -- pending, processing, completed, error
    error_message   TEXT,
    word_count      INTEGER,
    token_count     INTEGER,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- 文档片段表
CREATE TABLE document_segments (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid(),
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id),
    document_id     VARCHAR(64)   NOT NULL REFERENCES knowledge_documents(id),
    workspace_id    VARCHAR(64)   NOT NULL,
    content         TEXT          NOT NULL,
    token_count     INTEGER,
    keywords        JSONB         DEFAULT '[]',
    vector_id       VARCHAR(100), -- 向量存储中的 ID
    hit_count       INTEGER       DEFAULT 0,
    enabled         BOOLEAN       DEFAULT TRUE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
```

### 16.4 目录结构设计

```
backend/app/core/rag/
├── __init__.py
├── extractor/              # 文档提取器
│   ├── __init__.py
│   ├── base.py            # 抽象基类
│   ├── advanced_parser/   # 高精度混合文档解析层
│   │   ├── parser_base.py
│   │   ├── docling_parser.py
│   │   ├── mineru_parser.py
│   │   └── unstructured_parser.py
│   ├── pdf_extractor.py
│   ├── text_extractor.py
│   ├── markdown_extractor.py
│   └── extract_processor.py  # 统一调度
├── splitter/               # 文本切分器
│   ├── __init__.py
│   ├── base.py
│   └── recursive_splitter.py
├── embedding/              # 嵌入模型
│   ├── __init__.py
│   ├── base.py
│   └── openai_embedding.py
├── vector_store/           # 向量存储
│   ├── __init__.py
│   ├── base.py
│   ├── pgvector_store.py
│   └── factory.py
├── retrieval/              # 检索服务
│   ├── __init__.py
│   ├── retrieval_service.py
│   └── retrieval_methods.py
├── rerank/                 # 重排
│   ├── __init__.py
│   └── score_rerank.py
├── entities/               # 实体定义
│   ├── __init__.py
│   ├── document.py
│   ├── parsed_block.py
│   ├── retrieval_config.py
│   └── processing_config.py
├── multimodal/
│   ├── __init__.py
│   └── vision_summarizer.py
└── pipeline/               # 管线编排
    ├── __init__.py
    ├── index_pipeline.py
    └── retrieval_pipeline.py
```

建议新增统一中间表示：

```python
class ParsedBlock(BaseModel):
    block_id: str
    block_type: str          # title / paragraph / table / figure / caption ...
    text: str | None = None
    markdown: str | None = None
    html: str | None = None
    page: int | None = None
    bbox: list[float] | None = None
    reading_order: int = 0
    parent_block_id: str | None = None
    asset_id: str | None = None
    metadata: dict[str, Any] = {}
```

### 16.5 API 设计

```python
# 知识库管理
POST   /api/v1/knowledge-bases              # 创建知识库
GET    /api/v1/knowledge-bases              # 列表
GET    /api/v1/knowledge-bases/{id}         # 详情
PUT    /api/v1/knowledge-bases/{id}         # 更新
DELETE /api/v1/knowledge-bases/{id}         # 删除

# 文档管理
POST   /api/v1/knowledge-bases/{id}/documents        # 上传文档
GET    /api/v1/knowledge-bases/{id}/documents        # 文档列表
DELETE /api/v1/knowledge-bases/{id}/documents/{docId} # 删除文档

# 检索
POST   /api/v1/knowledge-bases/{id}/retrieve         # 检索知识库

# 片段管理
GET    /api/v1/knowledge-bases/{id}/segments         # 片段列表
PUT    /api/v1/knowledge-bases/{id}/segments/{segId} # 更新片段（启用/禁用）
```

### 16.6 实施路径

| 阶段 | 内容 | 优先级 |
| :--- | :--- | :--- |
| **第一阶段** | 基础管线搭建 | P0 |
| | - 文档提取器（PDF/TXT/MD） | |
| | - 文本切分器 | |
| | - 嵌入模型集成 | |
| | - 高精度解析接口抽象（parser route） | |
| **第二阶段** | 存储与检索 | P0 |
| | - PgVector 向量存储 | |
| | - PG 全文检索 | |
| | - 检索服务 API | |
| | - 表格 / 图片 / 正文分类索引 | |
| **第三阶段** | 工作流集成 | P1 |
| | - 知识库检索节点 | |
| | - 检索结果注入 LLM | |
| | - 前端知识库管理 | |
| **第四阶段** | 增强能力 | P2 |
| | - 重排模型 | |
| | - 多模态支持 | |
| | - 视觉摘要（figure/image summary） | |
| | - 更多文档格式 | |

建议将混合文档解析拆成单独专项：

1. P0：接入一个高精度 parser，先打通复杂 PDF/DOCX 的结构化输出
2. P0：表格保留 `html + plain_text` 双表达
3. P0：图片保留文件引用，并生成 `vision_summary`
4. P1：按 `title/paragraph/table/figure` 做 block-aware chunking
5. P1：前端展示检索命中的块类型，而不是只显示纯文本片段

### 16.7 与现有架构集成

**节点集成**：

在现有工作流引擎中新增 `knowledge-retrieval` 节点：

```python
class KnowledgeRetrievalNodeHandler(NodeHandler):
    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        # 1. 获取查询文本
        query = context.inputs.get("query")
        # 2. 调用检索服务
        results = await retrieval_service.retrieve(
            knowledge_base_id=context.config.get("knowledgeBaseId"),
            query=query,
            top_k=context.config.get("topK", 5),
            score_threshold=context.config.get("scoreThreshold", 0.0)
        )
        # 3. 返回检索结果
        return NodeExecutionResult(
            status="succeeded",
            outputs={"documents": results}
        )
```

**Provider 复用**：

复用现有的 Provider 抽象层调用嵌入模型和 LLM：

```python
# 嵌入模型调用（复用 Provider 抽象）
embedding = provider_manager.get_embedding(provider, model)
vectors = await embedding.embed_documents(texts)
```

## 17. Dify vs RAGFlow 综合对比分析

### 17.1 核心架构对比

| 维度 | Dify | RAGFlow | 千智（目标） |
| :--- | :--- | :--- | :--- |
| **定位** | 通用 LLM 应用开发平台 | 深度文档理解 RAG 引擎 | 工作流驱动的 RAG 平台 |
| **核心优势** | 应用编排与 Agent 工作流 | DeepDoc 版面分析 | 灵活节点编排 |
| **文档解析** | 第三方服务/简单文本提取 | 自建 DeepDoc OCR/Layout/Table | 轻量 + 高精度混合 |
| **分块策略** | 通用 Token/段落/Markdown 分块 | 16+ 种专用解析器 | 结构感知分块 |
| **检索方式** | 向量检索为主，全文需配置 | 向量 + 全文 + GraphRAG 混合 | 语义+混合 |
| **存储引擎** | 30+ 种向量数据库 | ES/Infinity/OceanBase | PgVector |
| **NLP 能力** | 依赖外部 LLM | 内置 Jieba/词权重/NER/跨语言 | 基础分词 |
| **知识图谱** | 无 | 内置 GraphRAG | 暂不支持 |
| **多模态** | 图片嵌入 + 图片参与摘要 | 图片 OCR/CV 描述、音频转录 | 图片、表格、正文索引 |
| **异步索引** | Celery 任务 | Celery 任务 | Celery 任务（已有） |
| **开源协议** | SSPL/商业双许可 | Apache 2.0 | 内部项目 |

### 17.2 文档处理管线对比

| 阶段 | Dify | RAGFlow |
| :--- | :--- | :--- |
| **提取** | 按格式选提取器，ETL 类型调度 | DeepDoc 统一深度解析 |
| **清洗** | 正则过滤 + 预处理规则 | 内置于解析器 |
| **分块** | RecursiveCharacterTextSplitter | 按解析器专用分块 |
| **向量化** | CachedEmbedding（Redis + DB 双缓存） | 直接调用 Embedding 模型 |
| **存储** | VDB + 关系型数据库 | ES/Infinity/OceanBase |

### 17.3 检索管线对比

| 阶段 | Dify | RAGFlow |
| :--- | :--- | :--- |
| **查询优化** | 依赖 LLM 路由 | NER + 词权重 + 同义词扩展 |
| **多路召回** | 语义/全文/混合/关键词 | 向量 + 全文 + GraphRAG |
| **结果合并** | 多路去重 + RRF | 精细加权融合公式 |
| **重排** | 模型重排 / 加权分数 | 模型重排 + PageRank |
| **元数据过滤** | LLM 自动 / 手动 18 种运算符 | 标签过滤 |

### 17.4 技术选型建议

从两个项目中可以得出以下建议：

**值得借鉴 Dify 的设计**：
1. 分层解耦的索引处理器架构（extract → transform → load）
2. 插件化向量后端注册机制
3. 嵌入缓存策略（Redis + DB 双缓存）
4. 多数据集路由（React / Function Call）
5. 元数据自动/手动过滤机制
6. QA 索引和父子索引模式
7. 摘要索引生成机制

**值得借鉴 RAGFlow 的设计**：
1. DeepDoc 深度文档理解管线（OCR + 版面 + 表格）
2. 按文档类型专用解析器策略
3. 两级分词（粗粒度 + 细粒度）
4. 内置 NLP 查询优化（NER + 词权重）
5. 混合检索精细加权融合
6. GraphRAG 知识图谱支持
7. 段落跨页合并 ML 模型
8. 知识库级别 PageRank 加成

**千智差异化方向**：
1. 不是单纯补格式支持，而是补"混合文档理解层"
2. 结合工作流引擎，实现灵活的 RAG 节点编排
3. 按文档复杂度路由到不同解析链路（轻量 vs 高精度）
4. 结构感知的 block-aware chunking

### 17.5 与现有架构集成

补充判断：

- **Sim**：更偏产品级知识库 + OCR 服务接入
- **Dify**：更偏成熟 RAG 管线 + 多模态增强 + 应用编排
- **RAGFlow**：更偏深度文档理解 + 中文 NLP 优化 + GraphRAG
- **千智下一步重点**：不是单纯补格式支持，而是补"混合文档理解层"

## 18. 参考资料

### Dify 参考资料

- Dify RAG 源码：`reference-projects/dify/api/core/rag/`
- Dify 数据模型：`reference-projects/dify/api/models/dataset.py`
- Dify 索引处理器：`reference-projects/dify/api/core/rag/index_processor/`
- Dify 检索服务：`reference-projects/dify/api/core/rag/retrieval/dataset_retrieval.py`
- Dify 文档提取器：`reference-projects/dify/api/core/rag/extractor/`
- Dify 向量存储：`reference-projects/dify/api/core/rag/datasource/vdb/`
- Dify 重排模块：`reference-projects/dify/api/core/rag/rerank/`

### RAGFlow 参考资料

- RAGFlow RAG 源码：`reference-projects/ragflow/rag/`
- RAGFlow DeepDoc：`reference-projects/ragflow/deepdoc/`
- RAGFlow 数据模型：`reference-projects/ragflow/api/db/db_models.py`
- RAGFlow 解析器应用：`reference-projects/ragflow/rag/app/`
- RAGFlow NLP 处理：`reference-projects/ragflow/rag/nlp/`
- RAGFlow LLM 适配：`reference-projects/ragflow/rag/llm/`
- RAGFlow GraphRAG：`reference-projects/ragflow/rag/graphrag/`
- RAGFlow 文档存储：`reference-projects/ragflow/common/doc_store/`
- RAGFlow 流程引擎：`reference-projects/ragflow/rag/flow/`
## 19. 当前实现基线

### 19.1 文件存储

| 能力 | 当前实现 |
| :--- | :--- |
| 上传位置 | 上传文件保存到 MinIO |
| 新对象路径 | `workspace/{workspace_id}/knowledge/{kb_id}/{file_id}_{filename}` |
| 路径落库 | `knowledge_documents.path` 保存 MinIO object name |
| Worker 读取 | Celery Worker 根据已校验的 `workspace_id` 和数据库对象路径从 MinIO 下载后解析 |
| 历史兼容 | 已落库的旧 `knowledge_uploads/{kb_id}/...` 继续通过知识库资源权限读取；新上传不再写入全局前缀 |
| 原始文件回溯 | 已预留 `path` 字段，读取接口和前端展示待实现 |

### 19.2 模型配置

| 能力 | 当前实现 |
| :--- | :--- |
| 知识库模型绑定 | `knowledge_bases.embedding_provider` / `embedding_model` |
| 实际连接配置 | 从 `model_configs` 解析 `base_url`、`api_key`、`is_full_url` |
| embedding 维度 | 写入向量前按实际 embedding 维度校验 |

### 19.3 删除清理

| 场景 | 当前实现 |
| :--- | :--- |
| 删除文档 | 删除文档主表、`document_segments`、对应向量记录、MinIO 对象 |
| 删除知识库 | 删除知识库下文档、片段、向量、关键词表、MinIO 对象 |
| 老数据兼容 | 如果历史文档没有 `path`，回退用 `knowledge_base_id + file_id + name` 拼对象路径 |

### 19.4 后续结构调整

| 需求 | 优先级 | 说明 |
| :--- | :--- | :--- |
| 混合文档高精度解析层 | P0 | 为 DOCX/PDF/扫描件输出结构化 `ParsedBlock`，不再只返回纯文本 |
| 表格结构保真索引 | P0 | 表格至少保留 `html + text` 双表达，避免结构丢失 |
| 图片语义索引 | P0 | 提取图片附件并生成 `vision_summary`，进入检索与摘要链路 |
| 原始文件回溯接口 | P0 | 基于 `knowledge_documents.path` 从 MinIO 读取原始文件 |
| 查询日志 | P1 | 写入 `knowledge_queries` |
| 自定义切分规则 | P1 | 接入 `knowledge_process_rules` |
| 结构感知切分 | P1 | 基于标题、段落、表格、图片块做 block-aware chunking |
| rerank | P1 | 检索后接入 rerank 模型 |
| 统一向量总表 | P1 | 替代当前 `rag_vectors_{kb_id}` 动态表 |
| 统一关键词总表 | P1 | 替代当前按知识库拆分的关键词表 |
