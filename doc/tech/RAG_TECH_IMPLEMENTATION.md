# Dify RAG æŠ€æœ¯è°ƒç ”ä¸è½åœ°æ–¹æ¡ˆ

## 1. RAG æ¶æ„æ€»è§ˆ

Dify çš„ RAGï¼ˆRetrieval-Augmented Generationï¼‰ç³»ç»Ÿæ˜¯ä¸€ä¸ªå®Œæ•´çš„çŸ¥è¯†åº“æ£€ç´¢å¢å¼ºç”Ÿæˆå¹³å°ï¼Œæ ¸å¿ƒé“¾è·¯åŒ…æ‹¬ï¼š

```
æ–‡æ¡£ä¸Šä¼  â†’ æ–‡æ¡£æå– â†’ æ–‡æ¡£æ¸…æ´— â†’ æ–‡æœ¬åˆ‡åˆ† â†’ å‘é‡åŒ– â†’ å­˜å‚¨ç´¢å¼•
                                              â†“
ç”¨æˆ·æŸ¥è¯¢ â†’ æŸ¥è¯¢å‘é‡åŒ– â†’ å¤šè·¯å¬å› â†’ æ•°æ®åå¤„ç†ï¼ˆé‡æ’/è¿‡æ»¤ï¼‰ â†’ è¿”å›ä¸Šä¸‹æ–‡ â†’ LLM ç”Ÿæˆ
```

### æ ¸å¿ƒæ¨¡å—åˆ’åˆ†

| æ¨¡å— | èŒè´£ | æºç è·¯å¾„ |
| :--- | :--- | :--- |
| æ–‡æ¡£æå–å™¨ | å¤šæ ¼å¼æ–‡æ¡£è§£æï¼ˆPDF/Word/Excel/Markdown/HTML ç­‰ï¼‰ | `core/rag/extractor/` |
| æ–‡æœ¬åˆ‡åˆ†å™¨ | æ–‡æ¡£åˆ‡åˆ†ç­–ç•¥ï¼ˆå›ºå®šé•¿åº¦/é€’å½’å­—ç¬¦/çˆ¶å­æ–‡æ¡£ï¼‰ | `core/rag/splitter/` |
| åµŒå…¥æ¨¡å‹ | æ–‡æœ¬å‘é‡åŒ–ï¼ˆæ”¯æŒå¤šæ¨¡æ€ï¼‰ | `core/rag/embedding/` |
| ç´¢å¼•å¤„ç†å™¨ | ç´¢å¼•æ„å»ºã€åŠ è½½ã€æ¸…ç†ï¼ˆæ®µè½/QA/çˆ¶å­ï¼‰ | `core/rag/index_processor/` |
| å‘é‡å­˜å‚¨ | å¤šå‘é‡æ•°æ®åº“é€‚é…ï¼ˆQdrant/Milvus/Weaviate ç­‰ï¼‰ | `core/rag/datasource/vdb/` |
| å…³é”®è¯æ£€ç´¢ | å…¨æ–‡æ£€ç´¢/å…³é”®è¯æ£€ç´¢ï¼ˆJieba åˆ†è¯ï¼‰ | `core/rag/datasource/keyword/` |
| æ£€ç´¢æœåŠ¡ | å¤šè·¯å¬å›ç­–ç•¥ï¼ˆè¯­ä¹‰/å…¨æ–‡/æ··åˆ/å…³é”®è¯ï¼‰ | `core/rag/retrieval/` |
| æ•°æ®åå¤„ç† | é‡æ’åºã€åˆ†æ•°é˜ˆå€¼è¿‡æ»¤ã€ç»“æœé‡ç»„ | `core/rag/data_post_processor/` |
| æ–‡æ¡£å­˜å‚¨ | æ–‡æ¡£ç‰‡æ®µæŒä¹…åŒ–ä¸æ£€ç´¢ | `core/rag/docstore/` |

## 2. æ–‡æ¡£å¤„ç†ç®¡çº¿

### 2.1 æ–‡æ¡£æå–ï¼ˆExtractï¼‰

Dify æ”¯æŒå¤šç§æ–‡æ¡£æ ¼å¼çš„æå–ï¼Œé€šè¿‡ `ExtractProcessor` ç»Ÿä¸€è°ƒåº¦ï¼š

**æ”¯æŒçš„æ–‡æ¡£æ ¼å¼**ï¼š

| æ ¼å¼ | æå–å™¨ | è¯´æ˜ |
| :--- | :--- | :--- |
| PDF | `PdfExtractor` | PDF æ–‡æ¡£è§£æ |
| Word (.docx) | `WordExtractor` | DOCX æ–‡æ¡£è§£æ |
| Word (.doc) | `UnstructuredWordExtractor` | è€ç‰ˆæœ¬ Word |
| Excel (.xlsx/.xls) | `ExcelExtractor` | è¡¨æ ¼æ•°æ®æå– |
| CSV | `CSVExtractor` | CSV æ–‡ä»¶è§£æ |
| Markdown (.md/.mdx) | `MarkdownExtractor` | Markdown è§£æ |
| HTML (.htm/.html) | `HtmlExtractor` | HTML è§£æ |
| TXT | `TextExtractor` | çº¯æ–‡æœ¬ |
| PPT/PPTX | `UnstructuredPPT(X)Extractor` | æ¼”ç¤ºæ–‡ç¨¿ |
| EML/MSG | `UnstructuredEmailExtractor` | é‚®ä»¶æ–‡ä»¶ |
| EPUB | `UnstructuredEpubExtractor` | ç”µå­ä¹¦ |
| XML | `UnstructuredXmlExtractor` | XML æ–‡æ¡£ |

**Web å†…å®¹æå–**ï¼š

| æœåŠ¡ | è¯´æ˜ |
| :--- | :--- |
| Firecrawl | ç½‘é¡µæŠ“å–ä¸è§£æ |
| Jina Reader | AI å‹å¥½çš„ç½‘é¡µå†…å®¹æå– |
| WaterCrawl | å¦ä¸€ç½‘é¡µæŠ“å–æ–¹æ¡ˆ |
| Notion | Notion é¡µé¢å†…å®¹æå– |

**æå–æµç¨‹**ï¼š

```python
# 1. æ ¹æ®æ–‡ä»¶æ‰©å±•åé€‰æ‹©å¯¹åº”æå–å™¨
# 2. ä¸‹è½½æ–‡ä»¶åˆ°ä¸´æ—¶ç›®å½•
# 3. è°ƒç”¨æå–å™¨è§£ææ–‡æ¡£å†…å®¹
# 4. è¿”å› Document å¯¹è±¡åˆ—è¡¨ï¼ˆpage_content + metadataï¼‰
```

### 2.2 æ–‡æ¡£æ¸…æ´—ï¼ˆCleanï¼‰

é€šè¿‡ `CleanProcessor` å¯¹æ–‡æ¡£å†…å®¹è¿›è¡Œé¢„å¤„ç†ï¼š

**é¢„å¤„ç†è§„åˆ™**ï¼š

| è§„åˆ™ ID | è¯´æ˜ |
| :--- | :--- |
| `remove_stopwords` | å»é™¤åœç”¨è¯ |
| `remove_extra_spaces` | å»é™¤å¤šä½™ç©ºç™½å­—ç¬¦ |
| `remove_urls_emails` | å»é™¤ URL å’Œé‚®ç®±åœ°å€ |

### 2.3 æ–‡æœ¬åˆ‡åˆ†ï¼ˆSplitï¼‰

Dify æä¾›å¤šç§åˆ‡åˆ†ç­–ç•¥ï¼š

**åˆ‡åˆ†å™¨ç±»å‹**ï¼š

| åˆ‡åˆ†å™¨ | è¯´æ˜ | é€‚ç”¨åœºæ™¯ |
| :--- | :--- | :--- |
| `RecursiveCharacterTextSplitter` | é€’å½’å­—ç¬¦åˆ‡åˆ† | é€šç”¨æ–‡æœ¬ |
| `FixedRecursiveCharacterTextSplitter` | å›ºå®šåˆ†éš”ç¬¦é€’å½’åˆ‡åˆ† | æœ‰æ˜ç¡®è¾¹ç•Œçš„æ–‡æ¡£ |
| `EnhanceRecursiveCharacterTextSplitter` | å¢å¼ºç‰ˆé€’å½’åˆ‡åˆ† | è‡ªåŠ¨åˆ†æ®µ |

**åˆ‡åˆ†é…ç½®**ï¼ˆ`Rule` æ¨¡å‹ï¼‰ï¼š

```python
class Rule(BaseModel):
    pre_processing_rules: list[PreProcessingRule]  # é¢„å¤„ç†è§„åˆ™
    segmentation: Segmentation  # åˆ‡åˆ†é…ç½®
        - separator: str       # åˆ†éš”ç¬¦
        - max_tokens: int      # æœ€å¤§ token æ•°
        - chunk_overlap: int   # å—é‡å æ•°
    parent_mode: Literal["full-doc", "paragraph"]  # çˆ¶å­æ¨¡å¼
    subchunk_segmentation: Segmentation  # å­å—åˆ‡åˆ†é…ç½®
```

**åˆ‡åˆ†æ¨¡å¼**ï¼š

| æ¨¡å¼ | è¯´æ˜ |
| :--- | :--- |
| `automatic` | è‡ªåŠ¨åˆ‡åˆ†ï¼Œç³»ç»Ÿé¢„è®¾è§„åˆ™ |
| `custom` | è‡ªå®šä¹‰åˆ‡åˆ†è§„åˆ™ |
| `hierarchical` | å±‚çº§åˆ‡åˆ†ï¼ˆçˆ¶å­æ–‡æ¡£æ¨¡å¼ï¼‰ |

### 2.4 æ–‡æ¡£æ¨¡å‹

```python
class Document(BaseModel):
    page_content: str                    # æ–‡æ¡£å†…å®¹
    vector: list[float] | None = None    # å‘é‡è¡¨ç¤º
    metadata: dict[str, Any] = {}        # å…ƒæ•°æ®ï¼ˆdoc_id, doc_hash ç­‰ï¼‰
    provider: str | None = "dify"        # æä¾›è€…
    children: list[ChildDocument] | None = None  # å­æ–‡æ¡£
    attachments: list[AttachmentDocument] | None = None  # é™„ä»¶ï¼ˆå›¾ç‰‡ç­‰ï¼‰

class ChildDocument(BaseModel):
    page_content: str
    vector: list[float] | None = None
    metadata: dict[str, Any] = {}
```

## 3. ç´¢å¼•æ„å»ºç®¡çº¿

### 3.1 ç´¢å¼•å¤„ç†å™¨æ¶æ„

Dify é‡‡ç”¨å·¥å‚æ¨¡å¼ + æŠ½è±¡åŸºç±»çš„è®¾è®¡ï¼š

```
BaseIndexProcessor (æŠ½è±¡åŸºç±»)
    â”œâ”€â”€ ParagraphIndexProcessor  # æ®µè½ç´¢å¼•ï¼ˆå¸¸ç”¨ï¼‰
    â”œâ”€â”€ QAIndexProcessor         # QA é—®ç­”ç´¢å¼•
    â””â”€â”€ ParentChildIndexProcessor # çˆ¶å­æ–‡æ¡£ç´¢å¼•
```

**æ ¸å¿ƒæ¥å£**ï¼š

```python
class BaseIndexProcessor(ABC):
    def extract(self, extract_setting, **kwargs) -> list[Document]    # æå–
    def transform(self, documents, **kwargs) -> list[Document]         # è½¬æ¢/åˆ‡åˆ†
    def load(self, dataset, documents, **kwargs) -> None               # åŠ è½½åˆ°å­˜å‚¨
    def clean(self, dataset, node_ids, **kwargs) -> None               # æ¸…ç†ç´¢å¼•
    def index(self, dataset, document, chunks) -> None                 # å»ºç«‹ç´¢å¼•
```

### 3.2 ç´¢å¼•ç±»å‹

| ç´¢å¼•ç±»å‹ | è¯´æ˜ | é€‚ç”¨åœºæ™¯ |
| :--- | :--- | :--- |
| `paragraph` | æ®µè½ç´¢å¼• | é€šç”¨æ–‡æ¡£æ£€ç´¢ |
| `qa` | é—®ç­”ç´¢å¼• | FAQ/é—®ç­”å¯¹åœºæ™¯ |
| `parent_child` | çˆ¶å­ç´¢å¼• | é•¿æ–‡æ¡£+ç²¾ç»†æ£€ç´¢ |

### 3.3 ç´¢å¼•æŠ€æœ¯

| æŠ€æœ¯ | è¯´æ˜ | ç‰¹ç‚¹ |
| :--- | :--- | :--- |
| `high_quality` | é«˜è´¨é‡ç´¢å¼•ï¼ˆå‘é‡åŒ–ï¼‰ | è¯­ä¹‰æ£€ç´¢ï¼Œå‡†ç¡®åº¦é«˜ |
| `economy` | ç»æµç´¢å¼•ï¼ˆä»…å…³é”®è¯ï¼‰ | å…³é”®è¯æ£€ç´¢ï¼Œæˆæœ¬ä½ |

### 3.4 æ®µè½ç´¢å¼•å¤„ç†æµç¨‹

```python
# ParagraphIndexProcessor æ ¸å¿ƒæµç¨‹
def extract() -> list[Document]:
    # 1. è°ƒç”¨ ExtractProcessor æå–æ–‡æ¡£å†…å®¹
    return ExtractProcessor.extract(extract_setting)

def transform() -> list[Document]:
    # 1. æ ¹æ®å¤„ç†è§„åˆ™è·å–åˆ‡åˆ†å™¨
    splitter = self._get_splitter(mode, max_tokens, chunk_overlap, separator)
    # 2. éå†æ–‡æ¡£ï¼Œæ¸…æ´— + åˆ‡åˆ†
    for document in documents:
        text = CleanProcessor.clean(document.page_content)
        nodes = splitter.split_documents([document])
        # 3. ä¸ºæ¯ä¸ª chunk ç”Ÿæˆ doc_id å’Œ hash
        # 4. æå–å¤šæ¨¡æ€å†…å®¹ï¼ˆå›¾ç‰‡ç­‰ï¼‰
        # 5. è¿”å›åˆ‡åˆ†åçš„æ–‡æ¡£åˆ—è¡¨

def load() -> None:
    # 1. å¦‚æœæ˜¯é«˜è´¨é‡ç´¢å¼•ï¼Œåˆ›å»ºå‘é‡å­˜å‚¨
    if dataset.indexing_technique == "high_quality":
        vector = Vector(dataset)
        vector.create(documents)
    # 2. åˆ›å»ºå…³é”®è¯ç´¢å¼•
    keyword = Keyword(dataset)
    keyword.add_texts(documents)
```

## 4. å‘é‡å­˜å‚¨å±‚

### 4.1 å‘é‡æ•°æ®åº“æŠ½è±¡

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

### 4.2 æ”¯æŒçš„å‘é‡æ•°æ®åº“

Dify é€šè¿‡å·¥å‚æ¨¡å¼æ”¯æŒå¤šç§å‘é‡æ•°æ®åº“ï¼š

| å‘é‡æ•°æ®åº“ | è¯´æ˜ |
| :--- | :--- |
| Qdrant | é«˜æ€§èƒ½å‘é‡æ£€ç´¢ |
| Milvus | åˆ†å¸ƒå¼å‘é‡æ•°æ®åº“ |
| Weaviate | äº‘åŸç”Ÿå‘é‡æ•°æ®åº“ |
| Chroma | è½»é‡çº§å‘é‡æ•°æ®åº“ |
| PgVector | PostgreSQL å‘é‡æ‰©å±• |
| Elasticsearch | å…¨æ–‡+å‘é‡æ··åˆæ£€ç´¢ |
| Redis | å†…å­˜å‘é‡æ£€ç´¢ |
| VikingDB | ç«å±±å¼•æ“å‘é‡åº“ |
| Tencent Vector DB | è…¾è®¯äº‘å‘é‡åº“ |
| OceanBase | OceanBase å‘é‡æ£€ç´¢ |
| TableStore | é˜¿é‡Œäº‘è¡¨æ ¼å­˜å‚¨ |
| Matrixone | åˆ†å¸ƒå¼å‘é‡æ•°æ®åº“ |
| Byzer | Byzer å‘é‡æ£€ç´¢ |
| Upstash | Serverless å‘é‡æ•°æ®åº“ |
| Couchbase | å¤šæ¨¡å‹æ•°æ®åº“ |
| Baidu Vector DB | ç™¾åº¦å‘é‡åº“ |
| OpenSearch | AWS å‘é‡æ£€ç´¢ |
| AnalyticDB | é˜¿é‡Œäº‘åˆ†æå‹æ•°æ®åº“ |
| TDSQL | è…¾è®¯äº‘åˆ†å¸ƒå¼æ•°æ®åº“ |
| TiDB | åˆ†å¸ƒå¼ HTAP æ•°æ®åº“ |

### 4.3 å‘é‡å­˜å‚¨å·¥å‚

```python
class Vector:
    def __init__(self, dataset: Dataset):
        # æ ¹æ®é…ç½®é€‰æ‹©å‘é‡æ•°æ®åº“ç±»å‹
        # æ”¯æŒ config é…ç½®æˆ– dataset ç´¢å¼•ç»“æ„æŒ‡å®š
        
    def create(self, documents: list[Document]) -> list[str]:
        # 1. è°ƒç”¨ Embedding æ¨¡å‹ç”Ÿæˆå‘é‡
        # 2. è°ƒç”¨å‘é‡æ•°æ®åº“å­˜å‚¨
        # 3. è¿”å›æ–‡æ¡£ ID åˆ—è¡¨
        
    def search_by_vector(self, query: str, **kwargs) -> list[Document]:
        # 1. æŸ¥è¯¢å‘é‡åŒ–
        # 2. å‘é‡ç›¸ä¼¼åº¦æ£€ç´¢
        # 3. è¿”å›æ–‡æ¡£åˆ—è¡¨
```

## 5. å…³é”®è¯æ£€ç´¢å±‚

### 5.1 å…³é”®è¯æ£€ç´¢æŠ½è±¡

```python
class KeywordBase(ABC):
    @abstractmethod
    def add_texts(self, documents: list[Document], **kwargs) -> list[str]
    
    @abstractmethod
    def search(self, query: str, **kwargs) -> list[Document]
    
    @abstractmethod
    def delete_by_ids(self, ids: list[str]) -> None
```

### 5.2 Jieba åˆ†è¯

Dify å†…ç½® Jieba åˆ†è¯ä½œä¸ºå…³é”®è¯æ£€ç´¢æ–¹æ¡ˆï¼š

```python
class Jieba(KeywordBase):
    # ä½¿ç”¨ Jieba è¿›è¡Œä¸­æ–‡åˆ†è¯
    # æ„å»ºå€’æ’ç´¢å¼•
    # æ”¯æŒå…³é”®è¯åŒ¹é…æ£€ç´¢
```

### 5.3 å…³é”®è¯ç±»å‹

| ç±»å‹ | è¯´æ˜ |
| :--- | :--- |
| `jieba` | Jieba åˆ†è¯ + å€’æ’ç´¢å¼• |
| `elastic_search` | Elasticsearch å…¨æ–‡æ£€ç´¢ |

## 6. åµŒå…¥æ¨¡å‹å±‚

### 6.1 åµŒå…¥æ¨¡å‹æ¥å£

```python
class Embeddings(ABC):
    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """æ‰¹é‡æ–‡æ¡£å‘é‡åŒ–"""
        
    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """æŸ¥è¯¢æ–‡æœ¬å‘é‡åŒ–"""
        
    @abstractmethod
    def embed_multimodal_documents(self, multimodel_documents: list[dict]) -> list[list[float]]:
        """å¤šæ¨¡æ€æ–‡æ¡£å‘é‡åŒ–"""
        
    @abstractmethod
    def embed_multimodal_query(self, multimodel_document: dict) -> list[float]:
        """å¤šæ¨¡æ€æŸ¥è¯¢å‘é‡åŒ–"""
        
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        """å¼‚æ­¥æ‰¹é‡æ–‡æ¡£å‘é‡åŒ–"""
        
    async def aembed_query(self, text: str) -> list[float]:
        """å¼‚æ­¥æŸ¥è¯¢æ–‡æœ¬å‘é‡åŒ–"""
```

### 6.2 ç¼“å­˜åµŒå…¥

Dify æ”¯æŒåµŒå…¥ç¼“å­˜ï¼ˆ`CachedEmbedding`ï¼‰ï¼Œé¿å…é‡å¤å‘é‡åŒ–ç›¸åŒå†…å®¹ï¼Œæå‡æ€§èƒ½ã€‚

## 7. æ£€ç´¢æœåŠ¡

### 7.1 æ£€ç´¢æ–¹æ³•

```python
class RetrievalMethod(StrEnum):
    SEMANTIC_SEARCH = "semantic_search"    # è¯­ä¹‰æ£€ç´¢ï¼ˆå‘é‡ï¼‰
    FULL_TEXT_SEARCH = "full_text_search"  # å…¨æ–‡æ£€ç´¢ï¼ˆå…³é”®è¯ï¼‰
    HYBRID_SEARCH = "hybrid_search"        # æ··åˆæ£€ç´¢ï¼ˆè¯­ä¹‰+å…¨æ–‡ï¼‰
    KEYWORD_SEARCH = "keyword_search"      # å…³é”®è¯æ£€ç´¢
```

### 7.2 æ£€ç´¢æµç¨‹

```python
# DatasetRetrieval æ ¸å¿ƒæ£€ç´¢æµç¨‹
def retrieve():
    # 1. è§£ææ£€ç´¢é…ç½®ï¼ˆæ£€ç´¢æ–¹æ³•ã€top_kã€åˆ†æ•°é˜ˆå€¼ç­‰ï¼‰
    # 2. æ ¹æ®æ£€ç´¢æ–¹æ³•è°ƒç”¨å¯¹åº”æœåŠ¡
    #    - è¯­ä¹‰æ£€ç´¢ï¼šå‘é‡ç›¸ä¼¼åº¦æœç´¢
    #    - å…¨æ–‡æ£€ç´¢ï¼šå…³é”®è¯/å…¨æ–‡æœç´¢
    #    - æ··åˆæ£€ç´¢ï¼šç»“åˆè¯­ä¹‰+å…¨æ–‡ç»“æœ
    # 3. æ•°æ®åå¤„ç†ï¼ˆé‡æ’ã€è¿‡æ»¤ï¼‰
    # 4. è¿”å›æ£€ç´¢ç»“æœ
```

### 7.3 å¤šæ•°æ®é›†æ£€ç´¢

Dify æ”¯æŒå¤šçŸ¥è¯†åº“æ£€ç´¢è·¯ç”±ï¼š

| è·¯ç”±ç­–ç•¥ | è¯´æ˜ |
| :--- | :--- |
| Function Call è·¯ç”± | LLM è‡ªä¸»å†³å®šæ£€ç´¢å“ªä¸ªçŸ¥è¯†åº“ |
| React è·¯ç”± | Agent é£æ ¼çš„å¤šçŸ¥è¯†åº“æ£€ç´¢ |

### 7.4 æ£€ç´¢é…ç½®æ¨¡å‹

```python
class RetrievalConfig:
    search_method: RetrievalMethod       # æ£€ç´¢æ–¹æ³•
    reranking_enable: bool               # æ˜¯å¦å¯ç”¨é‡æ’
    reranking_model: dict                # é‡æ’æ¨¡å‹é…ç½®
    top_k: int                           # è¿”å›ç»“æœæ•°é‡
    score_threshold_enabled: bool        # æ˜¯å¦å¯ç”¨åˆ†æ•°é˜ˆå€¼
    score_threshold: float               # åˆ†æ•°é˜ˆå€¼
```

## 8. æ•°æ®åå¤„ç†

### 8.1 åå¤„ç†å™¨æ¶æ„

```python
class DataPostProcessor:
    def __init__(
        self,
        tenant_id: str,
        reranking_mode: str,              # é‡æ’æ¨¡å¼
        reranking_model: dict | None,     # é‡æ’æ¨¡å‹
        weights: dict | None,             # æƒé‡é…ç½®
        reorder_enabled: bool = False     # æ˜¯å¦å¯ç”¨é‡æ’åº
    ):
        self.rerank_runner = ...   # é‡æ’æ‰§è¡Œå™¨
        self.reorder_runner = ...  # é‡æ’åºæ‰§è¡Œå™¨

    def invoke(self, query, documents, score_threshold, top_n) -> list[Document]:
        # 1. æ‰§è¡Œé‡æ’ï¼ˆå¦‚æœæœ‰ï¼‰
        if self.rerank_runner:
            documents = self.rerank_runner.run(query, documents, score_threshold, top_n)
        # 2. æ‰§è¡Œé‡æ’åºï¼ˆå¦‚æœæœ‰ï¼‰
        if self.reorder_runner:
            documents = self.reorder_runner.run(documents)
        return documents
```

### 8.2 é‡æ’æ¨¡å¼

| æ¨¡å¼ | è¯´æ˜ |
| :--- | :--- |
| `weighted_score` | åŠ æƒåˆ†æ•°é‡æ’ï¼ˆå‘é‡+å…³é”®è¯æƒé‡ï¼‰ |
| `reranking_model` | æ¨¡å‹é‡æ’ï¼ˆCross-Encoder ç­‰ï¼‰ |

### 8.3 åŠ æƒé‡æ’é…ç½®

```python
class Weights:
    vector_setting: VectorSetting      # å‘é‡æƒé‡é…ç½®
        - vector_weight: float         # å‘é‡æƒé‡
        - embedding_provider_name: str # åµŒå…¥æ¨¡å‹æä¾›è€…
        - embedding_model_name: str    # åµŒå…¥æ¨¡å‹åç§°
    keyword_setting: KeywordSetting    # å…³é”®è¯æƒé‡é…ç½®
        - keyword_weight: float        # å…³é”®è¯æƒé‡
```

### 8.4 é‡æ’åºï¼ˆReorderï¼‰

é‡æ’åºæ˜¯å¯¹æ£€ç´¢ç»“æœè¿›è¡ŒäºŒæ¬¡æ’åºçš„è¿‡ç¨‹ï¼Œé€šå¸¸åŸºäºç›¸å…³æ€§ã€æ—¶é—´ç­‰å› ç´ ã€‚

## 9. æ•°æ®æ¨¡å‹è®¾è®¡

### 9.1 çŸ¥è¯†åº“ï¼ˆDatasetï¼‰

```python
class Dataset(Base):
    id: str
    tenant_id: str                    # ç§Ÿæˆ· ID
    name: str                         # çŸ¥è¯†åº“åç§°
    description: str                  # æè¿°
    provider: str                     # æä¾›è€…ï¼ˆvendor/externalï¼‰
    permission: str                   # æƒé™ï¼ˆonly_me/all_team_members/partial_membersï¼‰
    data_source_type: str             # æ•°æ®æºç±»å‹ï¼ˆupload_file/notion_page/websiteï¼‰
    indexing_technique: str           # ç´¢å¼•æŠ€æœ¯ï¼ˆhigh_quality/economyï¼‰
    index_struct: str                 # ç´¢å¼•ç»“æ„ï¼ˆJSONï¼‰
    embedding_model: str              # åµŒå…¥æ¨¡å‹åç§°
    embedding_model_provider: str     # åµŒå…¥æ¨¡å‹æä¾›è€…
    retrieval_model: dict             # æ£€ç´¢æ¨¡å‹é…ç½®ï¼ˆJSONï¼‰
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime
```

### 9.2 æ–‡æ¡£ï¼ˆDocumentï¼‰

```python
class Document(Base):
    id: str
    tenant_id: str
    dataset_id: str                   # æ‰€å±çŸ¥è¯†åº“
    position: int                     # ä½ç½®
    data_source_type: str             # æ•°æ®æºç±»å‹
    data_source_info: str             # æ•°æ®æºä¿¡æ¯ï¼ˆJSONï¼‰
    dataset_process_rule_id: str      # å¤„ç†è§„åˆ™ ID
    batch: str                        # æ‰¹æ¬¡å·
    name: str                         # æ–‡æ¡£åç§°
    created_from: str                 # åˆ›å»ºæ¥æº
    created_by: str
    created_at: datetime
    processing_started_at: datetime   # å¼€å§‹å¤„ç†æ—¶é—´
    file_id: str                      # æ–‡ä»¶ ID
    word_count: int                   # å­—æ•°
    tokens: int                       # Token æ•°
    indexing_status: str              # ç´¢å¼•çŠ¶æ€ï¼ˆwaiting/parsing/indexing/error/completedï¼‰
    enabled: bool                     # æ˜¯å¦å¯ç”¨
    archived: bool                    # æ˜¯å¦å½’æ¡£
    error: str                        # é”™è¯¯ä¿¡æ¯
    doc_form: str                     # æ–‡æ¡£å½¢å¼ï¼ˆtext_model/qa_model/hierarchical_modelï¼‰
    doc_language: str                 # æ–‡æ¡£è¯­è¨€
    segment_count: int                # ç‰‡æ®µæ•°é‡
    hit_count: int                    # å‘½ä¸­æ¬¡æ•°
```

### 9.3 æ–‡æ¡£ç‰‡æ®µï¼ˆDocumentSegmentï¼‰

```python
class DocumentSegment(Base):
    id: str
    tenant_id: str
    dataset_id: str
    document_id: str                  # æ‰€å±æ–‡æ¡£
    position: int                     # ä½ç½®
    content: str                      # ç‰‡æ®µå†…å®¹
    word_count: int                   # å­—æ•°
    tokens: int                       # Token æ•°
    keywords: list[str]               # å…³é”®è¯
    index_node_id: str                # ç´¢å¼•èŠ‚ç‚¹ ID
    index_node_hash: str              # ç´¢å¼•èŠ‚ç‚¹ Hash
    hit_count: int                    # å‘½ä¸­æ¬¡æ•°
    enabled: bool                     # æ˜¯å¦å¯ç”¨
    disabled_at: datetime             # ç¦ç”¨æ—¶é—´
    disabled_by: str                  # ç¦ç”¨äºº
    status: str                       # çŠ¶æ€ï¼ˆwaiting/indexing/completed/errorï¼‰
    error: str                        # é”™è¯¯ä¿¡æ¯
    stopping_error: str               # åœæ­¢é”™è¯¯
```

### 9.4 å¤„ç†è§„åˆ™ï¼ˆDatasetProcessRuleï¼‰

```python
class DatasetProcessRule(Base):
    id: str
    dataset_id: str
    mode: str                         # æ¨¡å¼ï¼ˆautomatic/custom/hierarchicalï¼‰
    rules: dict                       # è§„åˆ™é…ç½®ï¼ˆJSONï¼‰
    created_by: str
    created_at: datetime
```

### 9.5 çŸ¥è¯†åº“æŸ¥è¯¢è®°å½•ï¼ˆDatasetQueryï¼‰

```python
class DatasetQuery(Base):
    id: str
    tenant_id: str
    dataset_id: str
    content: str                      # æŸ¥è¯¢å†…å®¹
    source: str                       # æ¥æºï¼ˆapp/explorerï¼‰
    source_app_id: str                # æ¥æºåº”ç”¨ ID
    created_by_role: str              # åˆ›å»ºè€…è§’è‰²
    created_by: str
    created_at: datetime
```

## 10. å®Œæ•´ RAG ç®¡çº¿æµç¨‹

### 10.1 æ–‡æ¡£ç´¢å¼•æµç¨‹

```
1. ç”¨æˆ·ä¸Šä¼ æ–‡æ¡£/é€‰æ‹©æ•°æ®æº
   â†“
2. åˆ›å»º Dataset å’Œ Document è®°å½•
   â†“
3. é€‰æ‹©å¤„ç†è§„åˆ™ï¼ˆè‡ªåŠ¨/è‡ªå®šä¹‰/å±‚çº§ï¼‰
   â†“
4. Extract: æå–æ–‡æ¡£å†…å®¹ï¼ˆæ ¹æ®æ–‡ä»¶æ ¼å¼é€‰æ‹©å¯¹åº”æå–å™¨ï¼‰
   â†“
5. Clean: æ¸…æ´—æ–‡æ¡£å†…å®¹ï¼ˆåº”ç”¨é¢„å¤„ç†è§„åˆ™ï¼‰
   â†“
6. Split: åˆ‡åˆ†æ–‡æ¡£ï¼ˆæ ¹æ®åˆ‡åˆ†é…ç½®ç”Ÿæˆ chunksï¼‰
   â†“
7. Embedding: å‘é‡åŒ–æ¯ä¸ª chunkï¼ˆå¦‚æœæ˜¯é«˜è´¨é‡ç´¢å¼•ï¼‰
   â†“
8. Store: 
   - å‘é‡å­˜å‚¨ï¼ˆé«˜è´¨é‡ç´¢å¼•ï¼‰
   - å…³é”®è¯ç´¢å¼•ï¼ˆæ‰€æœ‰ç´¢å¼•ç±»å‹ï¼‰
   - æ–‡æ¡£ç‰‡æ®µå­˜å‚¨åˆ° PostgreSQL
   â†“
9. æ›´æ–°ç´¢å¼•çŠ¶æ€ä¸º completed
```

### 10.2 æ£€ç´¢æµç¨‹

```
1. ç”¨æˆ·è¾“å…¥æŸ¥è¯¢
   â†“
2. æŸ¥è¯¢å‘é‡åŒ–ï¼ˆè¯­ä¹‰æ£€ç´¢/æ··åˆæ£€ç´¢ï¼‰
   â†“
3. å¤šè·¯å¬å›:
   - è¯­ä¹‰æ£€ç´¢: search_by_vector
   - å…¨æ–‡æ£€ç´¢: search_by_full_text
   - å…³é”®è¯æ£€ç´¢: keyword search
   â†“
4. ç»“æœåˆå¹¶ï¼ˆæ··åˆæ£€ç´¢æ—¶ï¼‰
   â†“
5. æ•°æ®åå¤„ç†:
   - é‡æ’ï¼ˆRerankï¼‰: æ¨¡å‹é‡æ’æˆ–åŠ æƒåˆ†æ•°é‡æ’
   - é‡æ’åºï¼ˆReorderï¼‰: äºŒæ¬¡æ’åº
   - åˆ†æ•°é˜ˆå€¼è¿‡æ»¤
   - Top-K æˆªæ–­
   â†“
6. è¿”å›æ£€ç´¢ç»“æœï¼ˆDocument åˆ—è¡¨ï¼‰
   â†“
7. å°†ç»“æœä½œä¸ºä¸Šä¸‹æ–‡æ³¨å…¥ LLM Prompt
   â†“
8. LLM ç”Ÿæˆå›ç­”
```

### 10.3 æ£€ç´¢é…ç½®ç¤ºä¾‹

```python
{
    "search_method": "hybrid_search",     # æ··åˆæ£€ç´¢
    "reranking_enable": True,             # å¯ç”¨é‡æ’
    "reranking_model": {
        "reranking_provider_name": "cohere",
        "reranking_model_name": "rerank-multilingual-v3.0"
    },
    "top_k": 8,                           # è¿”å› 8 æ¡ç»“æœ
    "score_threshold_enabled": True,      # å¯ç”¨åˆ†æ•°é˜ˆå€¼
    "score_threshold": 0.5                # é˜ˆå€¼ 0.5
}
```

## 11. å¤šæ¨¡æ€æ”¯æŒ

Dify æ”¯æŒå¤šæ¨¡æ€æ–‡æ¡£å¤„ç†ï¼š

### 11.1 å¤šæ¨¡æ€æ–‡æ¡£æ¨¡å‹

```python
class AttachmentDocument(BaseModel):
    page_content: str
    provider: str | None = "dify"
    vector: list[float] | None = None
    metadata: dict[str, Any] = {}
```

### 11.2 å¤šæ¨¡æ€å¤„ç†

- ä»æ–‡æ¡£å†…å®¹ä¸­æå–å›¾ç‰‡ï¼ˆMarkdown å›¾ç‰‡è§£æï¼‰
- å›¾ç‰‡é™„ä»¶ç»‘å®šåˆ°æ–‡æ¡£ç‰‡æ®µ
- å¤šæ¨¡æ€å‘é‡åŒ–ï¼ˆæ”¯æŒå›¾ç‰‡å’Œæ–‡æœ¬è”åˆæ£€ç´¢ï¼‰
- æ–‡ä»¶å¼•ç”¨ç®¡ç†ï¼ˆ`build_file_reference`ï¼‰

## 12. çŸ¥è¯†åº“å·¥å…·é›†æˆ

Dify å°†çŸ¥è¯†åº“æ£€ç´¢å°è£…ä¸º Agent å·¥å…·ï¼š

```python
class DatasetRetrieverBaseTool:
    # å°†çŸ¥è¯†åº“æ£€ç´¢å°è£…ä¸º Agent å¯è°ƒç”¨çš„å·¥å…·
    # æ”¯æŒåœ¨ Agent å·¥ä½œæµä¸­è‡ªä¸»æ£€ç´¢çŸ¥è¯†åº“
    # è¿”å›æ£€ç´¢ç»“æœä½œä¸ºä¸Šä¸‹æ–‡
```

## 13. å¯¹å¤–çŸ¥è¯† API

Dify æ”¯æŒå¤–éƒ¨çŸ¥è¯†åº“é›†æˆï¼š

| é›†æˆæ–¹å¼ | è¯´æ˜ |
| :--- | :--- |
| External Knowledge API | é€šè¿‡ API å¯¹æ¥å¤–éƒ¨çŸ¥è¯†åº“ |
| External Dataset Service | å¤–éƒ¨çŸ¥è¯†æ£€ç´¢æœåŠ¡ |

## 14. å…³é”®è®¾è®¡æ¨¡å¼

### 14.1 å·¥å‚æ¨¡å¼

- `VectorFactory`: æ ¹æ®é…ç½®åˆ›å»ºå¯¹åº”å‘é‡æ•°æ®åº“å®ä¾‹
- `KeywordFactory`: æ ¹æ®é…ç½®åˆ›å»ºå¯¹åº”å…³é”®è¯æ£€ç´¢å®ä¾‹
- `IndexProcessorFactory`: æ ¹æ®ç´¢å¼•ç±»å‹åˆ›å»ºå¯¹åº”ç´¢å¼•å¤„ç†å™¨
- `RerankRunnerFactory`: æ ¹æ®é‡æ’æ¨¡å¼åˆ›å»ºå¯¹åº”é‡æ’æ‰§è¡Œå™¨

### 14.2 ç­–ç•¥æ¨¡å¼

- æ£€ç´¢æ–¹æ³•ç­–ç•¥ï¼šè¯­ä¹‰/å…¨æ–‡/æ··åˆ/å…³é”®è¯
- é‡æ’ç­–ç•¥ï¼šåŠ æƒåˆ†æ•°/æ¨¡å‹é‡æ’
- åˆ‡åˆ†ç­–ç•¥ï¼šè‡ªåŠ¨/è‡ªå®šä¹‰/å±‚çº§

### 14.3 ç®¡é“æ¨¡å¼

```
Extract â†’ Clean â†’ Split â†’ Embed â†’ Store â†’ Retrieve â†’ PostProcess
```

æ¯ä¸ªé˜¶æ®µç‹¬ç«‹å¯æ›¿æ¢ï¼Œæ”¯æŒçµæ´»ç»„åˆã€‚

## 15. æ€§èƒ½ä¼˜åŒ–

### 15.1 åµŒå…¥ç¼“å­˜

- ç›¸åŒå†…å®¹ä¸é‡å¤å‘é‡åŒ–
- åŸºäº Hash æ£€æµ‹å†…å®¹æ˜¯å¦å·²å­˜åœ¨

### 15.2 å¼‚æ­¥å¤„ç†

- æ–‡æ¡£ç´¢å¼•å¼‚æ­¥æ‰§è¡Œï¼ˆCelery ä»»åŠ¡ï¼‰
- æ”¯æŒæ‰¹é‡ç´¢å¼•

### 15.3 åˆ†å—å¤„ç†

- å¤§æ–‡æ¡£åˆ‡åˆ†ä¸ºå° chunk
- é¿å…å•æ¬¡å‘é‡åŒ–è¿‡å¤§

## 16. åƒæ™ºè½åœ°æ–¹æ¡ˆ

### 16.1 MVP é˜¶æ®µç›®æ ‡

åŸºäºåƒæ™ºå½“å‰æ¶æ„ï¼Œå®ç°ç®€åŒ–ç‰ˆ RAG ç®¡çº¿ï¼š

| æ¨¡å— | MVP æ–¹æ¡ˆ | è¯´æ˜ |
| :--- | :--- | :--- |
| æ–‡æ¡£æå– | æ”¯æŒ PDF/TXT/Markdown | è¦†ç›–æœ€å¸¸ç”¨æ ¼å¼ |
| æ–‡æœ¬åˆ‡åˆ† | RecursiveCharacterTextSplitter | é€’å½’å­—ç¬¦åˆ‡åˆ† |
| åµŒå…¥æ¨¡å‹ | OpenAI å…¼å®¹ API | å¤ç”¨ç°æœ‰ Provider æŠ½è±¡ |
| å‘é‡å­˜å‚¨ | PgVector / Qdrant | ä¼˜å…ˆ PgVectorï¼ˆå·²æœ‰ PostgreSQLï¼‰ |
| å…³é”®è¯æ£€ç´¢ | PostgreSQL å…¨æ–‡æ£€ç´¢ | åˆ©ç”¨ PG tsvector |
| æ£€ç´¢æ–¹æ³• | è¯­ä¹‰æ£€ç´¢ + æ··åˆæ£€ç´¢ | æ”¯æŒå‘é‡+å…¨æ–‡ |
| é‡æ’ | åˆ†æ•°é˜ˆå€¼è¿‡æ»¤ | MVP æš‚ä¸å¼•å…¥é‡æ’æ¨¡å‹ |

### 16.2 æŠ€æœ¯é€‰å‹

| ç»„ä»¶ | æ¨èæ–¹æ¡ˆ | å¤‡é€‰æ–¹æ¡ˆ |
| :--- | :--- | :--- |
| å‘é‡æ•°æ®åº“ | **PgVector** | Qdrant, Chroma |
| åµŒå…¥æ¨¡å‹ | OpenAI å…¼å®¹ | Cohere, æœ¬åœ°æ¨¡å‹ |
| åˆ†è¯å™¨ | Jiebaï¼ˆä¸­æ–‡ï¼‰ | PG å†…ç½®åˆ†è¯ |
| å¼‚æ­¥ä»»åŠ¡ | Celery + Redis | å·²æœ‰åŸºç¡€è®¾æ–½ |
| æ–‡ä»¶å­˜å‚¨ | æœ¬åœ°å­˜å‚¨ / S3 | å·²æœ‰åŸºç¡€è®¾æ–½ |

### 16.3 æ•°æ®è¡¨è®¾è®¡

```sql
-- çŸ¥è¯†åº“è¡¨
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

-- çŸ¥è¯†åº“æ–‡æ¡£è¡¨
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

-- æ–‡æ¡£ç‰‡æ®µè¡¨
CREATE TABLE document_segments (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid(),
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id),
    document_id     VARCHAR(64)   NOT NULL REFERENCES knowledge_documents(id),
    workspace_id    VARCHAR(64)   NOT NULL,
    content         TEXT          NOT NULL,
    token_count     INTEGER,
    keywords        JSONB         DEFAULT '[]',
    vector_id       VARCHAR(100), -- å‘é‡å­˜å‚¨ä¸­çš„ ID
    hit_count       INTEGER       DEFAULT 0,
    enabled         BOOLEAN       DEFAULT TRUE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
```

### 16.4 ç›®å½•ç»“æ„è®¾è®¡

```
backend/app/core/rag/
â”œâ”€â”€ __init__.py
â”œâ”€â”€ extractor/              # æ–‡æ¡£æå–å™¨
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ base.py            # æŠ½è±¡åŸºç±»
â”‚   â”œâ”€â”€ pdf_extractor.py
â”‚   â”œâ”€â”€ text_extractor.py
â”‚   â”œâ”€â”€ markdown_extractor.py
â”‚   â””â”€â”€ extract_processor.py  # ç»Ÿä¸€è°ƒåº¦
â”œâ”€â”€ splitter/               # æ–‡æœ¬åˆ‡åˆ†å™¨
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ base.py
â”‚   â””â”€â”€ recursive_splitter.py
â”œâ”€â”€ embedding/              # åµŒå…¥æ¨¡å‹
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ base.py
â”‚   â””â”€â”€ openai_embedding.py
â”œâ”€â”€ vector_store/           # å‘é‡å­˜å‚¨
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ base.py
â”‚   â”œâ”€â”€ pgvector_store.py
â”‚   â””â”€â”€ factory.py
â”œâ”€â”€ retrieval/              # æ£€ç´¢æœåŠ¡
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ retrieval_service.py
â”‚   â””â”€â”€ retrieval_methods.py
â”œâ”€â”€ rerank/                 # é‡æ’
â”‚   â”œâ”€â”€ __init__.py
â”‚   â””â”€â”€ score_rerank.py
â”œâ”€â”€ entities/               # å®ä½“å®šä¹‰
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ document.py
â”‚   â”œâ”€â”€ retrieval_config.py
â”‚   â””â”€â”€ processing_config.py
â””â”€â”€ pipeline/               # ç®¡çº¿ç¼–æ’
    â”œâ”€â”€ __init__.py
    â”œâ”€â”€ index_pipeline.py
    â””â”€â”€ retrieval_pipeline.py
```

### 16.5 API è®¾è®¡

```python
# çŸ¥è¯†åº“ç®¡ç†
POST   /api/v1/knowledge-bases              # åˆ›å»ºçŸ¥è¯†åº“
GET    /api/v1/knowledge-bases              # åˆ—è¡¨
GET    /api/v1/knowledge-bases/{id}         # è¯¦æƒ…
PUT    /api/v1/knowledge-bases/{id}         # æ›´æ–°
DELETE /api/v1/knowledge-bases/{id}         # åˆ é™¤

# æ–‡æ¡£ç®¡ç†
POST   /api/v1/knowledge-bases/{id}/documents        # ä¸Šä¼ æ–‡æ¡£
GET    /api/v1/knowledge-bases/{id}/documents        # æ–‡æ¡£åˆ—è¡¨
DELETE /api/v1/knowledge-bases/{id}/documents/{docId} # åˆ é™¤æ–‡æ¡£

# æ£€ç´¢
POST   /api/v1/knowledge-bases/{id}/retrieve         # æ£€ç´¢çŸ¥è¯†åº“

# ç‰‡æ®µç®¡ç†
GET    /api/v1/knowledge-bases/{id}/segments         # ç‰‡æ®µåˆ—è¡¨
PUT    /api/v1/knowledge-bases/{id}/segments/{segId} # æ›´æ–°ç‰‡æ®µï¼ˆå¯ç”¨/ç¦ç”¨ï¼‰
```

### 16.6 å®æ–½è·¯å¾„

| é˜¶æ®µ | å†…å®¹ | ä¼˜å…ˆçº§ |
| :--- | :--- | :--- |
| **ç¬¬ä¸€é˜¶æ®µ** | åŸºç¡€ç®¡çº¿æ­å»º | P0 |
| | - æ–‡æ¡£æå–å™¨ï¼ˆPDF/TXT/MDï¼‰ | |
| | - æ–‡æœ¬åˆ‡åˆ†å™¨ | |
| | - åµŒå…¥æ¨¡å‹é›†æˆ | |
| **ç¬¬äºŒé˜¶æ®µ** | å­˜å‚¨ä¸æ£€ç´¢ | P0 |
| | - PgVector å‘é‡å­˜å‚¨ | |
| | - PG å…¨æ–‡æ£€ç´¢ | |
| | - æ£€ç´¢æœåŠ¡ API | |
| **ç¬¬ä¸‰é˜¶æ®µ** | å·¥ä½œæµé›†æˆ | P1 |
| | - çŸ¥è¯†åº“æ£€ç´¢èŠ‚ç‚¹ | |
| | - æ£€ç´¢ç»“æœæ³¨å…¥ LLM | |
| | - å‰ç«¯çŸ¥è¯†åº“ç®¡ç† | |
| **ç¬¬å››é˜¶æ®µ** | å¢å¼ºèƒ½åŠ› | P2 |
| | - é‡æ’æ¨¡å‹ | |
| | - å¤šæ¨¡æ€æ”¯æŒ | |
| | - æ›´å¤šæ–‡æ¡£æ ¼å¼ | |

### 16.7 ä¸ç°æœ‰æ¶æ„é›†æˆ

**èŠ‚ç‚¹é›†æˆ**ï¼š

åœ¨ç°æœ‰å·¥ä½œæµå¼•æ“ä¸­æ–°å¢ `knowledge-retrieval` èŠ‚ç‚¹ï¼š

```python
class KnowledgeRetrievalNodeHandler(NodeHandler):
    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        # 1. è·å–æŸ¥è¯¢æ–‡æœ¬
        query = context.inputs.get("query")
        # 2. è°ƒç”¨æ£€ç´¢æœåŠ¡
        results = await retrieval_service.retrieve(
            knowledge_base_id=context.config.get("knowledgeBaseId"),
            query=query,
            top_k=context.config.get("topK", 5),
            score_threshold=context.config.get("scoreThreshold", 0.0)
        )
        # 3. è¿”å›æ£€ç´¢ç»“æœ
        return NodeExecutionResult(
            status="succeeded",
            outputs={"documents": results}
        )
```

**Provider å¤ç”¨**ï¼š

å¤ç”¨ç°æœ‰çš„ Provider æŠ½è±¡å±‚è°ƒç”¨åµŒå…¥æ¨¡å‹å’Œ LLMï¼š

```python
# åµŒå…¥æ¨¡å‹è°ƒç”¨ï¼ˆå¤ç”¨ Provider æŠ½è±¡ï¼‰
embedding = provider_manager.get_embedding(provider, model)
vectors = await embedding.embed_documents(texts)
```

## 17. ä¸ Dify çš„å·®å¼‚åˆ†æ

| ç»´åº¦ | Dify | åƒæ™ºï¼ˆç›®æ ‡ï¼‰ |
| :--- | :--- | :--- |
| æ–‡æ¡£æ ¼å¼æ”¯æŒ | 15+ ç§æ ¼å¼ + Web æŠ“å– | MVP 3 ç§ï¼ˆPDF/TXT/MDï¼‰ |
| å‘é‡æ•°æ®åº“ | 20+ ç§ | 1-2 ç§ï¼ˆPgVectorï¼‰ |
| ç´¢å¼•ç±»å‹ | æ®µè½/QA/çˆ¶å­ | MVP æ®µè½ç´¢å¼• |
| æ£€ç´¢æ–¹æ³• | è¯­ä¹‰/å…¨æ–‡/æ··åˆ/å…³é”®è¯ | è¯­ä¹‰+æ··åˆ |
| é‡æ’ | æ¨¡å‹é‡æ’ + åŠ æƒåˆ†æ•° | MVP ä»…åˆ†æ•°é˜ˆå€¼ |
| å¤šæ¨¡æ€ | æ”¯æŒå›¾ç‰‡åµŒå…¥ | æš‚ä¸æ”¯æŒ |
| å¤–éƒ¨çŸ¥è¯†åº“ | æ”¯æŒ | æš‚ä¸æ”¯æŒ |
| å¼‚æ­¥ç´¢å¼• | Celery ä»»åŠ¡ | Celery ä»»åŠ¡ï¼ˆå·²æœ‰ï¼‰ |
| å‰ç«¯çŸ¥è¯†åº“ç®¡ç† | å®Œæ•´çŸ¥è¯†åº“å·¥ä½œå° | ç®€åŒ–ç‰ˆç®¡ç† |

## 18. å‚è€ƒèµ„æ–™

- Dify æºç ï¼š`reference-projects/dify/api/core/rag/`
- Dify æ•°æ®æ¨¡å‹ï¼š`reference-projects/dify/api/models/dataset.py`
- Dify RAG ç®¡çº¿ï¼š`reference-projects/dify/api/core/rag/index_processor/`
- Dify æ£€ç´¢æœåŠ¡ï¼š`reference-projects/dify/api/core/rag/retrieval/dataset_retrieval.py`

## 2026-06-22 è¿è¡Œæ—¶è¯´æ˜

- `knowledge_bases.embedding_provider` ä¸ `knowledge_bases.embedding_model` åªæ˜¯çŸ¥è¯†åº“ä¾§çš„æ¨¡å‹é€‰æ‹©å­—æ®µï¼Œä¸æ˜¯å®Œæ•´è¿è¡Œæ—¶æ¨¡å‹é…ç½®æ¥æºã€‚
- å®é™… embedding è¿è¡Œæ—¶é…ç½®ï¼ˆ`base_url`ã€`api_key`ã€`is_full_url`ã€å¯ç”¨/é»˜è®¤é€‰æ‹©ï¼‰åœ¨ç´¢å¼•ä¸æ£€ç´¢ä¸¤ä¸ªé˜¶æ®µéƒ½ç»Ÿä¸€ä» `model_configs` è§£æã€‚
- Pgvector ä»ç„¶æ˜¯â€œä¸€å¼ è¡¨å›ºå®šä¸€ä¸ªç»´åº¦â€ï¼Œå› ä¸º PostgreSQL `vector(n)` è¦æ±‚ç»´åº¦å›ºå®šï¼›ç°åœ¨å®ç°æ”¹ä¸ºæŒ‰çœŸå® embedding é•¿åº¦åšè¿è¡Œæ—¶æ ¡éªŒï¼Œå› æ­¤ä¸åŒçŸ¥è¯†åº“ä½¿ç”¨ä¸åŒç»´åº¦æ¨¡å‹ä¹Ÿèƒ½å®‰å…¨å…±å­˜ã€‚
- å¦‚æœæŸçŸ¥è¯†åº“ç°æœ‰å‘é‡è¡¨ç»´åº¦ä¸æ­£ç¡®ä½†è¡¨å†…æ²¡æœ‰æ•°æ®ï¼Œä¼šè‡ªåŠ¨æŒ‰æ­£ç¡®ç»´åº¦é‡å»ºï¼›å¦‚æœè¡¨å†…å·²æœ‰æ•°æ®ï¼Œåç«¯ä¼šæ˜ç¡®æŠ›å‡ºç»´åº¦ä¸åŒ¹é…é”™è¯¯ï¼Œé¿å…æ··å…¥ä¸å…¼å®¹å‘é‡ã€‚

## 2026-06-22 MinIO ¶ÔÏó´æ´¢ÊµÏÖ

- ĞÂÔö `backend/app/services/object_storage_service.py`£¬·â×° MinIO ¿Í»§¶Ë¡¢½¨Í°¡¢ÉÏ´«×Ö½ÚÁ÷¡¢ÏÂÔØµ½ÁÙÊ±ÎÄ¼ş¡¢É¾³ı¶ÔÏóµÈ»ù´¡ÄÜÁ¦¡£
- ÉÏ´«½×¶Î£º`backend/app/api/v1/knowledge.py` ¶ÁÈ¡ `UploadFile` ºóÖ±½ÓĞ´Èë MinIO£¬²»ÔÙÒÀÀµ±¾µØ³Ö¾Ã»¯Ä¿Â¼¡£
- ±àÅÅ½×¶Î£º`backend/app/services/knowledge_service.py` ¸ºÔğÉú³É `file_id` / `object_name`£¬´´½¨ `KnowledgeDocument` ¼ÇÂ¼£¬²¢°Ñ `object_name` ´«¸ø Celery ÈÎÎñ¡£
- Ë÷Òı½×¶Î£º`backend/app/tasks/knowledge_tasks.py` Ê¹ÓÃ `ObjectStorageService.download_to_temporary_path()` ½«¶ÔÏóÏÂÔØµ½ÏµÍ³ÁÙÊ±Ä¿Â¼£¬ÔÙ¸´ÓÃÏÖÓĞ `ParagraphIndexProcessor.extract()` ½âÎöÎÄ¼ş¡£
- ÇåÀí½×¶Î£ºÁÙÊ±ÏÂÔØÎÄ¼şÔÚÈÎÎñÄÚÁ¢¼´É¾³ı£»ÖªÊ¶¿âÎÄµµÉ¾³ıÊ±£¬»á¸ù¾İ `knowledge_base_id + file_id + name` ·´ÍÆ³ö¶ÔÏó key ²¢É¾³ı MinIO ÎÄ¼ş¡£
- Æô¶¯½×¶Î£º`backend/app/main.py` ÔÚÓ¦ÓÃÆô¶¯Ê±Ö´ĞĞ `ensure_bucket()`£¬±ÜÃâÊ×´ÎÉÏ´«Òò bucket ²»´æÔÚÊ§°Ü¡£

## 2026-06-23 ÖªÊ¶¿âÍêÕûÊı¾İÁ÷

### 1. Ó¦ÓÃÆô¶¯½×¶Î

- `backend/app/main.py`
- Æô¶¯Ê±Ö´ĞĞ `CREATE EXTENSION IF NOT EXISTS vector`£¬È·±£ PostgreSQL ¿ÉÓÃ pgvector¡£
- Æô¶¯Ê±Ö´ĞĞ `Base.metadata.create_all`£¬»á×Ô¶¯È·±£ÖªÊ¶¿âÏà¹Ø ORM ±í´æÔÚ¡£
- Æô¶¯Ê±×Ô¶¯È·±£ MinIO bucket ´æÔÚ£¬bucket ÃûÀ´×Ô `settings.minio_bucket`¡£

### 2. µ±Ç°ºËĞÄÊı¾İ±í

- `knowledge_bases`
  - ´æÖªÊ¶¿âÖ÷¼ÇÂ¼£º`id`¡¢`workspace_id`¡¢`name`¡¢`description`
  - ´æÖªÊ¶¿â°ó¶¨µÄ embedding Ñ¡Ôñ£º`embedding_provider`¡¢`embedding_model`
  - ´æ¼ìË÷/´¦ÀíÅäÖÃ£º`retrieval_config`¡¢`indexing_technique`¡¢`enabled`
- `knowledge_documents`
  - ´æÎÄµµÖ÷¼ÇÂ¼£º`id`¡¢`knowledge_base_id`¡¢`workspace_id`¡¢`name`
  - ´æÎÄµµÀ´Ô´£º`source_type`£¨`upload` / `manual`£©
  - ´æÉÏ´«¶ÔÏó±êÊ¶£º`file_id`
  - ´æË÷Òı×´Ì¬£º`status`¡¢`error_message`
  - ´æ½âÎöºóµÄÍêÕûÕıÎÄ£º`content`
  - ´æÍ³¼ÆÖµ£º`word_count`¡¢`token_count`
- `document_segments`
  - Ò»ĞĞ¶ÔÓ¦Ò»¸ö chunk
  - ´æ `document_id`¡¢`knowledge_base_id`¡¢`workspace_id`
  - ´æÇĞ·ÖºóµÄ `content`
  - ´æÏòÁ¿±íÖ÷¼üÓ³Éä `vector_id`
  - ´æ `token_count`¡¢`position`¡¢`enabled`
- `rag_vectors_{kb_id}`
  - Ã¿¸öÖªÊ¶¿âÒ»ÕÅ¶ÀÁ¢ÏòÁ¿±í
  - ×Ö¶Î°üº¬ `id`¡¢`collection`¡¢`embedding`¡¢`content`¡¢`metadata`
  - ÆäÖĞ `id` »á»ØÌîµ½ `document_segments.vector_id`
- `knowledge_queries`
  - Ä£ĞÍÒÑ¶¨Òå£¬µ«µ±Ç°¼ìË÷Ö÷Á÷³Ì»¹Ã»ÓĞÊµ¼ÊĞ´Èë²éÑ¯ÈÕÖ¾
- `knowledge_process_rules`
  - Ä£ĞÍÒÑ¶¨Òå£¬µ«µ±Ç°Ö÷Á÷³ÌÄ¬ÈÏÖ±½ÓÊ¹ÓÃ´úÂëÀïµÄ `DEFAULT_PROCESSING_RULE`

### 3. ĞÂ½¨ÖªÊ¶¿âÊ±×öÁËÊ²Ã´

Èë¿Ú£º`POST /api/v1/knowledge-bases`

´úÂëÁ´Â·£º
- `backend/app/api/v1/knowledge.py:create_knowledge_base()`
- `backend/app/services/knowledge_service.py:create_kb()`
- `backend/app/repositories/knowledge_repository.py:create_kb()`

¾ßÌåÂß¼­£º
- ½Ó¿Ú½ÓÊÕÃû³Æ¡¢ÃèÊö¡¢embedding provider/model¡¢indexing technique µÈ²ÎÊı¡£
- Service »áÏÈµ÷ÓÃ `ModelConfigService.resolve_config()`£¬´Ó `model_configs` ±íÀï½âÎöÕæÕıÆôÓÃµÄ embedding Ä£ĞÍÅäÖÃ¡£
- Èç¹ûÄÜ½âÎöµ½£¬¾Í°Ñ `knowledge_bases.embedding_provider` / `embedding_model` °ó¶¨Îª½âÎöºóµÄ provider/model¡£
- Èç¹û½âÎö²»µ½£¬¾Í»ØÍËµ½Ä¬ÈÏÖµ£º`openai` + `text-embedding-3-small`¡£
- È»ºó¹¹ÔìÒ»Ìõ `KnowledgeBase` ORM ¼ÇÂ¼£¬Éú³ÉĞÂµÄ `kb.id`¡£
- ×îÖÕÏò `knowledge_bases` Ö´ĞĞÒ»Ìõ `INSERT`¡£
- ÕâÒ»²½²»»áÁ¢¼´´´½¨ÏòÁ¿±í£»ÏòÁ¿±íÊÇÔÚÊ×´ÎË÷ÒıĞ´ÈëÊ±°´ÖªÊ¶¿â id ÀÁ´´½¨¡£

### 4. ÉÏ´«ÎÄ¼şÊ±×öÁËÊ²Ã´

Èë¿Ú£º`POST /api/v1/knowledge-bases/{kb_id}/documents/upload`

´úÂëÁ´Â·£º
- `backend/app/api/v1/knowledge.py:upload_document()`
- `backend/app/services/object_storage_service.py`
- `backend/app/services/knowledge_service.py:upload_document()`

¾ßÌåÂß¼­£º
- API ²ãÏÈĞ£ÑéÎÄ¼şÀ©Õ¹ÃûÊÇ·ñÔÚÖ§³ÖÁĞ±íÀï¡£
- Éú³É `file_id`£¬È»ºó¹¹Ôì MinIO object key£º`knowledge_uploads/{kb_id}/{file_id}_{filename}`¡£
- ÎÄ¼ş×Ö½ÚÁ÷»áÏÈÖ±½ÓÉÏ´«µ½ MinIO£¬²»ÔÙÂä±¾µØ´ÅÅÌ¡£
- ÉÏ´«³É¹¦ºó£¬Service ´´½¨Ò»Ìõ `knowledge_documents` ¼ÇÂ¼£º
  - `source_type='upload'`
  - `status='pending'`
  - `file_id=<±¾´ÎÉú³ÉµÄ file_id>`
  - `name=<Ô­Ê¼ÎÄ¼şÃû>`
- ÕâÀï»áÏò `knowledge_documents` Ö´ĞĞÒ»Ìõ `INSERT`¡£
- È»ºóÍ¶µİ Celery ÈÎÎñ `index_document_task`£¬°Ñ `knowledge_base_id`¡¢`document_id`¡¢`file_name`¡¢`file_id`¡¢`object_name` ´«¸ø Worker¡£

### 5. ÊÖ¶¯´´½¨ÎÄµµÊ±×öÁËÊ²Ã´

Èë¿Ú£º`POST /api/v1/knowledge-bases/{kb_id}/documents/manual`

´úÂëÁ´Â·£º
- `backend/app/api/v1/knowledge.py:create_manual_document()`
- `backend/app/services/knowledge_service.py:create_manual_document()`

¾ßÌåÂß¼­£º
- Ö±½Ó´´½¨Ò»Ìõ `knowledge_documents` ¼ÇÂ¼£º
  - `source_type='manual'`
  - `status='pending'`
  - `content=<ÓÃ»§ÊäÈëÕıÎÄ>`
  - `word_count` / `token_count` ÏÈ×ö´ÖÂÔ¹ÀËã
- Ïò `knowledge_documents` Ö´ĞĞÒ»Ìõ `INSERT`¡£
- È»ºó°Ñ `content` Ö±½Ó´«¸ø Celery ÈÎÎñ£¬²»¾­¹ı MinIO¡£

### 6. Òì²½Ë÷ÒıÊ±×öÁËÊ²Ã´

Èë¿Ú£º`backend/app/tasks/knowledge_tasks.py:index_document_task()`

¾ßÌåÂß¼­£º
- ÏÈ°Ñµ±Ç°ÎÄµµ×´Ì¬¸üĞÂÎª `processing`£º
  - ¶Ô `knowledge_documents` Ö´ĞĞ `UPDATE status='processing', error_message=''`
- ÔÙ¶ÁÒ»´Î `knowledge_bases`£¬ÄÃµ½¸ÃÖªÊ¶¿â°ó¶¨µÄ embedding provider/model¡£
- ÔÙ´Ó `model_configs` Àï½âÎöÊµ¼ÊÆôÓÃµÄ embedding ÔËĞĞÊ±ÅäÖÃ£º`base_url`¡¢`api_key`¡¢`is_full_url`¡£
- ¸ù¾İÄ£ĞÍÃûÍÆ¶ÏÄ¬ÈÏÎ¬¶È£º`bge -> 1024`£¬`large -> 3072`£¬ÆäËûÄ¬ÈÏ `1536`¡£
- ¹¹Ôì£º
  - `OpenAIEmbedding`
  - `PgVectorStore(collection_name=kb.id)`
  - `PgKeywordStore(collection_name=kb.id)`
  - `ParagraphIndexProcessor`
- Èç¹ûÊÇÉÏ´«ÎÄµµ£º
  - ÏÈ´Ó MinIO ÏÂÔØ `object_name` µ½ÏµÍ³ÁÙÊ±ÎÄ¼ş
  - ÔÙµ÷ÓÃ `index_processor.extract(temp_path)` ½âÎöÎÄ¼ş
  - ½âÎöÍêÁ¢¼´É¾³ı±¾µØÁÙÊ±ÎÄ¼ş
- Èç¹ûÊÇÊÖ¶¯ÎÄµµ£º
  - Ö±½Ó°ÑÕıÎÄ°ü×°³ÉÒ»¸ö `Document`
- È»ºóÖ´ĞĞ£º
  - `transform()`£º°´ `DEFAULT_PROCESSING_RULE` ÇĞ·Ö chunk
  - `load()`£ºĞ´ÏòÁ¿±íºÍ¹Ø¼ü´Ê±í

### 7. ÏòÁ¿ºÍÆ¬¶ÎÊÇÔõÃ´Èë¿âµÄ

ÔÚ `KnowledgeService._index_document()` / `knowledge_tasks.py` ÖĞ£¬Êı¾İ»á±»Ğ´ÈëÁ½²ã£º

1. ÏòÁ¿±í `rag_vectors_{kb_id}`
- `PgVectorStore._ensure_table()` »á¼ì²é±íÊÇ·ñ´æÔÚ¡¢Î¬¶ÈÊÇ·ñÆ¥Åä¡£
- Èç¹û±í²»´æÔÚ£¬»á´´½¨£º
  - `id`
  - `collection`
  - `embedding vector(n)`
  - `content`
  - `metadata`
- `add_texts()` »á¶ÔÃ¿¸ö chunk Ö´ĞĞ `INSERT ... ON CONFLICT DO UPDATE`¡£
- ²åÈëºóµÄÖ÷¼ü id »á·µ»Ø¸øÉÏ²ã£¬×÷Îª `vector_id`¡£

2. ÒµÎñ±í `document_segments`
- ¶ÔÃ¿¸ö chunk ´´½¨Ò»Ìõ `DocumentSegment` ¼ÇÂ¼£º
  - `id`
  - `knowledge_base_id`
  - `document_id`
  - `workspace_id`
  - `content`
  - `token_count`
  - `vector_id`
  - `position`
- Ò²¾ÍÊÇÃ¿¸ö chunk ÔÚÒµÎñ±íÀïÓĞÒ»Ìõ¼ÇÂ¼£¬ÔÚÏòÁ¿±íÀïÒ²ÓĞÒ»Ìõ¼ÇÂ¼£¬Á½±ßÍ¨¹ı `vector_id` ¶ÔÓ¦¡£
- ×îºóÔÙ°Ñ `knowledge_documents` ¸üĞÂÎª£º
  - `status='completed'`
  - `content=<ÍêÕûÕıÎÄ>`
  - `word_count`
  - `token_count`

### 8. ¼ìË÷Ê±×öÁËÊ²Ã´

Èë¿Ú£º`POST /api/v1/knowledge-bases/{kb_id}/retrieve`

´úÂëÁ´Â·£º
- `backend/app/api/v1/knowledge.py:retrieve()`
- `backend/app/services/knowledge_service.py:retrieve()`
- `backend/app/core/rag/retrieval/retrieval_service.py`

¾ßÌåÂß¼­£º
- ÏÈ¶Á `knowledge_bases`£¬ÄÃµ½µ±Ç°ÖªÊ¶¿â°ó¶¨µÄ embedding provider/model¡£
- ÔÙÍ¨¹ı `_get_embedding()` È¥ `model_configs` ½âÎöÊµ¼ÊÔËĞĞÊ±Ä£ĞÍÅäÖÃ£¬²¢°´ÍêÕûÅäÖÃ×ö»º´æ¡£
- ¹¹Ôì `RetrievalConfig`£º`search_method`¡¢`top_k`¡¢`score_threshold`¡£
- `RetrievalService` »áÏÈ¶Ô query Éú³É embedding¡£
- `PgVectorStore.search_by_vector()` »á²é `rag_vectors_{kb_id}`£¬°´ÏòÁ¿¾àÀëÅÅĞò¡£
- ·µ»Ø½á¹û»á×é×°³É API ÏìÓ¦£¬×Ö¶Î°üÀ¨£º
  - `content`
  - `score`
  - `document_name`
  - `metadata`
- µ±Ç°ÕâÌõÖ÷Á÷³Ì»¹Ã»ÓĞ°Ñ²éÑ¯Ğ´Èë `knowledge_queries` ±í¡£

### 9. É¾³ıÎÄµµÊ±×öÁËÊ²Ã´

Èë¿Ú£º`DELETE /api/v1/knowledge-bases/{kb_id}/documents/{doc_id}`

´úÂëÁ´Â·£º
- `backend/app/api/v1/knowledge.py:delete_document()`
- `backend/app/services/knowledge_service.py:delete_document()`
- `backend/app/repositories/knowledge_repository.py`

¾ßÌåÂß¼­£º
- ÏÈ²é³ö¸ÃÎÄµµÖ÷¼ÇÂ¼ `knowledge_documents`¡£
- ÔÙ²é¸ÃÎÄµµËùÓĞ `document_segments.vector_id`¡£
- Èç¹ûÓĞ `vector_id`£¬ÏÈµ÷ÓÃ `PgVectorStore.delete_by_ids()` ´Ó `rag_vectors_{kb_id}` É¾³ı¶ÔÓ¦ÏòÁ¿ĞĞ¡£
- ÔÙÏÔÊ½É¾³ı `document_segments` ÀïµÄ¸ÃÎÄµµÆ¬¶Î¼ÇÂ¼¡£
- ÔÙÉ¾³ı `knowledge_documents` Ö÷¼ÇÂ¼¡£
- Èç¹û¸ÃÎÄµµÊÇ `upload` ÇÒ´æÔÚ `file_id`£¬ÔÙ¸ù¾İ `knowledge_base_id + file_id + name` ·´ÍÆ³ö MinIO object key ²¢É¾³ı¶ÔÏóÎÄ¼ş¡£
- ÕâÑùÏÖÔÚÉ¾³ıÎÄµµ»áÍ¬Ê±ÇåÀí£º
  - ÎÄµµÖ÷¼ÇÂ¼
  - chunk ÒµÎñ¼ÇÂ¼
  - ÏòÁ¿±í¼ÇÂ¼
  - MinIO ÎÄ¼ş

### 10. É¾³ıÖªÊ¶¿âÊ±×öÁËÊ²Ã´

Èë¿Ú£º`DELETE /api/v1/knowledge-bases/{kb_id}`

¾ßÌåÂß¼­£º
- ÏÈÉ¾³ı `knowledge_bases` Ö÷¼ÇÂ¼¡£
- `knowledge_documents` / `document_segments` ÒÀÀµÍâ¼ü `ondelete='CASCADE'` ¸ú×ÅÉ¾³ı¡£
- Service ²ã¶îÍâµ÷ÓÃ `PgVectorStore.delete_collection()`£¬°Ñ `rag_vectors_{kb_id}` ±íÀï¸Ã collection µÄÏòÁ¿Êı¾İÇå¿Õ¡£
- µ±Ç°²»»áÖ÷¶¯É¾³ıÕû¸öÎïÀíÏòÁ¿±í½á¹¹£¬Ö»»áÉ¾³ı¸Ã collection ÏÂµÄÊı¾İĞĞ¡£

### 11. µ±Ç°»¹Ã»×ö»òÖ»×öÁËÒ»°ëµÄ²¿·Ö

- `knowledge_queries` ±íÒÑ½¨Ä££¬µ«¼ìË÷Á÷³ÌÔİÎ´Ğ´Èë²éÑ¯ÈÕÖ¾¡£
- `knowledge_process_rules` ±íÒÑ½¨Ä££¬µ«µ±Ç°Ä¬ÈÏÈÔÖ±½ÓÊ¹ÓÃ´úÂëÖĞµÄ `DEFAULT_PROCESSING_RULE`¡£
- µ±Ç°¼ìË÷½á¹ûÖ÷Á÷³ÌÒÔÏòÁ¿ + ¹Ø¼ü´ÊÕÙ»ØÎªÖ÷£¬Ã»ÓĞµ¥¶À½ÓÈëÖØÅÅÄ£ĞÍ¡£
- ÏòÁ¿Î¬¶ÈÄ¿Ç°°´Ä£ĞÍÃû¹æÔòÍÆ¶ÏÄ¬ÈÏÖµ£¬µ«½¨±í/Ğ´ÈëÊ±ÒÑ¾­Ôö¼ÓÁË°´ÕæÊµ embedding ³¤¶ÈĞ£ÑéµÄ±£»¤Âß¼­¡£

## 2026-06-23 ºóĞø´æ´¢¼Ü¹¹ĞèÇó

- µ±Ç°ÊµÏÖÖĞ£¬ÏòÁ¿Êı¾İ°´ÖªÊ¶¿â·ÖÉ¢ÔÚ `rag_vectors_{kb_id}`£¬¹Ø¼ü´ÊË÷ÒıÒ²°´ÖªÊ¶¿â¸ôÀë¡£
- ÒÑ¼ÇÂ¼ºóĞøÖØ¹¹ĞèÇó£ºÏòÁ¿´æ´¢Óë¹Ø¼ü´Ê´æ´¢¶¼ÒªÊÕÁ²³ÉÍ³Ò»×Ü±í£¬¶ø²»ÊÇ¼ÌĞø°´ÖªÊ¶¿â¶¯Ì¬½¨±í¡£
- ÖØ¹¹Ä¿±ê£º
  - ÏòÁ¿×Ü±íÖĞÏÔÊ½±£´æ `knowledge_base_id`¡¢`document_id`¡¢`segment_id`¡¢`workspace_id`¡¢`embedding_model`¡¢`embedding_dim` µÈ×Ö¶Î¡£
  - ¹Ø¼ü´Ê×Ü±íÖĞÏÔÊ½±£´æ `knowledge_base_id`¡¢`document_id`¡¢`segment_id`¡¢`workspace_id`¡¢`keyword/tsvector` µÈ×Ö¶Î¡£
  - ¼ìË÷Ê±Í¨¹ı `WHERE knowledge_base_id = :kb_id` »ò¸ü¸ß²ã¹ıÂËÌõ¼şÏŞ¶¨×÷ÓÃÓò¡£
- µ±Ç°°æ±¾±£ÁôÏÖ×´£¬Ô­ÒòÊÇÏÖÓĞÉÏ´«¡¢Ë÷Òı¡¢¼ìË÷¡¢É¾³ıÁ´Â·¸ÕÍê³ÉÁªµ÷£¬²»ÊÊºÏÔÚÕâÒ»ÂÖ¼ÌĞø×öµ×²ã´æ´¢ÖØ¹¹¡£

## 2026-06-23 çŸ¥è¯†åº“åŸºçº¿ç‰ˆæœ¬

- ç°é˜¶æ®µçŸ¥è¯†åº“èƒ½åŠ›ä»¥æœ¬æ¬¡ç‰ˆæœ¬ä½œä¸ºåç»­è¿­ä»£åŸºçº¿ã€‚
- åŸºçº¿èŒƒå›´åŒ…æ‹¬ï¼š
  - `knowledge_bases` / `knowledge_documents` / `document_segments` ä¸»é“¾è·¯å·²æ‰“é€š
  - ä¸Šä¼ æ–‡ä»¶å·²åˆ‡æ¢åˆ° MinIOï¼Œå¯¹è±¡è·¯å¾„è½åº“åˆ° `knowledge_documents.path`
  - è§£æä»»åŠ¡æ”¯æŒä» MinIO ä¸‹è½½ä¸´æ—¶æ–‡ä»¶åå†æŠ½å–ã€åˆ‡åˆ†ã€å‘é‡åŒ–
  - æ£€ç´¢é˜¶æ®µ embedding é…ç½®ç»Ÿä¸€ä» `model_configs` è§£æ
  - åˆ é™¤å•æ–‡æ¡£æ—¶ä¼šåŒæ­¥åˆ é™¤ `document_segments`ã€å¯¹åº”å‘é‡è®°å½•å’Œ MinIO å¯¹è±¡
  - åˆ é™¤æ•´ä¸ªçŸ¥è¯†åº“æ—¶ä¼šåŒæ­¥æ¸…ç†ç‰‡æ®µã€å‘é‡ã€å…³é”®è¯è¡¨ã€MinIO å¯¹è±¡ï¼Œå¹¶åˆ é™¤çŸ¥è¯†åº“ä¸»è®°å½•
- åç»­æ–°éœ€æ±‚é»˜è®¤åŸºäºè¿™å¥—é“¾è·¯ç»§ç»­æ”¶æ•›ï¼Œä¸å†å›åˆ°æœ¬åœ° `uploads/` æˆ–åˆ†å‰çš„ä¸´æ—¶å®ç°ã€‚
