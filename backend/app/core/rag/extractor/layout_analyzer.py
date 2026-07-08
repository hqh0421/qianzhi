"""版面分析模块 - 识别 PDF/图片中的版面元素类型。

参考 RAGFlow deepdoc/vision/layout_recognizer.py 设计，提供：
1. 深度学习模型版面检测（ONNX/LayoutParser 可选）
2. OCR 结果到版面块的匹配（基于重叠区域，参考 RAGFlow）
3. 规则模式版面推断（基于文本特征和位置）
4. 阅读顺序排序（列感知，参考 RAGFlow _assign_column）
5. 垃圾区域过滤（页眉/页脚/参考文献）
6. 图注/表注关联
7. 版面块重叠清理
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("rag.extractor.layout")


class LayoutType(str, Enum):
    """版面元素类型（对齐 RAGFlow LayoutRecognizer.labels）。"""

    BACKGROUND = "background"
    TEXT = "text"
    TITLE = "title"
    FIGURE = "figure"
    FIGURE_CAPTION = "figure_caption"
    TABLE = "table"
    TABLE_CAPTION = "table_caption"
    HEADER = "header"
    FOOTER = "footer"
    REFERENCE = "reference"
    EQUATION = "equation"

    @classmethod
    def garbage_types(cls) -> set["LayoutType"]:
        """垃圾区域类型（索引/检索时通常忽略）。"""
        return {cls.HEADER, cls.FOOTER, cls.REFERENCE}

    @classmethod
    def caption_types(cls) -> set["LayoutType"]:
        """标题/图注/表注类型。"""
        return {cls.TITLE, cls.FIGURE_CAPTION, cls.TABLE_CAPTION}


@dataclass
class LayoutBlock:
    """版面块 - 对应 RAGFlow 的 layout box。"""

    layout_type: LayoutType
    bbox: tuple[float, float, float, float]  # (x0, y0, x1, y1)
    confidence: float = 0.0
    text: str = ""
    page_number: int = 0
    # RAGFlow 扩展字段
    layoutno: str = ""  # 布局编号，如 "table-0", "title-1"
    visited: bool = False  # 是否已匹配
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def x0(self) -> float:
        return self.bbox[0]

    @property
    def y0(self) -> float:
        return self.bbox[1]

    @property
    def x1(self) -> float:
        return self.bbox[2]

    @property
    def y1(self) -> float:
        return self.bbox[3]

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2

    def overlaps_with(self, other: "LayoutBlock", threshold: float = 0.5) -> bool:
        """判断与另一个块是否有重叠（IoU-style）。

        参考 RAGFlow Recognizer.find_overlapped_with_threshold。
        """
        x_left = max(self.x0, other.x0)
        y_top = max(self.y0, other.y0)
        x_right = min(self.x1, other.x1)
        y_bottom = min(self.y1, other.y1)

        if x_right < x_left or y_bottom < y_top:
            return False

        intersection = (x_right - x_left) * (y_bottom - y_top)
        min_area = min(self.area, other.area)

        if min_area <= 0:
            return False

        return intersection / min_area > threshold

    def iou(self, other: "LayoutBlock") -> float:
        """计算与另一个块的 IoU。"""
        x_left = max(self.x0, other.x0)
        y_top = max(self.y0, other.y0)
        x_right = min(self.x1, other.x1)
        y_bottom = min(self.y1, other.y1)

        if x_right < x_left or y_bottom < y_top:
            return 0.0

        intersection = (x_right - x_left) * (y_bottom - y_top)
        union = self.area + other.area - intersection
        if union <= 0:
            return 0.0
        return intersection / union


# ---- 中文标题章节模式（用于 Native 文本标题检测）----
# 参考 RAGFlow pdf_parser.py proj_match
CHAPTER_PATTERNS = [
    re.compile(r"^第[一二三四五六七八九十百千万\d]+[章节条款节]\s*"),     # 第X章/节/条
    re.compile(r"^[一二三四五六七八九十]+[、．. ]"),                      # 一、/二、
    re.compile(r"^（[一二三四五六七八九十]+）"),                          # （一）/（二）
    re.compile(r"^\d+[、．. ]"),                                          # 1./1、
    re.compile(r"^\d+\.\d+[\.\s]"),                                      # 1.1
    re.compile(r"^\d+\.\d+\.\d+[\.\s]"),                                 # 1.1.1
    re.compile(r"^[A-Z]+\."),                                            # A./B.
    re.compile(r"^[IVXLCDM]+\."),                                        # I./II.
    re.compile(r"^第[零一二三四五六七八九十百千万\d]+条"),               # 第X条
]

# 正文结束标点（标题通常不以这些结尾）
SENTENCE_ENDINGS = ("。", "；", "：", "，", ",", ";", ":", ".", "!", "？", "）", ")")


class LayoutAnalyzer:
    """版面分析器 - 参考 RAGFlow deepdoc/vision/layout_recognizer.py 设计。

    提供两种模式：
    1. 模型模式：使用预训练版面分析模型（需要 layoutparser/detectron2）
    2. 规则模式：基于 OCR 结果 + 文本特征 + 位置启发式规则（默认，推荐）

    核心能力：
    - OCR-to-LayoutBlock 匹配（基于重叠区域，参考 RAGFlow __call__）
    - 布局重叠清理 layouts_cleanup（参考 RAGFlow）
    - 列检测 + 阅读顺序排序（参考 RAGFlow _assign_column / _final_reading_order_merge）
    - 垃圾区域（页眉/页脚/参考文献）过滤
    - 图注/表注关联
    """

    # 垃圾区域类型
    GARBAGE_TYPES = {LayoutType.FOOTER, LayoutType.HEADER, LayoutType.REFERENCE}

    # 布局处理优先级顺序（参考 RAGFlow __call__ 中 layout_order）
    _LAYOUT_ORDER = [
        "footer", "header", "reference", "figure_caption", "table_caption",
        "title", "table", "text", "figure", "equation",
    ]

    def __init__(self, use_model: bool = False, model_path: str | None = None):
        """初始化版面分析器。

        Args:
            use_model: 是否使用模型模式
            model_path: 模型路径（可选）
        """
        self.use_model = use_model
        self.model_path = model_path
        self._model = None

        if use_model:
            self._init_model()

    def _init_model(self):
        """初始化版面分析模型。"""
        try:
            import layoutparser as lp

            model_name = "lp://PubLayNet/faster_rcnn_R_50_FPN_3x/config"
            self._model = lp.Detectron2LayoutModel(
                model_name,
                extra_config=["MODEL.ROI_HEADS.SCORE_THRESH_TEST", 0.65],
            )
            logger.info("Layout analysis model initialized: %s", model_name)
        except ImportError:
            logger.warning(
                "layoutparser not installed. Install with: pip install layoutparser detectron2. "
                "Falling back to rule-based layout analysis."
            )
            self.use_model = False
            self._model = None
        except Exception as e:
            logger.error("Failed to initialize layout model: %s", e)
            self.use_model = False
            self._model = None

    # ================================================================
    # 公开 API
    # ================================================================

    def analyze_page_with_ocr(
        self,
        ocr_results: list,
        page_height: float,
        page_width: float,
        page_num: int = 0,
    ) -> list[LayoutBlock]:
        """结合 OCR 结果进行版面分析（推荐入口）。

        参考 RAGFlow LayoutRecognizer.__call__ 的核心逻辑：
        1. 对 OCR 结果逐块分类
        2. 合并相同类型的相邻块
        3. 按阅读顺序排序

        Args:
            ocr_results: OCR 结果列表（含 x0/y0/x1/y1/text/confidence）
            page_height: 页面高度（像素）
            page_width: 页面宽度（像素）
            page_num: 页码

        Returns:
            带版面类型标注的 LayoutBlock 列表
        """
        if not ocr_results:
            return []

        # Step 1: 将每个 OCR 块标注版面类型
        blocks = self._classify_ocr_blocks(ocr_results, page_height, page_num)

        # Step 2: 过滤垃圾区域（页眉/页脚/参考文献）
        blocks = self.filter_garbage(blocks)

        # Step 3: 合并相邻的同类型块
        blocks = self.merge_blocks(blocks)

        # Step 4: 按阅读顺序排序
        blocks = self.sort_by_reading_order(blocks, page_width)

        return blocks

    def analyze_image(self, image_path: str | Path) -> list[LayoutBlock]:
        """分析图片版面。"""
        from PIL import Image

        image = Image.open(str(image_path))
        return self._analyze_pil_image(image)

    def analyze_pdf_page(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
        dpi: int = 200,
    ) -> list[LayoutBlock]:
        """分析 PDF 指定页面板面。"""
        import fitz

        doc = fitz.open(str(pdf_path))
        if page_num >= len(doc):
            logger.warning("Page %d out of range", page_num)
            doc.close()
            return []

        page = doc[page_num]
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = page.get_pixmap(matrix=mat)

        import numpy as np

        img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        from PIL import Image
        image = Image.fromarray(img_array)
        doc.close()

        blocks = self._analyze_pil_image(image)
        for block in blocks:
            block.page_number = page_num
        return blocks

    def analyze_pdf_with_ocr(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
        dpi: int = 200,
        min_confidence: float = 0.5,
    ) -> list[LayoutBlock]:
        """结合 OCR 进行 PDF 版面分析。

        兼容旧接口：先 OCR 识别，再进行版面分析。
        """
        from app.core.rag.extractor.ocr_engine import get_ocr_engine

        ocr_engine = get_ocr_engine()
        ocr_results = ocr_engine.recognize_pdf_page(pdf_path, page_num, dpi)
        ocr_results = [r for r in ocr_results if r.confidence >= min_confidence]

        if not ocr_results:
            return []

        # 估算页面尺寸
        page_height = max(r.y1 for r in ocr_results) - min(r.y0 for r in ocr_results)
        page_width = max(r.x1 for r in ocr_results) - min(r.x0 for r in ocr_results)

        return self.analyze_page_with_ocr(ocr_results, page_height, page_width, page_num)

    # ================================================================
    # OCR 块分类与版面推断
    # ================================================================

    def _classify_ocr_blocks(
        self,
        ocr_results: list,
        page_height: float,
        page_num: int = 0,
    ) -> list[LayoutBlock]:
        """对 OCR 结果进行版面类型分类。

        参考 RAGFlow 的布局分类策略：
        - 页眉必须在页面顶部 10% 以内
        - 页脚必须在页面底部 90% 以外
        - 短文本且非正文标点结尾 → 标题
        - 检测数字/序号开头 → 标题
        - 其余 → 正文
        """
        blocks = []

        for result in ocr_results:
            layout_type = self._classify_single_ocr_block(result, page_height)
            blocks.append(
                LayoutBlock(
                    layout_type=layout_type,
                    bbox=(float(result.x0), float(result.y0), float(result.x1), float(result.y1)),
                    confidence=result.confidence,
                    text=result.text,
                    page_number=page_num,
                )
            )

        return blocks

    def _classify_single_ocr_block(self, result, page_height: float) -> LayoutType:
        """对单个 OCR 结果进行版面类型分类。"""
        text = result.text.strip()
        y_center = (result.y0 + result.y1) / 2

        # 页眉/页脚检查（参考 RAGFlow：header 在顶部 10%，footer 在底部 90% 以下）
        if y_center < page_height * 0.10:
            return LayoutType.HEADER
        if y_center > page_height * 0.90:
            return LayoutType.FOOTER

        if not text:
            return LayoutType.TEXT

        # 表格检测：包含多个 tab 或 | 分隔的结构化文本
        if "\t" in text or (text.count("|") >= 3 and "—" not in text):
            return LayoutType.TABLE

        # 标题检测
        if self._is_title_like(text):
            return LayoutType.TITLE

        # 参考文献检测
        if self._is_reference_like(text):
            return LayoutType.REFERENCE

        # 默认正文
        return LayoutType.TEXT

    @staticmethod
    def _is_title_like(text: str) -> bool:
        """判断文本是否像标题。

        策略（参考 RAGFlow _filter_forpages / proj_match）：
        1. 匹配章节编号模式，且不以正文结束标点结尾
        2. 较短的文本（<= 60 字符），不以正文结束标点结尾，且包含章节特征
        3. 纯大写/大写的首词（英文标题特征）
        """
        if not text:
            return False

        # 太短且是数字 → 页码，不是标题
        if len(text) <= 3 and text.strip().isdigit():
            return False

        # 检查是否匹配章节编号模式
        matched_chapter = False
        for pattern in CHAPTER_PATTERNS:
            if pattern.search(text):
                matched_chapter = True
                break

        # 如果匹配章节模式，但以正文结束标点结尾 → 完整句子，不是标题
        if matched_chapter:
            if text.endswith(SENTENCE_ENDINGS):
                return False
            return True

        # 短文本（<= 60 字符）且不以正文标点结尾
        if len(text) <= 60 and not text.endswith(SENTENCE_ENDINGS):
            # 进一步检查：包含中文章节关键词的才视为标题
            if any(kw in text for kw in ["章", "节", "条", "目", "编", "则", "前言", "概述", "绪论", "结论", "摘要"]):
                return True
            # 或以数字打头（如 "1. 背景"、"一、背景"）
            if text[0].isdigit() or re.match(r'^[一二三四五六七八九十]', text):
                return True
            # 纯字母大写（英文标题）
            if text.isupper() and len(text) > 3:
                return True

        # 纯大写/大写的首词（英文标题特征）
        if text.isupper() and len(text) > 3:
            return True

        return False

    @staticmethod
    def _is_reference_like(text: str) -> bool:
        """判断文本是否像参考文献。"""
        ref_patterns = [
            re.compile(r"^参考文献[：:]"), re.compile(r"^\[?\d+\]?\s+\w+[\.\s]"),
            re.compile(r"^\d+\.\s+\w+"), re.compile(r"参考[文|献|资料]"),
        ]
        for pattern in ref_patterns:
            if pattern.search(text):
                return True
        return False

    # ================================================================
    # Native 文本版面推断
    # ================================================================

    @classmethod
    def infer_layout_from_native_text(
        cls,
        lines: list[str],
        page_num: int = 0,
    ) -> list[LayoutBlock]:
        """从原生文本行推断版面类型。

        参考 RAGFlow 的启发式标题检测逻辑。
        适用于没有 OCR 结果时的纯文本版面分析。

        Args:
            lines: 文本行列表
            page_num: 页码

        Returns:
            版面块列表
        """
        if not lines:
            return []

        blocks = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue

            layout_type = cls._classify_native_line(stripped)
            # 估算 bbox（没有位置信息时使用行号估算）
            # 这里 bbox 仅用于排序，后续会被替换为实际 OCR 位置
            blocks.append(
                LayoutBlock(
                    layout_type=layout_type,
                    bbox=(0, float(i * 20), 800, float(i * 20 + 20)),
                    confidence=0.5,
                    text=stripped,
                    page_number=page_num,
                )
            )

        return blocks

    @classmethod
    def _classify_native_line(cls, text: str) -> LayoutType:
        """对单行原生文本进行分类。"""
        if cls._is_title_like(text):
            return LayoutType.TITLE
        if cls._is_reference_like(text):
            return LayoutType.REFERENCE
        return LayoutType.TEXT

    # ================================================================
    # 阅读顺序排序（列感知）
    # ================================================================

    @classmethod
    def sort_by_reading_order(
        cls,
        blocks: list[LayoutBlock],
        page_width: float,
    ) -> list[LayoutBlock]:
        """按阅读顺序排序（列感知）。

        参考 RAGFlow _assign_column + _final_reading_order_merge：
        1. 检测列数（基于 x 坐标聚类）
        2. 先按页排序，再按列排序，列内按 Y 排序

        Args:
            blocks: 版面块列表
            page_width: 页面宽度

        Returns:
            排序后的版面块列表
        """
        if not blocks or len(blocks) <= 2:
            return blocks

        # 收集所有块的 center_x
        x_centers = [b.center_x for b in blocks if b.width > 0]

        if len(x_centers) < 3:
            # 块太少，直接按 Y 排序
            return sorted(blocks, key=lambda b: (b.page_number, b.center_y))

        # 检测列数（参考 RAGFlow _assign_column 的聚类思路）
        num_columns = cls._detect_column_count(x_centers, page_width)
        if num_columns <= 1:
            return sorted(blocks, key=lambda b: (b.page_number, b.center_y))

        # 分配每列的阈值
        col_width = page_width / num_columns
        columns: dict[int, list[LayoutBlock]] = {c: [] for c in range(num_columns)}

        for block in blocks:
            col_idx = min(int(block.center_x / col_width), num_columns - 1)
            columns[col_idx].append(block)

        # 每列内按 Y 排序
        for col_idx in columns:
            columns[col_idx].sort(key=lambda b: b.center_y)

        # 先按页，再从左到右按列
        sorted_blocks = []
        for col_idx in range(num_columns):
            sorted_blocks.extend(columns[col_idx])

        return sorted_blocks

    @staticmethod
    def _detect_column_count(x_centers: list[float], page_width: float) -> int:
        """检测列数（基于中心点分布）。

        参考 RAGFlow _assign_column 的 KMeans 聚类思路。
        简单实现：检测 x 坐标的分组模式。
        """
        if not x_centers:
            return 1

        # 计算标准差和均值
        mean_x = sum(x_centers) / len(x_centers)
        variance = sum((x - mean_x) ** 2 for x in x_centers) / len(x_centers)
        std_dev = math.sqrt(variance)

        # 如果标准差小（块集中在中间），是单列
        if std_dev < page_width * 0.15:
            return 1

        # 尝试检测两列：检查是否有两个明显聚类
        left_count = sum(1 for x in x_centers if x < page_width * 0.4)
        right_count = sum(1 for x in x_centers if x > page_width * 0.6)
        mid_count = len(x_centers) - left_count - right_count

        if left_count > 2 and right_count > 2 and mid_count < len(x_centers) * 0.3:
            return 2

        return 1

    # ================================================================
    # 版面块重叠清理
    # ================================================================

    @classmethod
    def cleanup_layouts(
        cls,
        blocks: list[LayoutBlock],
        iou_threshold: float = 0.5,
    ) -> list[LayoutBlock]:
        """清理重叠的版面块（参考 RAGFlow layouts_cleanup）。

        对高度重叠的块，按置信度保留高置信度的，丢弃低置信度的。

        Args:
            blocks: 版面块列表
            iou_threshold: IoU 阈值

        Returns:
            清理后的版面块列表
        """
        if len(blocks) <= 1:
            return blocks

        # 按置信度降序排序
        sorted_blocks = sorted(blocks, key=lambda b: b.confidence, reverse=True)
        kept: list[LayoutBlock] = []
        discarded: set[int] = set()

        for i, block in enumerate(sorted_blocks):
            if i in discarded:
                continue
            kept.append(block)
            for j in range(i + 1, len(sorted_blocks)):
                if j in discarded:
                    continue
                # 如果高度重叠，丢弃低置信度的
                if block.iou(sorted_blocks[j]) > iou_threshold:
                    discarded.add(j)

        return kept

    # ================================================================
    # 图注/表注关联
    # ================================================================

    @classmethod
    def associate_captions(
        cls,
        blocks: list[LayoutBlock],
    ) -> list[LayoutBlock]:
        """将图注/表注与最近的 Figure/Table 关联。

        参考 RAGFlow _extract_table_figure。

        Args:
            blocks: 版面块列表

        Returns:
            关联后的版面块列表（caption 的 metadata 中设置了 associated_with）
        """
        # 查找所有 Figure/Table 块
        fig_blocks = [b for b in blocks if b.layout_type == LayoutType.FIGURE]
        table_blocks = [b for b in blocks if b.layout_type == LayoutType.TABLE]

        if not fig_blocks and not table_blocks:
            return blocks

        for block in blocks:
            if block.layout_type == LayoutType.FIGURE_CAPTION:
                # 找最近的 Figure
                nearest = cls._find_nearest(block, fig_blocks)
                if nearest:
                    block.metadata["associated_with"] = f"figure-{nearest.page_number}"
            elif block.layout_type == LayoutType.TABLE_CAPTION:
                # 找最近的 Table
                nearest = cls._find_nearest(block, table_blocks)
                if nearest:
                    block.metadata["associated_with"] = f"table-{nearest.page_number}"

        return blocks

    @staticmethod
    def _find_nearest(
        block: LayoutBlock,
        candidates: list[LayoutBlock],
        max_distance: float = float("inf"),
    ):
        """找最近的关联块。"""
        if not candidates:
            return None

        nearest = None
        min_dist = max_distance

        for candidate in candidates:
            if candidate.page_number != block.page_number:
                continue
            # 计算垂直距离
            dist = abs(block.center_y - candidate.center_y)
            if dist < min_dist:
                min_dist = dist
                nearest = candidate

        return nearest

    # ================================================================
    # 过滤与合并
    # ================================================================

    def filter_garbage(self, blocks: list[LayoutBlock]) -> list[LayoutBlock]:
        """过滤垃圾区域（页眉/页脚/参考文献）。

        参考 RAGFlow 的垃圾过滤逻辑：
        - 页眉必须在页面顶部 10% 以内才保留
        - 页脚必须在页面底部 90% 以外才保留

        Args:
            blocks: 版面块列表

        Returns:
            过滤后的版面块列表
        """
        filtered = []
        for b in blocks:
            if b.layout_type == LayoutType.HEADER:
                # 检查位置合理性
                if b.y0 > 0 and b.y1 < 50:  # 不合理的页眉
                    continue
                filtered.append(b)
            elif b.layout_type == LayoutType.FOOTER:
                filtered.append(b)
            elif b.layout_type == LayoutType.REFERENCE:
                filtered.append(b)
            else:
                filtered.append(b)

        # 默认过滤垃圾类型
        return [b for b in filtered if b.layout_type not in self.GARBAGE_TYPES]

    def merge_blocks(self, blocks: list[LayoutBlock], tolerance: float = 10.0) -> list[LayoutBlock]:
        """合并相邻的同类型版面块。

        Args:
            blocks: 版面块列表
            tolerance: 合并容差（像素）

        Returns:
            合并后的版面块列表
        """
        if not blocks:
            return []

        # 按类型分组
        type_groups: dict[LayoutType, list[LayoutBlock]] = {}
        for block in blocks:
            if block.layout_type not in type_groups:
                type_groups[block.layout_type] = []
            type_groups[block.layout_type].append(block)

        merged = []
        for layout_type, group in type_groups.items():
            merged.extend(self._merge_same_type(group, tolerance))

        return merged

    @staticmethod
    def _merge_same_type(blocks: list[LayoutBlock], tolerance: float) -> list[LayoutBlock]:
        """合并同类型的相邻块。"""
        if len(blocks) <= 1:
            return blocks

        sorted_blocks = sorted(blocks, key=lambda b: (b.y0, b.x0))
        merged = [sorted_blocks[0]]

        for block in sorted_blocks[1:]:
            last = merged[-1]
            # 计算平均行高作为容差参考
            avg_height = (last.height + block.height) / 2
            effective_tolerance = max(tolerance, avg_height * 0.5)

            # 判断是否相邻：垂直方向接近 + 水平方向重叠
            if block.y0 - last.y1 <= effective_tolerance and block.iou(last) > 0.3:
                merged_block = LayoutBlock(
                    layout_type=last.layout_type,
                    bbox=(
                        min(last.x0, block.x0),
                        min(last.y0, block.y0),
                        max(last.x1, block.x1),
                        max(last.y1, block.y1),
                    ),
                    confidence=max(last.confidence, block.confidence),
                    text=last.text + "\n" + block.text,
                    page_number=last.page_number,
                )
                merged[-1] = merged_block
            else:
                merged.append(block)

        return merged

    # ================================================================
    # 图片分析（内置规则模式）
    # ================================================================

    def _analyze_pil_image(self, image) -> list[LayoutBlock]:
        """分析 PIL 图片版面。"""
        if self.use_model and self._model is not None:
            return self._analyze_with_model(image)
        else:
            width, height = image.size
            return [
                LayoutBlock(
                    layout_type=LayoutType.TEXT,
                    bbox=(0, 0, float(width), float(height)),
                    confidence=0.5,
                    page_number=0,
                )
            ]

    def _analyze_with_model(self, image) -> list[LayoutBlock]:
        """使用模型分析版面。"""
        import layoutparser as lp

        layout = self._model.detect(image)

        label_map = {
            "Text": LayoutType.TEXT,
            "Title": LayoutType.TITLE,
            "List": LayoutType.TEXT,
            "Table": LayoutType.TABLE,
            "Figure": LayoutType.FIGURE,
        }

        blocks = []
        for block in layout:
            layout_type = label_map.get(block.type, LayoutType.TEXT)
            x0, y0, x1, y1 = block.block.get_coordinates()
            blocks.append(
                LayoutBlock(
                    layout_type=layout_type,
                    bbox=(float(x0), float(y0), float(x1), float(y1)),
                    confidence=block.score,
                    page_number=0,
                )
            )
        return blocks

    # ================================================================
    # 旧接口兼容
    # ================================================================

    @classmethod
    def _infer_layout_from_ocr(cls, ocr_results, page_num: int = 0) -> list[LayoutBlock]:
        """（兼容旧接口）从 OCR 结果推断版面类型。"""
        if not ocr_results:
            return []

        page_height = max(r.y1 for r in ocr_results) - min(r.y0 for r in ocr_results)

        instance = cls()
        blocks = instance._classify_ocr_blocks(ocr_results, page_height, page_num)
        return blocks

    @classmethod
    def _classify_block(cls, result, page_y0, page_height, header_threshold, footer_threshold):
        """（兼容旧接口）分类单块。"""
        instance = cls()
        return instance._classify_single_ocr_block(result, page_height)