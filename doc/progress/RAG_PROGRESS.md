# 千智 RAG 开发进度台账

更新时间：2026-08-17（Graph RAG 已完成真实 LLM 灰度、人工审核、真实检索验收和 5000 条高扇出合成规模门禁；总体质量仍需扩大跨知识库样本）
参考项目：Dify（GitHub）、RAGFlow（GitHub）
开发基线：Python 3.12 + FastAPI + SQLAlchemy 2 + PostgreSQL(PgVector) + Redis/Celery
         Next.js 15 + React + TypeScript + Zustand 5
对标策略：核心架构参考 Dify 分层解耦设计，文档理解参考 RAGFlow DeepDoc 管线

> 阅读规则：顶部模块总览和各 RP 条目的最新“增强能力”表代表当前状态；后续按日期保留的阶段记录只用于追溯。若旧表与顶部总览冲突，以当前代码和 [代码事实基线](../CODE_SYNC_BASELINE.md) 为准。

## 状态说明

| 状态 | 含义 |
| :--- | :--- |
| 已完成 | 已实现并可进入日常测试 |
| 部分完成 | 已有可用骨架或原型，还缺生产化能力 |
| 未完成 | 尚未开始 |
| 进行中 | 当前正在开发 |

---

## 一、模块总览

| 模块 | 优先级 | 状态 | Dify 对标 | RAGFlow 对标 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 知识库数据模型 | P0 | ✅ 已完成 | 90% | 85% |
| 2. 文档提取器 | P0 | ✅ 已完成 | 90% | 75% |
| 3. 文本切分器 | P0 | ✅ 已完成 | 70% | 60% |
| 4. 嵌入模型集成 | P0 | ✅ 已完成 | 75% | 70% |
| 5. 向量存储（PgVector） | P0 | ✅ 已完成 | 80% | 75% |
| 6. 关键词检索（PG 全文） | P0 | ✅ 已完成 | 75% | 70% |
| 7. 索引构建管线 | P0 | ✅ 已完成 | 85% | 80% |
| 8. 检索服务 | P0 | ✅ 已完成 | 90% | 75% |
| 9. 数据后处理（重排/过滤） | P1 | ✅ 已完成 | 90% | 80% |
| 10. 知识库管理 API | P0 | ✅ 已完成 | 95% | 85% |
| 11. 知识库检索节点 | P0 | ✅ 已完成 | 70% | 60% |
| 12. 前端知识库管理 | P1 | ✅ 已完成 | 75% | 70% |
| 13. 前端检索测试界面 | P1 | ✅ 已完成 | 65% | 70% |
| 14. 异步索引任务 | P1 | ✅ 已完成 | 70% | 65% |
| 15. 多模态支持 | P2 | ✅ 已完成 | 60% | 55% |
| 16. 重排模型集成 | P2 | ✅ 已完成 | 80% | 75% |
| 17. 原始文件预览/下载 | P0 | ✅ 已完成 | 85% | 80% |
| 18. 分词器增强 | P0 | ✅ 已完成 | 80% | 75% |
| 19. 查询解析/扩展 | P0 | ✅ 已完成 | 75% | 70% |
| 20. 索引管线增强 | P0 | ✅ 已完成 | 85% | 80% |
| 21. QA 索引处理器 | P1 | ✅ 已完成 | 85% | 80% |
| 22. 父子文档索引 | P1 | ✅ 已完成 | 85% | 80% |
| 23. 多知识库检索 | P2 | ✅ 已完成 | 80% | 70% |
| 24. NLP 工具模块 | P1 | ✅ 已完成 | 75% | 70% |
| 25. 查询日志记录 | P1 | ✅ 已完成 | 85% | 80% |
| 26. 处理规则配置 | P1 | ✅ 已完成 | 75% | 65% |
| 27. Embedding 缓存 | P1 | ✅ 已完成 | 80% | 75% |
| 28. 元数据过滤 | P1 | ✅ 已完成 | 80% | 75% |
| 29. 知识库统计 API | P1 | ✅ 已完成 | 85% | 80% |
| 30. 统一向量总表 | P1 | ✅ 已完成 | 85% | 80% |
| 31. 统一关键词总表 | P1 | ✅ 已完成 | 85% | 80% |
| 32. 命中结果关联存储 | P1 | ✅ 已完成 | 80% | 75% |
| 33. 分段效果预览 API | P1 | ✅ 已完成 | 80% | 75% |
| 34. 查询日志列表 API | P1 | ✅ 已完成 | 85% | 80% |
| 35. 检索结果格式化 | P2 | ✅ 已完成 | 85% | 80% |
| 36. 多解析器路由 | P2 | ✅ 已完成 | 80% | 75% |
| 37. 模型重排增强 | P2 | ✅ 已完成 | 85% | 80% |
| 38. RAPTOR 递归摘要 | P2 | ✅ 已完成 | 80% | 75% |
| 47. 文档解析增强 | P1 | ✅ 已完成 | 75% | 85% |
| 48. Graph RAG P0/P1/P2 图谱增强 | P0/P1/P2 | 🟡 部分完成 | 默认检索、Agent 上下文、权限锚点、独立图结果/节点/token/超时门禁、版本治理、灰度抽取、人工审核和消歧反馈已接入 | 常规 5 条样本混合引用/关系/关键词均为 1.0；低 Top-K 难例 Recall 0.5→1.0，合成 5000 条事实门禁已通过，仍需跨知识库与生产规模复现 |

---

### 2026-08-11 Graph RAG 灰度抽取、权限锚点与真实评测入口

- 知识库和文档新增 `graph_extraction_config`：默认关闭，知识库总开关、默认文档策略和文档覆盖共同决定是否调用 LLM，并限制模型、输入/输出 token、候选数和每次分段数。
- LLM 输出先进入 `graph_extraction_candidates`，保存原始候选、来源、证据、置信度和抽取器版本；不自动落图。人工接受/拒绝时再次校验当前工作区、知识库、启用文档/分段和证据，可覆盖规范名，冲突事实并存。
- PgVector 锚点由统一检索服务在权限过滤后产生；图服务对外部 segment ID 再与当前工作区、知识库、启用文档/分段求交。跳数、节点数、查询超时、上下文 token 和降级门禁继续生效。
- 实库已执行经过 0047（当前为并行的集成执行审计迁移 0049），候选表 23/23 列有注释。单文档本机 Ollama 非 mock 抽取生成 6 个待审候选、消耗 1867 token、成本 0、失败 1 个分段；人工接受后 6/6 事实来源和证据闭环。
- 5 条真实人工样本已采集纯向量冷/热态和混合响应：Recall@K 均为 1.0；混合引用覆盖率、关系事实/三元组和答案关键词准确率均为 1.0，图查询 P95 23.20 ms、端到端 P95 4846.09 ms、平均 1281.2 token、成本 0。小样本未证明召回提升，也未触发专用图存储评估。
- 图抽取新增默认 0、上限 2 的 JSON 修复预算和按历史运行 ID 重放失败分段的 API；本地保守语法修复优先于额外 LLM 调用。真实失败分段最终以 1 次调用、346 token 生成 3 个待审候选，自动落图为 0。
- 候选新增作用域内只读实体建议：规范等价可标记安全，已有别名和语义近似仍要求人工确认。新增 knowledge.edit + CSRF 反馈端点，记录相关/不相关/不确定标签并回显，反馈不修改别名或事实。
- 修复图结果复用向量 top_k 的截断问题，新增独立 `graphMaxResults` 并贯通 Agent、日志和评测。真实低 Top-K 难例中纯向量 Recall 0.5、混合 1.0，关系/引用均为 1.0，图 P95 27.44 ms；专项回归 67 passed，Agent 策略 13 passed。
- 四个参考仓库已完成许可证、版本、供应链和 `pip-audit` 审计，均保持研究快照、未进入生产依赖；详见 [Graph RAG 参考项目合规审计](../reference/GRAPH_RAG_REFERENCE_PROJECTS_COMPLIANCE.md)。
## 二、后端模块

### 2026-07-15 工作区上下文与 Celery 索引隔离补充

- `backend/app/tasks/knowledge_tasks.py` 的单文档和批量索引任务均显式传递 `workspace_id`。
- 索引任务内查询 KnowledgeBase、KnowledgeDocument、KnowledgeProcessRule、DocumentSegment 和 Embedding ModelConfig 时均按 `workspace_id` 过滤，避免后台任务跨工作区读写知识库数据。
- 该项只更新多用户隔离账面，不改变父子分段、检索召回、重排和 DeepDoc 对标百分比；这些仍需单独用 RAG 质量集验证。
- 后续仍需补 RAG 侧 IDOR 自动化测试：A 工作区不能触发、读取、删除或回放 B 工作区文档、分段、查询日志和索引任务结果。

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

---

### RP-47：文档解析增强 ✅ 已完成

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| OCR 引擎（PaddleOCR） | ✅ 已完成 | `deepdoc/vision/ocr.py` | 中英文文字识别 |
| 版面分析器（增强版） | ✅ 已完成 | `deepdoc/vision/layout_recognizer.py` | 文本/标题/表格/图片识别 + 列感知排序 + 章节标题检测 |
| 表格结构识别 | ✅ 已完成 | `deepdoc/vision/table_structure_recognizer.py` | 表格提取+HTML 输出 |
| 深度 PDF 提取器 | ✅ 已完成 | `deepdoc/parser/pdf_parser.py` | OCR+版面+表格整合 |
| 表格/文本内容区分 | ✅ 已完成 | 内容类型标签 | 前端渲染表格/文本 |
| content_type 字段 | ✅ 已完成 | — | 数据库+Schema+前端 |
| 提取策略配置 | ✅ 已完成 | — | auto/native/ocr/layout 策略 |
| ExtractProcessor 增强 | ✅ 已完成 | — | 支持深度提取模式 |
| API 提取策略参数 | ✅ 已完成 | — | 上传接口接收策略表单 |
| Celery 任务策略传递 | ✅ 已完成 | — | 异步索引传递配置 |
| 前端上传策略对话框 | ✅ 已完成 | — | PDF 上传时弹出策略选择 |

**已实现文件**：
- `backend/app/core/rag/extractor/ocr_engine.py`（OcrEngine, OcrResult）
- `backend/app/core/rag/extractor/layout_analyzer.py`（LayoutAnalyzer, LayoutBlock, LayoutType）
- `backend/app/core/rag/extractor/table_recognizer.py`（TableRecognizer, TableData, TableCell）
- `backend/app/core/rag/extractor/deep_pdf_extractor.py`（DeepPdfExtractor）
- `backend/app/core/rag/extractor/extract_processor.py`（增强版 extract 方法）
- `backend/app/schemas/knowledge.py`（ExtractionStrategy, ExtractionConfig）
- `backend/app/api/v1/knowledge.py`（上传接口接收策略参数）
- `backend/app/services/knowledge_service.py`（服务层传递配置）
- `backend/app/tasks/knowledge_tasks.py`（Celery 任务使用配置）
- `backend/app/models/knowledge.py`（content_type 字段）
- `backend/sql/init.sql`（content_type 列+迁移脚本）
- `apps/web/app/knowledge/[id]/page.tsx`（前端策略对话框+表格渲染）
- `apps/web/app/knowledge/[id]/page.css`（表格/文本样式）

**表格/文本内容区分能力**：

类似 RAGFlow 的内容类型区分，表格内容以 HTML 格式存储并渲染：

```
┌─────────────────────────────────────────────┐
│ 段落 #1                          Text       │ ← 普通文本
│ 这是普通文本内容，会被嵌入和检索...           │
─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ 段落 #2                          Table      │ ← 表格内容
│ ┌──────────┬──────────────────┐             │
│ │ 时间     │ 事件             │             │
│ ├──────────┼──────────────────             │
│ │ 1894年   │ 兴中会成立       │             │
│ │ 1898年   │ 百日维新         │             │
│ └──────────┴──────────────────┘             │
└─────────────────────────────────────────────┘
```

**实现原理**：
1. **后端**：表格以 `<table>...</table>` HTML 格式输出
2. **索引**：自动检测内容是否以 `<table` 开头，设置 `content_type` 字段
3. **数据库**：`document_segments.content_type` 字段区分 text/table
4. **前端**：根据 content_type 渲染：文本用 `<pre>`，表格用 `dangerouslySetInnerHTML`

**对比 RAGFlow**：

| 能力 | RAGFlow | 千智 |
| :--- | :--- | :--- |
| 表格检测 | LayoutRecognizer + TableStructureRecognizer | fitz.find_tables() |
| 表格输出 | HTML | HTML |
| 内容类型标记 | layout_type 字段 | content_type 字段 |
| 前端渲染 | 独立 Text/Table 切换按钮 | 类型标签+自动渲染 |
| 表格样式 | 专用表格样式 | 专用表格样式 |

**OCR 引擎能力**：

```python
from app.core.rag.extractor.ocr_engine import get_ocr_engine

ocr = get_ocr_engine(lang="ch")
# 图片识别
results = ocr.recognize_image("scanned_page.png")
# PDF 页面识别
results = ocr.recognize_pdf_page("document.pdf", page_num=0, dpi=200)
# 纯文本提取
text = ocr.extract_text("image.jpg", min_confidence=0.5)
```

**版面分析能力（增强版，参考 RAGFlow LayoutRecognizer）**：

```python
from app.core.rag.extractor.layout_analyzer import LayoutAnalyzer, LayoutType, LayoutBlock

# 方式一：规则模式（推荐，无需额外依赖）
analyzer = LayoutAnalyzer(use_model=False)
# 结合 OCR 进行版面分析（推荐入口）
blocks = analyzer.analyze_page_with_ocr(ocr_results, page_height=1000, page_width=800, page_num=0)
# 过滤页眉页脚
clean_blocks = analyzer.filter_garbage(blocks)
# 合并相邻块
merged_blocks = analyzer.merge_blocks(blocks)
# 列感知排序
sorted_blocks = analyzer.sort_by_reading_order(blocks, page_width=800)
# 图注/表注关联
blocks = analyzer.associate_captions(blocks)
# 重叠清理
clean_blocks = analyzer.cleanup_layouts(blocks)

# 方式二：从原生文本推断版面类型
blocks = analyzer.infer_layout_from_native_text(lines=["第一章 总则", "这是正文内容..."], page_num=0)

# 方式三：兼容旧接口的 PDF 页面分析
blocks = analyzer.analyze_pdf_with_ocr("document.pdf", page_num=0)
```

**表格识别能力**：

```python
from app.core.rag.extractor.table_recognizer import TableRecognizer

recognizer = TableRecognizer()
# PDF 原生表格提取
tables = recognizer.extract_table_from_pdf("report.pdf", page_num=0)
for table in tables:
    html = table.to_html()       # HTML 输出
    md = table.to_markdown()     # Markdown 输出
    text = table.to_plain_text() # 纯文本输出
```

**深度 PDF 提取器**：

```python
from app.core.rag.extractor import DeepPdfExtractor

# 自动策略（检测 PDF 类型自动选择）
extractor = DeepPdfExtractor("document.pdf", strategy="auto")
docs = extractor.extract()

# 强制 OCR 策略
extractor = DeepPdfExtractor("scanned.pdf", strategy="ocr", ocr_lang="ch")
docs = extractor.extract()

# 版面感知策略
extractor = DeepPdfExtractor("report.pdf", strategy="layout", use_table=True)
docs = extractor.extract()
```

**提取策略说明**：

| 策略 | 说明 | 适用场景 |
| :--- | :--- | :--- |
| `auto` | 自动检测 PDF 类型，选择最佳提取方式 | 通用场景 |
| `native` | 仅使用 PyMuPDF 原生文本提取 | 文字型 PDF |
| `ocr` | 使用 PaddleOCR 识别文字 | 扫描件/图片型 PDF |
| `layout` | 结合版面分析+表格识别 | 复杂排版文档 |

**依赖说明**：

```toml
# 核心依赖（已安装）
pdfplumber>=0.10.0  # 表格提取

# OCR & 版面分析（可选，按需安装）
paddlepaddle>=2.5.0       # CPU 版本
paddlepaddle-gpu>=2.5.0   # GPU 版本
paddleocr>=2.7.0          # OCR 引擎
layoutparser>=0.3.0       # 版面分析
opencv-python>=4.8.0      # 图像处理
Pillow>=10.0.0            # 图片处理
```

**对标 RAGFlow**：

| 能力 | RAGFlow DeepDOC | 千智 MVP |
| :--- | :--- | :--- |
| OCR 引擎 | PaddleOCR + 自研优化 | PaddleOCR（封装） |
| 版面分析 | 自研 LayoutRecognizer（ONNX/YOLOv10） | 增强版规则模式 + LayoutParser（可选） |
| 表格识别 | TableStructureRecognizer + HTML 构建 | pdfplumber + OCR 表格 |
| PDF 解析 | 完整管线（OCR+版面+表格+旋转校正） | 增强版（OCR+增强版面+表格+章节检测+列排序） |
| 模型下载 | HuggingFace 自动下载 | 本地模型（需手动安装） |
| 表格旋转校正 | 支持 | 不支持 |
| 公式识别 | 支持 | 不支持 |
| 列感知阅读顺序 | 支持（KMeans 聚类） | 支持（分布检测） |
| 章节标题检测 | 支持（proj_match 正则） | 支持（CHAPTER_PATTERNS 正则） |
| 图注/表注关联 | 支持 | 支持 |
| 布局重叠清理 | 支持（layouts_cleanup） | 支持（cleanup_layouts） |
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
| 多知识库检索 | ✅ 已完成 | 并行多库检索 | Agentic 路由仍待增强 |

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
- `reranking_model`: 已支持 Cohere/Jina/BGE/OpenAI 兼容重排端点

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
| 加权重排 | ✅ 已完成 | P2 | `WeightedReranker` |
| 模型重排 | ✅ 已完成 | P2 | `ModelReranker`，依赖可用的外部模型配置 |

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
| 命中结果关联 | 支持 | 已实现 |
| 查询统计面板 | 支持 | 已实现 |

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

### RP-28：查询统计面板 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 总查询次数统计 | ✅ 已完成 | 查询统计面板 | 按知识库统计 |
| 平均命中数 | ✅ 已完成 | 命中统计 | avg(hit_results) |
| 热门查询 TOP 10 | ✅ 已完成 | 热门查询 | 按查询内容分组 |
| 来源分布统计 | ✅ 已完成 | 来源分析 | api/test/workflow |
| 查询统计 API | ✅ 已完成 | `GET /{kb_id}/queries/statistics` | 统计面板接口 |

**已实现文件**：
- `backend/app/repositories/knowledge_repository.py`（`get_query_statistics` 方法）
- `backend/app/services/knowledge_service.py`（`get_query_statistics` 方法）
- `backend/app/api/v1/knowledge.py`（`GET /{kb_id}/queries/statistics`）
- `backend/app/schemas/knowledge.py`（`QueryStatisticsResponse`）

**API 响应**：
```json
{
  "total_queries": 150,
  "avg_hit_count": 3.2,
  "queries_by_source": {
    "test": 100,
    "api": 30,
    "workflow": 20
  },
  "top_queries": [
    {"query": "如何退款", "count": 25},
    {"query": "发货时间", "count": 18}
  ]
}
```

---

### RP-29：重排器工厂 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| BaseReranker 抽象基类 | ✅ 已完成 | `core/rag/rerank/rerank_base.py` | 重排器接口定义 |
| RerankFactory | ✅ 已完成 | `core/rag/rerank/rerank_factory.py` | 工厂模式创建 |
| RerankMode 枚举 | ✅ 已完成 | `core/rag/rerank/rerank_type.py` | 模式枚举 |
| WeightedReranker 实现 | ✅ 已完成 | `core/rag/rerank/weight_rerank.py` | 向量+关键词加权 |
| ModelReranker 实现 | ✅ 已完成 | `core/rag/rerank/rerank_model.py` | 外部 API 重排 |
| 统一重排接口 | ✅ 已完成 | `RerankFactory.rerank()` | 统一调用入口 |

**已实现文件**：
- `backend/app/core/rag/rerank/base.py`（BaseReranker）
- `backend/app/core/rag/rerank/factory.py`（RerankFactory, RerankMode）
- `backend/app/core/rag/rerank/weighted_rerank.py`（WeightedReranker）
- `backend/app/core/rag/rerank/rerank_model.py`（ModelReranker）
- `backend/app/core/rag/rerank/__init__.py`（模块导出）

**使用示例**：
```python
from app.core.rag.rerank.factory import RerankFactory, RerankMode

# 加权重排
docs = await RerankFactory.rerank(
    mode=RerankMode.WEIGHTED_SCORE,
    query="如何退款",
    documents=retrieved_docs,
    top_k=5,
    vector_weight=0.7,
    keyword_weight=0.3,
)

# 模型重排
docs = await RerankFactory.rerank(
    mode=RerankMode.RERANKING_MODEL,
    query="如何退款",
    documents=retrieved_docs,
    top_k=5,
    base_url="https://api.cohere.com/v1",
    api_key="xxx",
    model="rerank-multilingual-v3.0",
)
```

---

### RP-30：数据后处理管道 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| DataPostProcessor | ✅ 已完成 | `core/rag/data_post_processor/data_post_processor.py` | 统一后处理管道 |
| 文档去重 | ✅ 已完成 | `_deduplicate_documents()` | doc_id 优先 + 内容兜底 |
| 重排集成 | ✅ 已完成 | `invoke()` | 工厂模式集成 |
| 分数过滤 | ✅ 已完成 | ScoreFilter | 阈值过滤 |
| Top-K 截断 | ✅ 已完成 | ScoreFilter | 数量截断 |
| 结果重排序 | ✅ 已完成 | `reorder()` | 按来源打散 |

**已实现文件**：
- `backend/app/core/rag/data_post_processor/data_post_processor.py`（DataPostProcessor）
- `backend/app/core/rag/data_post_processor/__init__.py`（模块导出）

**处理流程**：
```
检索结果 → 文档去重 → 重排（加权/模型） → 分数过滤 → Top-K 截断 → 结果重排序 → 最终结果
```

**使用示例**：
```python
from app.core.rag.data_post_processor import DataPostProcessor

processor = DataPostProcessor(
    reranking_mode="weighted_score",
    reranking_enabled=True,
    vector_weight=0.7,
    keyword_weight=0.3,
    reorder_enabled=True,
)

results = await processor.process(
    query="如何退款",
    documents=retrieved_docs,
    top_k=5,
    score_threshold=0.5,
    threshold_enabled=True,
)
```

---

### RP-31：文档去重增强 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| doc_id 去重 | ✅ 已完成 | `_deduplicate_documents()` | 优先使用 doc_id |
| 分数比较 | ✅ 已完成 | 保留最高分 | 相同 doc_id 保留最高分 |
| 内容去重 | ✅ 已完成 | 内容 hash 兜底 | 无 doc_id 时使用 |
| O(n) 复杂度 | ✅ 已完成 | 字典 + 顺序 | 高效去重 |
| 检索服务集成 | ✅ 已完成 | RetrievalService | 混合检索去重 |

**已实现文件**：
- `backend/app/core/rag/retrieval/retrieval_service.py`（`_deduplicate_documents`）
- `backend/app/core/rag/data_post_processor/data_post_processor.py`（`_deduplicate_documents`）

**去重策略**：
```
1. 有 doc_id → 按 doc_id 去重，保留分数最高的
2. 无 doc_id → 按内容 hash 去重，保留首次出现的
3. 保持首次出现的顺序
```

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

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| 召回测试独立页面 | ✅ 已完成 | RAGFlow 召回测试页 | /knowledge/[id]/hit-testing |
| 查询输入框 | ✅ 已完成 | RAGFlow 测试框 | 大文本输入区+字符计数 |
| 检索参数配置 | ✅ 已完成 | 检索方法/Top-K/阈值 | 混合/语义/全文/关键词 |
| **测试设置面板** | ✅ 已完成 | RAGFlow 测试设置 | 相似度阈值/向量权重/Rerank |
| **相似度阈值** | ✅ 已完成 | RAGFlow Similarity Slider | 0-1 滑块+开关启用 |
| **向量相似度权重** | ✅ 已完成 | RAGFlow Weight Slider | vector/full-text 权重联动 |
| **Rerank 模型配置** | ✅ 已完成 | RAGFlow Rerank 配置 | 开关+重排模式+模型名称 |
| 测试结果展示 | ✅ 已完成 | RAGFlow 结果面板 | 段落列表+来源文档+相似度 |
| 查询历史记录 | ✅ 已完成 | RAGFlow 记录表格 | 查询内容/数据源/时间 |
| 结果数量显示 | ✅ 已完成 | 标题显示数量 | N 个召回段落 |
| 引用来源信息 | ✅ 已完成 | 引用来源展示 | 页码/位置/相关度 |
| URL 参数回显 | ✅ 已完成 | 点击记录回显 | ?q=参数填充查询 |
| **分块详情模态框** | ✅ 已完成 | RAGFlow 段落详情 | 完整内容+关键词+页码 |

**已实现文件**：
- `apps/web/app/knowledge/[id]/hit-testing/page.tsx` - 召回测试页面
- `apps/web/app/knowledge/[id]/hit-testing/page.css` - 召回测试样式
- `apps/web/app/api/knowledge/[id]/retrieve/route.ts` - 检索 API
- `apps/web/app/api/knowledge/[id]/queries/route.ts` - 查询记录 API

**页面布局**（RAGFlow 风格）：

```
┌─────────────────────────────────────────────────────────────────┐
│  顶部栏: 返回 | 知识库名称 | 召回测试                           │
├──────────────┬──────────────────────────────────────────────────┤
│ 左侧导航     │  测试设置              │  测试结果                │
│ 文档         │  ┌──────────────────┐  │  共 3 条                 │
│ ●召回测试    │  │ 相似度阈值 [开关] │  │                          │
│ 设置         │  │ 向量相似度权重    │  │  ┌──────────────────── │
│              │  │   vector 0.70    │  │  │ 98.50 Hybrid Sim   │ │
│              │  │   full-text 0.30 │  │  │ 段落内容...         │ │
│              │  │ Rerank 模型 [开关]│  │  │ 📄 文档名称         │ │
│              │  │   重排模式: 加权  │  │  └────────────────────┘ │
│              │  │   模型名称: ___  │  │                          │
│              │  │ Top K: 5         │  │  ┌──────────────────── │
│              │  └──────────────────┘  │  │ 95.20 Hybrid Sim   │ │
│              │                        │  │ 段落内容...         │ │
│              │  ┌──────────────────┐  │  │ 📄 文档名称         │ │
│              │  │ 查询文本输入区    │  │  └────────────────────┘ │
│              │  │ [测试] 按钮       │  │                          │
│              │  ──────────────────┘  │                          │
│              │                        │                          │
│              │  记录                  │                          │
│              │  查询内容|数据源|时间  │                          │
└──────────────┴──────────────────────────────────────────────────┘
```

**RAGFlow 对标**：

| 功能 | RAGFlow | 千智 MVP |
| :--- | :--- | :--- |
| 召回测试页面 | 独立页面 | ✅ 独立页面 |
| 查询输入 | 大文本框 | ✅ 已实现 |
| 检索配置 | 完整配置 | ✅ 检索方法/Top-K/阈值 |
| 测试设置 | 相似度/权重/Rerank | ✅ 已实现 |
| 结果展示 | 卡片式结果 | ✅ 卡片式结果 |
| 查询记录 | 表格展示 | ✅ 表格展示 |
| 命中高亮 | 支持 | P2 |

---

### RP-44：前端查询统计面板 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 统计概览卡片 | ✅ 已完成 | 查询统计面板 | 总查询/平均命中/数据源数 |
| 热门查询 TOP 10 | ✅ 已完成 | 热门查询 | 排名+点击回显 |
| 来源分布图表 | ✅ 已完成 | 来源分析 | 进度条+百分比 |
| 查询记录列表 | ✅ 已完成 | 查询日志 | 分页+重新查询 |
| 统计页签切换 | ✅ 已完成 | Tab 切换 | 统计/记录互切 |

**已实现文件**：
- `apps/web/app/knowledge/[id]/statistics/page.tsx` - 查询统计页面
- `apps/web/app/knowledge/[id]/statistics/page.css` - 统计页样式
- `apps/web/app/api/v1/knowledge-bases/[id]/queries/statistics/route.ts` - 统计 API

---

### RP-45：前端多知识库检索 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| 知识库选择 | ✅ 已完成 | 多数据集选择 | 多选+全选/计数 |
| 并行检索 | ✅ 已完成 | 并发检索 | 同时检索多个知识库 |
| 结果去重 | ✅ 已完成 | 结果去重 | 按知识库+文档ID |
| 来源打散 | ✅ 已完成 | 结果重排 | 按知识库轮询 |
| 知识库标签 | ✅ 已完成 | 来源标识 | 彩色标签显示来源 |
| 分块详情模态 | ✅ 已完成 | 详情展示 | 点击查看详情 |

**已实现文件**：
- `apps/web/app/knowledge/multi-retrieval/page.tsx` - 多知识库检索页面
- `apps/web/app/knowledge/multi-retrieval/page.css` - 多库检索样式

---

### RP-46：前端知识库增强 ✅ 已完成

| 子功能 | 状态 | 说明 |
| :--- | :--- | :--- |
| 查询统计入口 | ✅ 已完成 | 侧边栏新增「查询统计」 |
| 检索配置展示 | ✅ 已完成 | 设置页显示检索方法/Top-K/阈值/重排模式 |
| 召回测试引用信息 | ✅ 已完成 | 分块详情显示页码/位置/相关度 |
| URL 参数回显 | ✅ 已完成 | 统计页点击记录跳转到召回测试并填充查询 |

---

### RP-35：分词器增强 ✅ 已完成

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| RagTokenizer | ✅ 已完成 | RagTokenizer | 中英文混合分词 |
| jieba 集成 | ✅ 已完成 | jieba | 中文分词引擎 |
| 停用词过滤 | ✅ 已完成 | 停用词表 | 中英文停用词 |
| 词权重计算 | ✅ 已完成 | TermWeight | TF-IDF 权重 |
| 实体提取 | ✅ 已完成 | 基础实体提取 | 邮箱/URL/数字 |
| 自定义词典 | ✅ 已完成 | 自定义词典 | 支持加载用户词典 |

**已实现文件**：
- `backend/app/core/rag/nlp/tokenizer.py`（RagTokenizer, TokenWeight）
- `backend/app/core/rag/nlp/__init__.py`（模块导出）

**使用示例**：
```python
from app.core.rag.nlp import RagTokenizer

tokenizer = RagTokenizer(use_jieba=True)

# 分词
tokens = tokenizer.tokenize("如何申请退款？")

# 提取关键词
keywords = tokenizer.extract_keywords("如何申请退款？退款流程是什么？", top_k=10)

# 完整分词结果
result = tokenizer.tokenize_with_weights("如何申请退款？联系电话：13800138000")
```

---

### RP-36：查询解析/扩展 ✅ 已完成

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| QueryParser | ✅ 已完成 | QueryParser | 查询解析器 |
| 同义词扩展 | ✅ 已完成 | 同义词词典 | 中文/英文同义词 |
| 语言检测 | ✅ 已完成 | 语言识别 | 自动检测中英文 |
| 搜索词构建 | ✅ 已完成 | 搜索查询构建 | 多模式支持 |

**已实现文件**：
- `backend/app/core/rag/nlp/query_parser.py`（QueryParser, ParsedQuery）
- `backend/app/core/rag/nlp/__init__.py`（模块导出）

**使用示例**：
```python
from app.core.rag.nlp import QueryParser

parser = QueryParser()
parsed = parser.parse("如何申请退款？")

# 构建搜索查询
search_query = parser.build_search_query(parsed, mode="hybrid")
# -> {"semantic_query": "如何申请退款？", "keyword_query": "退款 退货 退钱 ..."}
```

---

### RP-37：索引管线增强 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| IndexState 状态机 | ✅ 已完成 | IndexProcessor | 索引状态管理 |
| 进度回调 | ✅ 已完成 | 进度回调 | 实时更新索引进度 |
| 错误重试 | ✅ 已完成 | 重试机制 | 指数退避重试 |
| 取消操作 | ✅ 已完成 | 取消任务 | 支持取消索引 |
| IndexPipeline | ✅ 已完成 | IndexProcessor | 完整索引管线 |
| IndexResult | ✅ 已完成 | 索引结果 | 结构化返回结果 |

**已实现文件**：
- `backend/app/core/rag/index_processor/pipeline.py`（IndexPipeline, IndexState, IndexResult, RetryConfig）
- `backend/app/core/rag/index_processor/__init__.py`（模块导出更新）

**状态流转**：
```
PENDING → EXTRACTING → TRANSFORMING → EMBEDDING → LOADING → COMPLETED
                                          ↓
                                        FAILED
```

---

### RP-38：QA 索引处理器 ✅ 已完成

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| QAIndexProcessor | ✅ 已完成 | qa.py | 问答对索引 |
| CSV 导入 | ✅ 已完成 | CSV 解析 | 支持 CSV 格式 |
| Excel 导入 | ✅ 已完成 | Excel 解析 | 支持 xlsx/xls |
| 问题变体 | ✅ 已完成 | 变体扩展 | 支持多问法 |
| 答案格式化 | ✅ 已完成 | 答案返回 | Q&A 格式化输出 |

**已实现文件**：
- `backend/app/core/rag/index_processor/qa_processor.py`（QAIndexProcessor）
- `backend/app/core/rag/index_processor/__init__.py`（模块导出更新）

**CSV 格式要求**：
```csv
question,answer,variants
如何退款,登录账号后点击订单...,退货,退钱,退款申请
发货时间是多久,通常 3-5 个工作日...,配送时间,物流时间
```

---

### RP-39：父子文档索引 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| ParentChildIndexProcessor | ✅ 已完成 | ParentChildIndexProcessor | 双层索引 |
| 父块切分 | ✅ 已完成 | 大段切分 | 保留完整上下文 |
| 子块切分 | ✅ 已完成 | 小段切分 | 提高检索精度 |
| 父子关联 | ✅ 已完成 | parent_id | 通过 ID 关联 |
| 上下文检索 | ✅ 已完成 | 检索返回父块 | 命中子块返回父块 |

**已实现文件**：
- `backend/app/core/rag/index_processor/parent_child_processor.py`（ParentChildIndexProcessor, ParentChildConfig）
- `backend/app/core/rag/index_processor/__init__.py`（模块导出更新）

**索引策略**：
```
文档 → 父块（2000 tokens） → 子块（400 tokens）
检索时：查询匹配子块 → 返回对应父块（含完整上下文）
```

---

### RP-40：多知识库检索 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| MultiKBRetrievalService | ✅ 已完成 | multi_dataset | 多知识库检索 |
| 并行检索 | ✅ 已完成 | 并发检索 | 并行检索各知识库 |
| 全局去重 | ✅ 已完成 | 结果去重 | 跨知识库去重 |
| 来源打散 | ✅ 已完成 | 结果重排 | 按来源轮询 |
| 智能路由 | ✅ 已完成 | Function Call | 按标签选择知识库 |

**已实现文件**：
- `backend/app/core/rag/retrieval/multi_kb_retrieval.py`（MultiKBRetrievalService, MultiKBResult）
- `backend/app/core/rag/retrieval/__init__.py`（模块导出更新）

---

### RP-41：检索结果格式化 ✅ 已完成

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| RetrievalResultFormatter | ✅ 已完成 | format retrieval | 结构化结果输出 |
| 引用来源 | ✅ 已完成 | 引用来源信息 | 文档名/页码/分数 |
| LLM 上下文构建 | ✅ 已完成 | LLM 回答上下文 | 模板化输出 |
| API 响应格式化 | ✅ 已完成 | API 输出格式 | 标准化响应 |
| 结果摘要 | ✅ 已完成 | 结果元信息 | token数/平均分 |

**已实现文件**：
- `backend/app/core/rag/retrieval/result_formatter.py`（RetrievalResultFormatter, FormattedRetrievalResult）
- `backend/app/core/rag/retrieval/__init__.py`（模块导出更新）

**使用示例**：
```python
from app.core.rag.retrieval import RetrievalResultFormatter

# 格式化检索结果
result = RetrievalResultFormatter.format(
    documents=retrieved_docs,
    query="如何退款",
    retrieval_method="hybrid",
)

# 构建 LLM 上下文
context = RetrievalResultFormatter.build_llm_context(
    documents=retrieved_docs,
    max_tokens=4000,
)

# API 响应
response = RetrievalResultFormatter.to_api_response(result)
```

---

### RP-42：多解析器路由 ✅ 已完成

| 子功能 | 状态 | 对标 RAGFlow | 说明 |
| :--- | :--- | :--- | :--- |
| ParserRegistry | ✅ 已完成 | PARSERS 注册表 | 文件类型映射 |
| ParserRouter | ✅ 已完成 | 自动解析器选择 | 按扩展名路由 |
| 解析器降级 | ✅ 已完成 | 回退机制 | 失败时回退 |
| 装饰器注册 | ✅ 已完成 | 自定义注册 | @register_parser |
| 默认解析器 | ✅ 已完成 | ExtractProcessor | 通用解析器 |

**已实现文件**：
- `backend/app/core/rag/extractor/parser_router.py`（ParserRouter, ParserRegistry, register_parser）

**使用示例**：
```python
from app.core.rag.extractor.parser_router import ParserRouter

router = ParserRouter()
docs = await router.parse("document.pdf")
```

---

### RP-43：模型重排增强 ✅ 已完成

| 子功能 | 状态 | 对标 Dify | 说明 |
| :--- | :--- | :--- | :--- |
| RerankProvider 枚举 | ✅ 已完成 | 多提供者支持 | Cohere/Jina/BGE 等 |
| 提供者自动推断 | ✅ 已完成 | 模型名推断 | 按模型名匹配 |
| 默认端点 | ✅ 已完成 | 内置端点 | 各提供者默认 |
| 超时处理 | ✅ 已完成 | 优雅降级 | 超时返回原序 |
| 分数阈值过滤 | ✅ 已完成 | threshold 支持 | 阈值过滤 |
| 多格式解析 | ✅ 已完成 | 兼容多 API | 适配不同字段名 |

**已实现文件**：
- `backend/app/core/rag/rerank/rerank_model.py`（ModelReranker, RerankProvider）
- `backend/app/core/rag/rerank/__init__.py`（模块导出更新）

**支持的提供者**：
| 提供者 | 默认端点 | 模型示例 |
| :--- | :--- | :--- |
| Cohere | api.cohere.ai/v1/rerank | rerank-multilingual-v3.0 |
| Jina | api.jina.ai/v1/rerank | jina-reranker-v2 |
| BGE | localhost:8080/v1/rerank | bge-reranker-large |
| SiliconFlow | api.siliconflow.cn/v1/rerank | bge-reranker-v2-m3 |
| OpenAI 兼容 | 自定义 | 任意兼容模型 |

---

## 四、实施路径

### 第一阶段：基础管线（P0）✅ 已完成

| 任务 | 状态 | 说明 |
| :--- | :--- | :--- |
| RP-1 数据模型 | ✅ 已完成 | ORM + Migration |
| RP-2 文档提取器 | ✅ 已完成 | PDF/TXT/MD 提取 |
| RP-3 文本切分器 | ✅ 已完成 | RecursiveCharacterSplitter |
| RP-4 嵌入模型 | ✅ 已完成 | OpenAI Embedding |
| RP-5 向量存储 | ✅ 已完成 | PgVector 实现 |
| RP-6 关键词检索 | ✅ 已完成 | PG 全文检索 |
| RP-7 索引构建管线 | ✅ 已完成 | 完整索引流程 |
| RP-37 索引管线增强 | ✅ 已完成 | 状态机+进度回调+重试 |

### 第二阶段：检索与 API（P0-P1）✅ 已完成

| 任务 | 状态 | 说明 |
| :--- | :--- | :--- |
| RP-8 检索服务 | ✅ 已完成 | 语义/全文/混合检索 |
| RP-9 数据后处理 | ✅ 已完成 | 过滤+截断 |
| RP-10 知识库 API | ✅ 已完成 | 完整 API |
| RP-11 检索节点 | ✅ 已完成 | 工作流集成 |
| RP-35 分词器增强 | ✅ 已完成 | 中英文分词+词权重 |
| RP-36 查询解析/扩展 | ✅ 已完成 | 同义词扩展 |
| RP-40 多知识库检索 | ✅ 已完成 | 并行检索+智能路由 |

### 第三阶段：前端与异步（P1）✅ 已完成

| 任务 | 状态 | 说明 |
| :--- | :--- | :--- |
| RP-12 异步索引 | ✅ 已完成 | Celery 任务 |
| RP-13 前端知识库 | ✅ 已完成 | 管理界面 |
| RP-14 检索测试界面 | ✅ 已完成 | 测试工具 |
| RP-15 多模态支持 | ✅ 已完成 | 图片提取+向量化 |
| RP-16 重排模型集成 | ✅ 已完成 | Cross-Encoder 重排 |
| RP-17 原始文件预览 | ✅ 已完成 | 文件预览/下载 |
| RP-18 查询日志记录 | ✅ 已完成 | 查询记录存储 |
| RP-19 处理规则配置 | ✅ 已完成 | 前端配置规则 |
| RP-20 Embedding 缓存 | ✅ 已完成 | Redis+DB 双层缓存 |
| RP-21 元数据过滤 | ✅ 已完成 | JSONB 条件过滤 |
| RP-22 知识库统计 API | ✅ 已完成 | 文档数/片段数/token 数 |
| RP-23 统一向量总表 | ✅ 已完成 | 单表+kb_id 隔离 |
| RP-24 统一关键词总表 | ✅ 已完成 | 单表+kb_id 隔离 |
| RP-25 命中结果关联 | ✅ 已完成 | segment_id+score |
| RP-26 分段效果预览 | ✅ 已完成 | 实时预览分段 |
| RP-27 查询日志列表 API | ✅ 已完成 | 分页查询日志 |
| RP-28 查询统计面板 | ✅ 已完成 | 热门查询/命中统计 |
| RP-29 重排器工厂 | ✅ 已完成 | 工厂模式创建 |
| RP-30 数据后处理管道 | ✅ 已完成 | 统一后处理流程 |
| RP-31 文档去重增强 | ✅ 已完成 | doc_id/内容去重 |
| RP-44 前端查询统计面板 | ✅ 已完成 | 统计概览+热门查询+来源分布 |
| RP-45 前端多知识库检索 | ✅ 已完成 | 多选知识库+并行检索 |
| RP-46 前端知识库增强 | ✅ 已完成 | 统计入口+引用信息+回显 |

### 第四阶段：高级索引（P1）✅ 已完成

| 任务 | 状态 | 说明 |
| :--- | :--- | :--- |
| RP-38 QA 索引处理器 | ✅ 已完成 | 问答对专用索引 |
| RP-39 父子文档索引 | ✅ 已完成 | 双层索引策略 |

### 第五阶段：增强能力（P2）部分完成

| 任务 | 状态 | 说明 |
| :--- | :--- | :--- |
| RP-41 检索结果格式化 | ✅ 已完成 | 结构化输出+引用来源 |
| RP-42 多解析器路由 | ✅ 已完成 | 按文件类型自动选择 |
| RP-43 模型重排增强 | ✅ 已完成 | Cohere/Jina/BGE 支持 |
| RAPTOR | ✅ 已完成 | 递归摘要树索引 |
| RP-47 文档解析增强 | ✅ 已完成 | OCR+版面分析+表格识别 |
| GraphRAG | 未完成 | 知识图谱提取+检索 |
| 多模态支持增强 | 未完成 | 图片/音频解析 |

### 第六阶段：待实现（P3）

| 任务 | 优先级 | 说明 |
| :--- | :--- | :--- |
| 外部知识库 | P3 | 支持外部 API 作为知识源 |
| 检索路由 | P3 | Function Call / React 多库路由 |
| 嵌入模型多提供者 | P3 | 支持多 embedding 提供者 |
| 文档类型知识库 | P3 | Resume/Laws/Paper 等 |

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

## 六、与 Dify / RAGFlow 的差异分析

### 6.1 核心架构对比

| 维度 | Dify | RAGFlow | 千智（当前） |
| :--- | :--- | :--- | :--- |
| **定位** | 通用 LLM 应用开发平台 | 深度文档理解 RAG 引擎 | 工作流驱动的 RAG 平台 |
| **核心优势** | 应用编排与 Agent 工作流 | DeepDoc 版面分析 | 灵活节点编排 |
| **文档解析** | 第三方服务/简单文本提取 | 自建 DeepDoc OCR/Layout/Table | 轻量 + 高精度混合 |
| **分块策略** | 通用 Token/段落/Markdown 分块 | 16+ 种专用解析器 | 结构感知分块 |
| **检索方式** | 向量检索为主，全文需配置 | 向量 + 全文 + GraphRAG 混合 | 语义+全文+混合+关键词 |
| **存储引擎** | 30+ 种向量数据库 | ES/Infinity/OceanBase | PgVector |
| **NLP 能力** | 依赖外部 LLM | 内置 Jieba/词权重/NER/跨语言 | 基础分词+查询解析 |
| **知识图谱** | 无 | 内置 GraphRAG | 不支持 |
| **多模态** | 图片嵌入 + 图片参与摘要 | 图片 OCR/CV 描述、音频转录 | 图片提取+向量化 |
| **异步索引** | Celery 任务 | Celery 任务 | Celery 任务（已有） |
| **开源协议** | SSPL/商业双许可 | Apache 2.0 | 内部项目 |

### 6.2 文档处理管线对比

| 阶段 | Dify | RAGFlow | 千智 |
| :--- | :--- | :--- | :--- |
| **提取** | 按格式选提取器，ETL 类型调度 | DeepDoc 统一深度解析 | 8+ 格式提取器 + DeepPdfExtractor |
| **清洗** | 正则过滤 + 预处理规则 | 内置于解析器 | CleanProcessor |
| **分块** | RecursiveCharacterTextSplitter | 按解析器专用分块 | RecursiveCharacterSplitter |
| **向量化** | CachedEmbedding（Redis + DB 双缓存） | 直接调用 Embedding 模型 | CachedEmbedding（Redis + DB） |
| **存储** | VDB + 关系型数据库 | ES/Infinity/OceanBase | PgVector + PG 全文 |

### 6.3 检索管线对比

| 阶段 | Dify | RAGFlow | 千智 |
| :--- | :--- | :--- | :--- |
| **查询优化** | 依赖 LLM 路由 | NER + 词权重 + 同义词扩展 | QueryParser + 同义词 |
| **多路召回** | 语义/全文/混合/关键词 | 向量 + 全文 + GraphRAG | 语义/全文/混合/关键词 |
| **结果合并** | 多路去重 + RRF | 精细加权融合公式 | 加权重排合并 |
| **重排** | 模型重排 / 加权分数 | 模型重排 + PageRank | 加权/模型重排工厂 |
| **元数据过滤** | LLM 自动 / 手动 18 种运算符 | 标签过滤 | JSONB 条件过滤 |

### 6.4 详细功能对标

| 维度 | Dify | RAGFlow | 千智（当前） | 差距说明 |
| :--- | :--- | :--- | :--- | :--- |
| 文档格式 | 15+ 种 + Web 抓取 | PDF/Word/Excel + 多解析器 | 8+ 基础格式 + DeepPdfExtractor | 缺 Web 抓取/Notion |
| 向量数据库 | 30+ 种 | ES/Infinity/OceanBase | PgVector | 仅 1 种，但架构可扩展 |
| 向量表架构 | 统一总表 | 统一索引 | 统一总表（已完成） | ✅ 已对齐 Dify |
| 索引类型 | 段落/QA/父子 | 16 种文档类型索引 | 段落/QA/父子 | ✅ 核心类型已实现 |
| 版面分析 | 不支持 | 支持（YOLO） | 规则模式 + LayoutParser | 简化版，缺 ML 模型 |
| OCR | 不支持 | PaddleOCR + 自研优化 | PaddleOCR（封装） | ✅ 已实现基础 OCR |
| 表格识别 | 不支持 | TableStructureRecognizer | pdfplumber + OCR 表格 | ✅ 已实现 HTML 输出 |
| GraphRAG | 不支持 | 支持 | 不支持 | P2 规划 |
| RAPTOR | 不支持 | 支持 | ✅ 已完成（简化版） | ✅ 已实现 |
| 检索方法 | 语义/全文/混合/关键词 | 语义/全文/混合/图谱 | 语义/全文/混合/关键词 | ✅ 已覆盖 |
| 重排 | 模型重排 + 加权分数 + 工厂 | 加权分数 + PageRank | 工厂模式+加权+模型重排 | ✅ 已实现对标 |
| 后处理管道 | 完整 | 完整 | 统一管道（去重→重排→过滤→截断） | ✅ 已实现 |
| 文档去重 | O(n) doc_id/内容去重 | O(n) 去重 | O(n) doc_id/内容去重 | ✅ 已实现对标 |
| NLP 工具链 | 基础 | RagTokenizer/TermWeight/QueryParser | RagTokenizer/QueryParser | ✅ 基础已实现 |
| Embedding 缓存 | Redis + DB 双缓存 | 支持 | Redis + DB 双缓存 | ✅ 已实现对标 |
| 元数据过滤 | 18 种运算符 | 标签过滤 | JSONB 条件过滤 | 基础已实现 |
| 多模态 | 图片嵌入 + 摘要 | 图片 OCR/CV、音频转录 | 图片提取+向量化 | 简化版 |
| 外部知识库 | 支持 | 支持 | 不支持 | P3 规划 |
| 多数据集检索 | Function Call / React 路由 | 不支持 | 固定配置+并行检索 | 简化版 |
| 分段预览 | 支持 | 支持+图谱可视化 | 支持（预览 API） | ✅ 已实现 |
| 查询日志 | 完整（含统计面板） | 基础 | 基础+统计面板 | ✅ 已实现 |
| 前端管理 | 完整知识库工作台 | 完整+文档类型选择 | 简化版管理 | ✅ 核心已实现 |
| 异步索引 | 完整 Celery 任务体系 | 完整任务体系 | 基础 Celery 任务 | ✅ 已实现 |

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
| MinIO 文件存储 | ✅ 已完成 | 新上传使用 `workspace/{workspace_id}/knowledge/{kb_id}/...`，旧已授权对象保留读取兼容 |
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
| 重排器工厂 | P1 | ✅ 已完成 | 工厂模式统一创建重排器，支持加权/模型重排 |
| 数据后处理管道 | P1 | ✅ 已完成 | 统一后处理流程：去重→重排→过滤→截断→重排序 |
| 文档去重增强 | P1 | ✅ 已完成 | doc_id 优先去重 + 内容 hash 兜底，保留最高分 |
| Embedding 缓存 | P1 | ✅ 已完成 | Redis + DB 双层缓存，避免重复向量化 |
| 元数据过滤 | P1 | ✅ 已完成 | 支持 JSONB 条件过滤，多种操作符 |
| 知识库统计 API | P1 | ✅ 已完成 | 文档数/片段数/token 数统计 |
| 统一向量总表 | P1 | ✅ 已完成 | 所有 KB 共享 `rag_vectors` 单表 + kb_id 隔离 |
| 统一关键词总表 | P1 | ✅ 已完成 | 所有 KB 共享 `rag_keywords` 单表 + kb_id 隔离 |
| 命中结果关联 | P1 | ✅ 已完成 | 查询记录存储命中 segment_id + score |
| 分段效果预览 | P1 | ✅ 已完成 | 配置规则后实时预览分段效果 |
| 查询日志列表 API | P1 | ✅ 已完成 | GET /{kb_id}/queries 分页查询日志 |
| 查询统计面板 | P2 | ✅ 已完成 | GET /{kb_id}/queries/statistics 查询次数/热门查询/命中统计 |
| 多知识库检索 | P2 | ✅ 已完成 | 并行检索+结果合并 |
| 多模态支持 | P2 | ✅ 已完成 | 图片提取+向量化 |

---

## 九、Dify & RAGFlow 差异分析与待完善内容

基于双参考项目对比分析，千智 RAG 在以下方面已实现对标，仍有迭代空间：

### 9.1 多解析器支持

RAGFlow 提供了多种 PDF/文档解析方案，可按需切换：

| 解析器 | 说明 | 千智状态 | 优先级 |
| :--- | :--- | :--- | :--- |
| DeepPdfExtractor（自研） | OCR+版面分析+表格识别 | ✅ 已完成 | P1 |
| 基础提取器（8+ 格式） | PDF/TXT/MD/Word/Excel/CSV/HTML | ✅ 已完成 | P1 |
| MinerU | LLM 驱动的智能 PDF 解析 | ✅ 已完成（在线 API） | P1 |
| Docling | 开源文档解析框架 | 未实现 | P2 |
| PaddleOCR | OCR 识别引擎 | ✅ 已完成 | P2 |
| TCADP | 腾讯云文档解析 | 未实现 | P3 |

**千智文档解析能力**：
- ✅ 基础提取：PDF/TXT/MD/Word/Excel/CSV/HTML 提取
- ✅ 版面分析（Layout Analysis）：文本/标题/表格/图片/页眉页脚识别
- ✅ OCR 集成（PaddleOCR）：中英文文字识别，支持扫描件 PDF
- ✅ 表格结构识别：PDF 原生表格提取 + OCR 表格识别，输出 HTML/Markdown/纯文本
- ✅ 深度 PDF 提取器：整合 OCR + 版面分析 + 表格识别，支持 auto/native/ocr/layout 策略
- ✅ 多解析器路由：ParserRouter 按文件类型自动选择
- 缺少：公式/图表提取、第三方解析器集成（MinerU/Docling）

### 9.2 文档类型知识库

RAGFlow 支持按文档类型选择不同索引策略（16 种）：

| 类型 | 说明 | 千智状态 | 优先级 |
| :--- | :--- | :--- | :--- |
| Naive（通用） | 普通文档通用索引 | ✅ 已实现（段落索引） | — |
| QA | 问答对专用索引 | ✅ 已实现 | — |
| Parent-Child | 父子双层索引 | ✅ 已实现 | — |
| Resume | 简历结构化解析 | 未实现 | P3 |
| Manual | 手册/说明书索引 | 未实现 | P2 |
| Table | 表格数据专用索引 | 未实现 | P2 |
| Laws | 法律法规索引 | 未实现 | P3 |
| Paper | 学术论文索引 | 未实现 | P3 |
| Book | 书籍索引 | 未实现 | P3 |
| Picture | 图片知识库 | 未实现 | P2 |
| Presentation | PPT 演示文稿 | 未实现 | P2 |
| Email | 邮件知识库 | 未实现 | P3 |
| Audio | 音频转文本索引 | 未实现 | P3 |
| Tag | 标签知识库 | 未实现 | P3 |
| One | 单文档索引 | 未实现 | P3 |
| KG | 知识图谱 | 未实现 | P3 |

### 9.3 GraphRAG（知识图谱检索）

RAGFlow 内置 GraphRAG 能力：

| 能力 | 说明 | 千智状态 | 优先级 |
| :--- | :--- | :--- | :--- |
| 实体/关系提取 | LLM 提取实体和关系 | 未实现 | P2 |
| 知识图谱索引 | 实体/关系/描述存储 | 未实现 | P2 |
| 图谱检索 | 基于图谱的关系推理检索 | 未实现 | P2 |
| 查询改写 | LLM 改写查询适配图谱 | 未实现 | P2 |

### 9.4 RAPTOR（递归树文档索引）✅ 已完成

RAGFlow 支持 RAPTOR 递归摘要索引，千智已实现简化版：

| 能力 | 说明 | 千智状态 | 优先级 |
| :--- | :--- | :--- | :--- |
| 递归摘要 | 对文档块逐层生成摘要 | ✅ 已完成 | P2 |
| 树形索引 | 摘要树构建和检索 | ✅ 已完成 | P2 |
| 长文档优化 | 超长文档的树形检索 | ✅ 已完成 | P2 |

### 9.5 NLP 基础工具

RAGFlow 提供了完善的 NLP 工具链：

| 工具 | 说明 | 千智状态 | 对标 RAGFlow |
| :--- | :--- | :--- | :--- |
| RagTokenizer | 中文/英文分词 | ✅ 已完成 | 70% |
| TermWeight | 词权重计算 | ✅ 已完成（Tokenizer 内） | 65% |
| Synonym | 同义词词典 | ✅ 已完成（QueryParser 内） | 60% |
| QueryParser | 查询解析/扩展 | ✅ 已完成 | 70% |
| NER | 命名实体识别 | 未实现 | P2 |

### 9.6 前端能力差异

| 能力 | Dify | RAGFlow | 千智当前 | 优先级 |
| :--- | :--- | :--- | :--- | :--- |
| 知识库列表/创建 | 完整 | 完整 | ✅ 已实现 | — |
| 文档管理 | 完整 | 完整 | ✅ 已实现 | — |
| 片段管理 | 完整编辑 | 基础查看 | ✅ 查看+编辑 | — |
| 召回测试 | 基础 | 含 GraphRAG | ✅ 含参数配置 | — |
| 查询统计 | 完整统计面板 | 基础 | ✅ 统计面板+记录 | — |
| 多库检索 | Function Call 路由 | 不支持 | ✅ 并行检索 | — |
| 文档类型选择 | 无 | 14 种可选 | 仅通用 | P1 |
| 解析器选择 | 无 | 6 种可选 | 支持 PaddleOCR / MinerU 切换 | P1 |
| 分段预览 | 支持 | 支持+图谱可视化 | ✅ 基础预览 | — |
| 命中高亮 | 支持 | 支持 | P2 | P2 |
| 文件管理 | 完整 | 完整 | 基础上传 | P2 |

### 9.7 待完善内容清单

综合 Dify 和 RAGFlow 的差异分析，以下内容按优先级排列：

#### P0（核心能力）✅ 已完成

| # | 内容 | 状态 | 说明 | 参考 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 分词器增强 | ✅ 已完成 | 接入 jieba，支持中英文分词+词权重 | RAGFlow RagTokenizer |
| 2 | 查询解析/扩展 | ✅ 已完成 | 查询词扩展、同义词替换、查询改写 | RAGFlow QueryParser |
| 3 | 索引管线增强 | ✅ 已完成 | 支持索引状态机、进度回调、错误重试 | Dify IndexProcessor |

#### P1（重要增强）✅ 已完成

| # | 内容 | 状态 | 说明 | 参考 |
| :--- | :--- | :--- | :--- | :--- |
| 4 | QA 索引处理器 | ✅ 已完成 | 问答对专用索引，支持 CSV/Excel 导入 Q&A | RAGFlow qa.py |
| 5 | 父子文档索引 | ✅ 已完成 | 父块+子块双层索引，支持上下文检索 | Dify ParentChildIndexProcessor |
| 6 | 多解析器路由 | ✅ 已完成 | 按文件类型自动选择最佳解析器 | RAGFlow naive.py PARSERS |
| 7 | 版面分析 | ✅ 已完成 | PDF 版面分析（标题/段落/表格/图片分区） | RAGFlow DeepDOC |
| 8 | 表格结构识别 | ✅ 已完成 | 从 PDF 中提取结构化表格数据 | RAGFlow table transformer |
| 9 | 多知识库检索 | ✅ 已完成 | 同时检索多个知识库并合并结果 | Dify multi_dataset retrieval |
| 10 | 检索结果格式化 | ✅ 已完成 | 结构化输出检索结果，支持引用来源 | RAGFlow format retrieval |

#### P2（增强能力）

| # | 内容 | 状态 | 说明 | 参考 |
| :--- | :--- | :--- | :--- | :--- |
| 11 | GraphRAG | 未完成 | 知识图谱提取+图谱检索 | RAGFlow GraphRAG |
| 12 | RAPTOR | ✅ 已完成 | 递归摘要树索引 | RAGFlow RAPTOR |
| 13 | 模型重排接入 | ✅ 已完成 | 接入 Cohere/Jina/BGE 等重排模型 | Dify rerank model |
| 14 | 多模态支持增强 | 未完成 | 图片/音频解析+多模态检索 | RAGFlow picture.py |
| 15 | OCR 集成 | ✅ 已完成 | 图片/PDF 中文字 OCR 提取 | RAGFlow PaddleOCR |
| 16 | 外部知识库 | 未完成 | 支持外部 API 作为知识源 | Dify ExternalKnowledge |
| 17 | 检索路由 | 未完成 | Function Call / React 多库路由 | Dify multi_dataset route |
| 18 | 嵌入模型多提供者 | 未完成 | 支持多 embedding 提供者 | RAGFlow embedding_model |

#### P3（扩展能力）

| # | 内容 | 说明 | 参考 |
| :--- | :--- | :--- | :--- |
| 19 | 文档摘要索引 | 为每个文档生成摘要并索引 | RAGFlow summary |
| 20 | Web 抓取 | URL 抓取+RSS 订阅 | Dify web scraping |
| 21 | Notion 集成 | Notion 文档同步 | Dify Notion |
| 22 | 简历解析 | 结构化简历提取 | RAGFlow resume.py |
| 23 | 法律法规索引 | 法条/判例专用索引 | RAGFlow laws.py |
| 24 | 学术论文索引 | 论文结构化解析 | RAGFlow paper.py |
| 25 | MinerU 集成 | 在线 API 高精度 PDF 解析 | RAGFlow PARSERS（✅ 已完成） |

---

## 十、变更记录

### 2026-07-10 MinerU 在线解析器集成 + 设置页保存按钮优化

#### 1. MinerU 在线 PDF 解析器

**新增文件**：
- `backend/app/core/rag/extractor/mineru_pdf_extractor.py` — MinerU 在线 API 解析器

**变更文件**：
- `backend/app/core/rag/extractor/extract_processor.py` — `extract()` 新增 `parser_id` 参数，支持 `parser_id="mineru"` 路由到 MinerU
- `backend/app/models/knowledge.py` — `KnowledgeBase` 新增 `parser_id` 字段（默认 `paddle_ocr`）
- `backend/app/schemas/knowledge.py` — 请求/响应 Schema 新增 `parser_id` 字段
- `backend/app/config.py` — 新增 `mineru_api_key` 配置项
- `backend/app/services/knowledge_service.py` — 创建 KB 写入 `parser_id`，索引时传递
- `backend/app/tasks/knowledge_tasks.py` — Celery 任务传递 `kb.parser_id`
- `backend/app/api/v1/knowledge.py` — `_kb_to_response` 包含 `parser_id`
- `backend/migrations/versions/20260709_0004_add_parser_id.py` — 数据库迁移脚本
- `backend/.env` — 添加 `MINERU_API_KEY` 环境变量
- `backend/.env.example` — 添加 `MINERU_API_KEY` 示例说明

**功能说明**：
- 调用 MinerU 在线 API（`mineru.net/api/v4`）解析 PDF
- 文件上传 → 轮询 → 结构化结果解析（content_list.json / markdown）
- 支持文本/表格/图片/公式等元素的提取
- 独立 session，`trust_env=False` 绕过系统代理
- 创建知识库时可在「处理」步骤选择本地 PaddleOCR 或 MinerU 在线解析
- 已有知识库可在「设置」页切换解析器并保存

#### 2. 知识库设置页保存按钮优化

**变更文件**：`apps/web/app/knowledge/[id]/page.tsx`、`apps/web/app/knowledge/[id]/page.css`

**变更内容**：
- 新增 `hasUnsavedChanges` 状态跟踪，自动检测各设置项是否被修改
- 保存按钮改为粘性底部栏（sticky save bar），Dify 风格
- 未保存时显示黄色「未保存的修改」提示 + 脉冲圆点动画
- 新增「撤销修改」按钮，一键恢复至初始状态
- 保存成功后自动重置 unsaved changes 状态
- 无修改时保存按钮自动禁用，减少误操作

#### 3. 迁移脚本修复

**变更文件**：
- `backend/alembic.ini` — 新增（项目缺失）
- `backend/migrations/env.py` — 异步 URL→同步 URL 转换，导入 KnowledgeBase 模型
- `backend/migrations/versions/20260628_0002_add_embedding_dimension.py` — 改为 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`，避免因 SQLAlchemy 自动建表导致的重复列错误

### 2026-07-08（2）Bug 修复与配置优化

#### 1. Schema 字段补齐

**文件**：`backend/app/schemas/knowledge.py`

**问题**：
- `CreateKnowledgeBaseRequest` 缺少 `indexing_technique` 字段，导致 `knowledge_service.py:214` 报 `AttributeError`
- `KnowledgeBaseResponse` 缺少 `enabled`/`indexing_technique`/`embedding_model`/`embedding_provider`/`retrieval_config` 字段，导致 `_kb_to_response()` 传入的字段被 Pydantic 静默丢弃，前端始终显示"已禁用"

**修复**：
- `CreateKnowledgeBaseRequest` 新增 `indexing_technique: str = "high_quality"`
- `KnowledgeBaseResponse` 新增 `enabled: bool = True` 等 5 个字段

#### 2. CachedEmbedding 调用修复

**文件**：`backend/app/services/knowledge_service.py`

**问题**：`embedding.get_embedding().embed_query("test")` 报错，因为 `CachedEmbedding` 没有 `get_embedding()` 方法

**修复**：改为 `embedding.embed_query("test")`（两处）

#### 3. Celery Worker 节点名配置

**文件**：`scripts/dev-celery-worker.ps1`

**问题**：`watchfiles` 热重载导致新旧 Worker 短暂共存，产生 `DuplicateNodenameWarning`

**修复**：启动时生成随机后缀，使用 `-n "celery@%h-$randomSuffix"` 确保唯一节点名

#### 4. 端口变更至 18081

**文件**：`apps/web/lib/api-config.ts`

**问题**：多个残留 uvicorn 僵尸进程占用 18080 端口，无法释放

**修复**：后端端口改为 18081，前端 API 配置同步更新

基于 RAGFlow `deepdoc/vision/layout_recognizer.py` 的增强：

#### 1. LayoutAnalyzer 增强

**文件**：`backend/app/core/rag/extractor/layout_analyzer.py`

**变更**：
- 新增 `analyze_page_with_ocr()` 推荐入口：OCR 结果 → 分类 → 过滤 → 合并 → 排序
- 新增章节标题检测 `CHAPTER_PATTERNS`（参考 RAGFlow `proj_match`），支持 "第X章/节/条"、"一、/"（一）"/"1."/"1.1" 等模式
- 新增 `infer_layout_from_native_text()`：对原生文本进行版面推断
- 新增列感知阅读顺序 `sort_by_reading_order()`（参考 RAGFlow `_assign_column` + `_final_reading_order_merge`）
- 新增布局重叠清理 `cleanup_layouts()`（参考 RAGFlow `layouts_cleanup`）
- 新增图注/表注关联 `associate_captions()`（参考 RAGFlow `_extract_table_figure`）
- 新增 `LayoutBlock.visited` 和 `LayoutBlock.layoutno` 字段（对齐 RAGFlow layout box）
- `_classify_block()` 改进：页眉/页脚位置合理性检查、结构化文本表格检测
- 旧接口保持完全向后兼容（`_infer_layout_from_ocr`、`_classify_block` 等）

#### 2. DeepPdfExtractor._extract_with_layout 增强

**文件**：`backend/app/core/rag/extractor/deep_pdf_extractor.py`

**变更**：
- OCR 路径使用 `analyze_page_with_ocr()` 替代旧 `_infer_layout_from_ocr()`
- Native 路径使用 `infer_layout_from_native_text()` 替代简单的 "短行=标题" 启发式
- 添加 REFERENCE 过滤（原生文本路径跳过参考文献区域）
- 正确处理 OCR 后的图片缩放比例（scale = ocr_dpi / 72）

**参考**：RAGFlow `deepdoc/vision/layout_recognizer.py` 的 LayoutRecognizer.__call__ 流程

### 2026-07-07 文档解析管线增强

基于 RAGFlow 的文档解析对比分析，修复了 4 个核心问题：

#### 1. DeepPdfExtractor 乱码检测 + OCR 自动回退

**文件**：`backend/app/core/rag/extractor/deep_pdf_extractor.py`

**变更**：
- `_detect_pdf_type()` 新增乱码检测：如果原生文字中乱码比例超过 50%，即使有文字也视为 scanned，自动触发 OCR
- `_extract_native()` 新增逐页乱码检测 + OCR 回退：参考 RAGFlow `__ocr()` 的乱码降级策略
- `_extract_with_layout()` 新增乱码检测 + OCR 回退
- 新增 `_build_table_html()` 统一表格构建方法，对单元格内容做 HTML 实体转义

**参考**：RAGFlow `deepdoc/parser/pdf_parser.py` 的 `__images__()` 乱码检测策略

#### 2. OcrEngine 语言参数锁定 bug 修复

**文件**：`backend/app/core/rag/extractor/ocr_engine.py`

**变更**：
- 修复 `_get_ocr()` 返回值 bug：`self._ocr = False` 时返回 False（truthy）导致调用方误判为可用，改为 `return self._ocr if self._ocr is not False else None`
- 全局 OCR 实例改为按语言隔离的字典缓存（`_global_ocr_engines`），修复首次创建后语言参数不可更改的问题

#### 3. MarkdownExtractor 按标题结构分段

**文件**：`backend/app/core/rag/extractor/markdown_extractor.py`

**变更**：
- 完全重写：从整文件作为单个 Document 改为按标题（#/##/###）分段
- 代码块和表格作为受保护区域不被分割
- 孤立标题自动附加到下一个 section
- 每个 section 附带 heading 和 heading_level 元数据

**参考**：RAGFlow `deepdoc/parser/markdown_parser.py` 的 `MarkdownElementExtractor`

#### 4. DocxExtractor HTML 转义 + 标题层级

**文件**：`backend/app/core/rag/extractor/docx_extractor.py`

**变更**：
- 表格单元格内容做 HTML 实体转义（`html_module.escape`），防止 `<`/`>` 等字符破坏 HTML 结构
- 新增标题层级追踪（参考 RAGFlow `__get_nearest_title`），表格附带 heading_path 元数据
- 支持中文标题样式名（"标题 1"~"标题 6"）

### 2026-07-07 解析路由重构（对齐 RAGFlow PARSERS 机制）

**问题**：之前 Celery 任务和 service 回退路径各自硬编码了 `if suffix == ".pdf"` 判断分支，直接实例化 `DeepPdfExtractor`，绕过了 `ExtractProcessor`。存在两套重复代码，且 `ExtractProcessor` 未被主路径使用。

**对齐 RAGFlow**：RAGFlow 的路由机制是 `naive.chunk()` → `PARSERS["deepdoc"]` → `by_deepdoc()` → `Pdf()`（DeepDoc）。所有格式统一通过 PARSERS 字典路由。

**变更文件**：

| 文件 | 变更 |
| :--- | :--- |
| `extract_processor.py` | PDF 默认映射到 `DeepPdfExtractor`（= RAGFlow `PARSERS["deepdoc"]`）；移除 `use_deep_extraction` 参数；新增 kwargs 过滤机制 |
| `knowledge_tasks.py` | 移除硬编码 PDF 分支，统一走 `ExtractProcessor.extract()` |
| `knowledge_service.py` | 移除硬编码 PDF 分支，统一走 `ExtractProcessor.extract()` |

**重构前后对比**：
```
重构前：
  Celery 任务 → if suffix == ".pdf": DeepPdfExtractor() else: index_processor.extract()
  Service 回退 → if suffix == ".pdf": DeepPdfExtractor() else: index_processor.extract()
  ExtractProcessor → if use_deep_extraction: DeepPdfExtractor() else: EXTRACTOR_MAP[suffix]()

重构后（对齐 RAGFlow）：
  Celery 任务 → ExtractProcessor.extract(strategy=..., use_ocr=..., ...)
  Service 回退 → ExtractProcessor.extract(strategy=..., use_ocr=..., ...)
  ExtractProcessor → EXTRACTOR_MAP[suffix]()  # PDF → DeepPdfExtractor
```

### 2026-07-10 日志系统审计与修复

#### 审计发现

| 问题类型 | 数量 | 说明 |
| :--- | :--- | :--- |
| Logger 命名不一致 | 6 处 | 部分 logger 命名未遵循层级规范（单复数/命名空间/分隔符） |
| Dead import | 1 处 | `cached_embedding.py` 冗余 `import logging` |
| 前端 console.log 无环境守卫 | 5 处 | 生产环境仍输出调试日志，可能泄露敏感信息 |

#### 修复详情

**1. Logger 命名规范化（6 处）**

| 文件 | 原名称 | 新名称 | 原因 |
| :--- | :--- | :--- | :--- |
| `core/nodes/handlers/_knowledge.py` | `node.knowledge` | `nodes.knowledge` | 与其他 node handler 复数形式统一 |
| `core/rag/extractor/image_extractor.py` | `rag.image_extractor` | `rag.extractor.image` | 缺少 `extractor` 层级，与同目录其他文件不一致 |
| `core/rag/retrieval/result_formatter.py` | `rag.retrieval_formatter` | `rag.retrieval.formatter` | 下划线应改为点号层级分隔 |
| `core/rag/retrieval/multi_kb_retrieval.py` | `rag.multi_kb_retrieval` | `rag.retrieval.multi_kb` | 统一到 `retrieval` 命名空间下 |
| `core/rag/retrieval/multimodal_retrieval.py` | `rag.multimodal_retrieval` | `rag.retrieval.multimodal` | 统一到 `retrieval` 命名空间下 |
| `core/workflow/autolayout.py` | `logging.getLogger(__name__)` | `get_logger("workflow.autolayout")` | 统一使用项目 `get_logger()` 规范 |

**2. Dead import 清理**

| 文件 | 清理内容 |
| :--- | :--- |
| `core/rag/embedding/cached_embedding.py` | 移除未使用的 `import logging`（第 9 行） |

**3. 前端 console.log 添加环境守卫（5 处）**

| 文件 | 行号 | 日志内容 | 处理方式 |
| :--- | :--- | :--- | :--- |
| `hooks/use-generate-stream.ts` | 109 | SSE activity/heartbeat 事件 | 添加 `NODE_ENV === 'development'` 守卫 |
| `hooks/use-generate-stream.ts` | 137 | workflow 事件（节点/边数） | 添加 `NODE_ENV === 'development'` 守卫 |
| `app/knowledge/[id]/page.tsx` | 432 | 保存设置请求体（可能含敏感配置） | 添加 `NODE_ENV === 'development'` 守卫 |
| `app/knowledge/[id]/page.tsx` | 444 | 保存成功响应对象 | 添加 `NODE_ENV === 'development'` 守卫 |
| `app/page.tsx` | 462 | workflow 同步调试日志 | 添加 `NODE_ENV === 'development'` 守卫 |

**4. 待补充日志的路径（后续优化）**

以下路径缺少日志记录，建议后续迭代逐步补充，不影响当前功能：

- 23 个 Node Handler 文件（`core/nodes/handlers/_*.py`）的 `execute()` 方法
- 4 个 Agent Chat Handler 文件（`services/agent_chat_handlers/`）
- 多个 Copilot 子服务文件（`services/copilot/`）
- 部分 RAG 提取器（`text_extractor.py`、`csv_extractor.py`、`html_extractor.py`、`pdf_extractor.py`）
- RAG 切分器（`splitter/base.py`、`recursive_splitter.py`）

### 2026-07-10 创建知识库向导新增 Rerank 模型选择

**变更文件**：
- `apps/web/components/knowledge/create-wizard.tsx`
- `backend/app/services/knowledge_service.py`

**变更内容**：
- 创建知识库向导 Step 2「分段设置」的「检索设置」区域新增 Rerank 重排序模型选择
- 自动加载已配置的 Rerank 模型列表（`GET /api/v1/model/rerank-models`），默认选中默认模型
- 复选框开关控制是否启用（默认关闭），开启后显示模型下拉选择框
- 创建请求的 `retrieval_model` 中新增 `reranking_enable` 和 `rerank_model_id` 字段
- 后端 `create_kb()` 自动从 `retrieval_model` 中提取 `reranking` 配置到 `retrieval_config` 顶层，供检索服务使用

### 2026-07-10 创建知识库 Bug 修复

**1. 修复 PDF 解析器在手动添加模式下不显示**

**问题**：PDF 解析器选择仅在上传文件时显示，手动添加文本时不可见。

**修复**：将 PDF 解析器选择移到两个数据源条件块之外，作为通用配置项始终显示。

**变更文件**：`apps/web/components/knowledge/create-wizard.tsx`

**2. 修复首次创建知识库时 JSON 解析错误**

**问题**：首次启动服务后创建知识库时，前端报 `Unexpected token 'I', "Internal S"... is not valid JSON`。原因是：
- 后端 `create_kb()` 返回 detached ORM 对象，在 session 关闭后访问 `server_default` 字段（如 `created_at`）可能触发异常
- 前端 `kbRes.json()` 在 `kbRes.ok` 检查之前调用，后端返回非 JSON 500 错误时解析失败
- 创建端点缺少 try/except 错误处理，导致 FastAPI 返回默认的 "Internal Server Error" 纯文本

**修复**：
- **后端**：`knowledge_service.py` 的 `create_kb()` 改为返回 `dict` 而非 ORM 对象，在 `session.commit()` 之前读取标量属性构造结果字典
- **后端**：`api/v1/knowledge.py` 的 `create_knowledge_base` 端点添加 try/except，返回 JSON 格式的 500 错误
- **前端**：`create-wizard.tsx` 的 `handleCreate()` 改为先检查 `kbRes.ok`，再解析 JSON；非 JSON 响应时读取 `response.text()` 作为错误消息

**变更文件**：
- `backend/app/services/knowledge_service.py`
- `backend/app/api/v1/knowledge.py`
- `apps/web/components/knowledge/create-wizard.tsx`

### 2026-07-10 父子分段模式可配置

**问题**：创建知识库向导中的「父子分段」卡片仅为静态展示，无法点击选中，后端 `ParentChildIndexProcessor` 已实现但未接入。

**变更**：

**前端** — `create-wizard.tsx`
- 将「通用」和「父子分段」从静态卡片改为可点击选择的按钮组，`chunkMode` 状态驱动
- 创建请求的 `processing_rule` 中新增 `mode: 'parent_child' | 'normal'` 字段
- 移除原先静态的「父子分段」信息卡片

**后端** — `knowledge_service.py`
- `create_kb()` 在存储 `KnowledgeProcessRule` 时，将 `chunk_mode` 写入 `rules` 字典
- `_build_rag_components()` 方法新增读取 `KnowledgeProcessRule.rules.chunk_mode`，当模式为 `parent_child` 时使用 `ParentChildIndexProcessor` 替代 `ParagraphIndexProcessor`

**后端** — `knowledge_tasks.py`
- Celery 索引任务同样根据 `KnowledgeProcessRule.rules.chunk_mode` 选择对应的索引处理器

**变更文件**：
- `apps/web/components/knowledge/create-wizard.tsx`
- `backend/app/services/knowledge_service.py`
- `backend/app/tasks/knowledge_tasks.py`

### 2026-07-10 修复文档索引重复 key 问题

**问题**：文档索引任务重试时出现 `IntegrityError: duplicate key value violates unique constraint "document_segments_pkey"`，原因是 `DocumentSegment.id` 被设为空字符串导致主键冲突。

**根因**：
1. `ParentChildIndexProcessor.transform()` 中 `child.metadata["doc_id"] = parent.metadata.get("doc_id", "")` 将 `doc_id` 设为空字符串
2. `load()` 中 `if "doc_id" not in doc.metadata` 检查通过（空字符串存在），跳过 UUID 生成
3. `knowledge_tasks.py` 中 `chunk.metadata.get("doc_id", uuid)` 返回空字符串，所有 segments 的 `id` 均为 `""`
4. 第二个 segment 插入时因主键 `(knowledge_base_id, id)` 重复而失败

**修复**：
- `parent_child_processor.py` 和 `paragraph_processor.py` 的 `load()` 方法：`if "doc_id" not in doc.metadata` → `if not doc.metadata.get("doc_id")`，确保空字符串也会被替换为 UUID
- `knowledge_tasks.py`：新增重试前清理已有 segments 的逻辑，`delete from document_segments where knowledge_base_id=... and document_id=...`

**变更文件**：
- `backend/app/core/rag/index_processor/parent_child_processor.py`
- `backend/app/core/rag/index_processor/paragraph_processor.py`
- `backend/app/tasks/knowledge_tasks.py`

### 2026-07-10 父子分段检索流程优化（参考 Dify/RAGFlow）

#### 变更说明

**问题**：
1. 父子分段模式下，父块的 `vector_id` 被设为父块自身的 `doc_id`，但父块实际上没有向量存储在向量库中，字段含义错误
2. 检索服务返回子块结果后，未自动转换为父块内容，导致用户看到的是片段化的子块而非完整上下文
3. 检索流程中父块无向量索引，仅子块有向量，但检索结果未做上下文转换

**修复详情**：

**1. `parent_child_processor.py` — `retrieve_with_context` 改为静态方法**

- 将 `retrieve_with_context` 从实例方法改为 `@staticmethod`，便于在检索服务中直接调用
- 无需实例化 `ParentChildIndexProcessor` 即可使用

**变更文件**：`backend/app/core/rag/index_processor/parent_child_processor.py`

**2. `retrieval_service.py` — 集成父子上下文转换**

- 在 `RetrievalService.retrieve()` 方法中，检索完成后自动检测结果是否包含子块（`chunk_type == "child"` 且存在 `parent_id`）
- 检测到父子分段结果时，自动调用 `ParentChildIndexProcessor.retrieve_with_context()` 将子块转换为父块内容
- 转换后按 `parent_id` 去重，取子块最高分作为父块得分，子块详情附加到父块元数据中
- 转换发生在重排/过滤之前，确保父块能正确参与重排

**变更文件**：`backend/app/core/rag/retrieval/retrieval_service.py`

**3. `knowledge_tasks.py` — 修复父子分段 vector_id**

- 创建 `DocumentSegment` 时检测 `chunk.children` 是否非空（判断是否为父块）
- 父块不包含向量索引，`vector_id` 置空字符串
- 普通模式保持原有逻辑，`vector_id` 使用向量库中的真实 ID

**变更文件**：`backend/app/tasks/knowledge_tasks.py`

#### 设计思路（参考 Dify）

| 维度 | 实现方式 | 对标 Dify |
| :--- | :--- | :--- |
| 父块存储 | `DocumentSegment` 表，`vector_id` 为空 | Dify: DocumentSegment 存储父块，子块存 ChildSegment |
| 子块索引 | 向量库 + 关键词库，`parent_id` 关联父块 | Dify: ChildChunk 表，通过 `segment_id` 关联 |
| 检索流程 | 子块命中 → `retrieve_with_context()` → 返回父块 | Dify: 检索 ChildChunk → 返回 DocumentSegment |
| 上下文转换 | 按 `parent_id` 去重，保留最高分子块 | Dify: 按 `segment_id` 关联父块 |
| 重排位置 | 上下文转换后参与重排 | Dify: 父块参与重排 |

#### 检索流程对比

```
优化前：
  用户查询 → 向量检索(子块) → 返回子块(片段化内容) → 重排 → 用户看到零散片段

优化后（对标 Dify）：
  用户查询 → 向量检索(子块) → retrieve_with_context(转换为父块) → 重排 → 用户看到完整上下文
```

#### 对标 Dify 设计

Dify 的 `ParentChildIndexProcessor` 设计分为三层：
1. `transform()` → 生成父块（带 `children` 属性）
2. `load()` → 父块存入 `DocumentSegment`，子块存入 `ChildSegment` + 向量库
3. `index()` → 组合 transform + load + 创建文档记录

千智的实现：
1. `transform()` → 生成父块（`children` 属性挂载子块）✅ 已对齐
2. `load()` → 父块 metadata 处理，子块向量化 + 关键词索引 ✅ 已对齐
3. `retrieve_with_context()` → 检索时子块→父块转换 ✅ 新增（本次）
4. `knowledge_tasks.py` → 父块创建 DocumentSegment，vector_id 置空 ✅ 修复（本次）

### 2026-07-12 知识库九种分块策略与父子块可视化

**已完成：**

- 新增知识库级 `strategy` 配置，创建向导和知识库设置页均可选择：固定大小、句子、段落、换行、递归、语义、父子、延迟、滑动窗口；默认推荐递归分块。
- 配置按策略动态展示相似度阈值、窗口步长、父块/子块大小等核心参数，并持久化至 `knowledge_process_rules.rules`。
- 索引时不再固定使用默认分块规则，而是读取知识库保存的规则；同步覆盖异步索引任务和服务层入口，普通分块统一由 `StrategySplitter` 执行。
- 为分块记录增加 `block_type`、`parent_id`、`start_position`，文档详情展示块 ID、字符/Token、起始位置、前置预览与 `block_type` 标签。
- 父子分块以蓝色父块 + 缩进子块展示；搜索命中子块会自动展开所属父块，便于查看“精准命中 + 完整上下文”。

**待完善：**

- 语义和延迟分块当前使用可离线运行的词项相似度降级策略；应接入批量 embedding 距离、缓存和可配置的断点检测算法，才能达到生产级语义效果。
- 父子分块的召回测试页仍应增加“命中子块 → 自动跳转到文档树对应父块”的跨页面联动，以及命中子块的精确高亮。
- 需要补充九种策略的单元测试、真实 embedding 集成测试和旧知识库重建迁移回归。

### 2026-07-12 分块配置生效、父子块交互与召回统计修正

**本轮完成：**

- 知识库设置保存时严格校验处理规则 PATCH 成功；分块策略变化会强制触发重新切片与向量化，避免新规则与旧 `document_segments` 混用。
- 父子分块详情增加全部展开/收起状态、可见项分页联动和表格原子分块渲染；收起子块后仍保留分页控件。
- 召回统计按实际命中的子块写回 `DocumentSegment.hit_count`，同时给对应父块增加命中次数；文档页可显示真实召回使用情况。
- 查询统计页统一到文档页的内容区、卡片圆角、间距与背景规范，并修复长查询文本挤压来源分布面板的问题。

**验证：**

- 后端 RAG 服务编译通过。
- 前端 TypeScript 检查通过。

### 2026-07-12 分段规则重建保证与统计页布局修正

- 保存知识库设置后，任一分段规则字段变化都会启动已有文档的重新切片与向量化；不再仅在策略字段变化时触发。
- 设置页文案明确区分：新上传文档立即使用新规则，已有文档经确认后重新切片。
- 查询统计内容区增加 `box-sizing: border-box`，与文档页的侧栏后内容边界保持一致，避免右侧溢出。
- 文档原始预览保留解析前内容；切片结果则展示清洗、表格原子化与分块后的索引内容，两者差异属于预期处理结果。

### 2026-07-12 分块策略兼容字段冲突修复

- 修复 `strategy=recursive` 与历史字段 `chunk_mode=parent_child` 同时存在时仍错误启用父子分块的问题。
- 后端处理器与 Celery 任务统一以 `strategy` 为优先依据，仅在该字段缺失时兼容 `chunk_mode`。
- 保存新分块策略时主动移除旧 `chunk_mode`，文档详情页也采用相同优先级判断，避免继续显示父子结构。

### 2026-07-12 知识库创建与检索评估体验统一

- 创建知识库自动选择默认 Text Embedding 模型；没有可用模型时引导至模型配置页，首步文件改为可选。
- 文本处理按“清洗 → PDF 解析 → 分块 → 向量索引 → 检索设置”展示，并增加流程说明侧栏。
- 知识库文档、召回测试、查询统计和设置页保持完整侧栏；设置入口使用稳定 URL 状态，避免误回文档页。
- 设置页增加分块策略概念、适用效果和父子分块结构示例；召回测试自动同步知识库已保存的检索参数。
- 查询日志新增 `retrieval_config`，记录向量/关键词权重、Top K、阈值与 Reranker 模型，并在查询记录中展示。

<!-- graph-scale-benchmark-20260811 -->
### 2026-08-17 Graph RAG PostgreSQL 规模门禁

完成 Graph 事实查询两阶段收敛：先按权限过滤后的向量分段或作用域内关系有界预取 fact ID，再执行来源、实体和时间水合；候选与最终结果均校验启用文档/分段和归属。事务回滚式正式压测中，1000 条事实 30 次查询 P95 为 117.265 ms；5000 条高扇出事实 20 次查询 P95 为 263.102 ms，两档超时率均为 0、结果数稳定 20 并通过 1000 ms 门禁。压测器新增数据库阶段画像，专项测试更新为 72 passed；生产规模复测和专用图存储触发边界保持不变。
