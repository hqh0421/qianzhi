"""版面分析模块 - 识别 PDF/图片中的版面元素类型。

参考 RAGFlow deepdoc/vision/layout_recognizer.py 设计，提供：
1. 文本区域检测
2. 标题检测
3. 表格区域检测
4. 图片区域检测
5. 页眉页脚检测
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("rag.extractor.layout")


class LayoutType(str, Enum):
    """版面元素类型。"""

    TEXT = "text"
    TITLE = "title"
    TABLE = "table"
    FIGURE = "figure"
    FIGURE_CAPTION = "figure_caption"
    TABLE_CAPTION = "table_caption"
    HEADER = "header"
    FOOTER = "footer"
    REFERENCE = "reference"
    EQUATION = "equation"


@dataclass
class LayoutBlock:
    """版面块。"""

    layout_type: LayoutType
    bbox: tuple[float, float, float, float]  # (x0, y0, x1, y1)
    confidence: float = 0.0
    text: str = ""
    page_number: int = 0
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

    def overlaps_with(self, other: "LayoutBlock", threshold: float = 0.5) -> bool:
        """判断与另一个块是否有重叠。

        Args:
            other: 另一个版面块
            threshold: 重叠度阈值（IoU）

        Returns:
            是否有重叠
        """
        x_left = max(self.x0, other.x0)
        y_top = max(self.y0, other.y0)
        x_right = min(self.x1, other.x1)
        y_bottom = min(self.y1, other.y1)

        if x_right < x_left or y_bottom < y_top:
            return False

        intersection = (x_right - x_left) * (y_bottom - y_top)
        min_area = min(self.area, other.area)

        if min_area == 0:
            return False

        return intersection / min_area > threshold


class LayoutAnalyzer:
    """版面分析器 - 基于 LayoutParser / 规则识别版面元素。

    提供两种模式：
    1. 模型模式：使用预训练版面分析模型（需要 layoutparser）
    2. 规则模式：基于文本特征和位置的启发式规则（默认）
    """

    # 垃圾区域类型（通常忽略）
    GARBAGE_TYPES = {LayoutType.FOOTER, LayoutType.HEADER, LayoutType.REFERENCE}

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

            # 使用预训练的 PubLayNet 模型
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

    def analyze_image(self, image_path: str | Path) -> list[LayoutBlock]:
        """分析图片版面。

        Args:
            image_path: 图片路径

        Returns:
            版面块列表
        """
        from PIL import Image

        image = Image.open(str(image_path))
        return self._analyze_pil_image(image)

    def analyze_pdf_page(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
        dpi: int = 200,
    ) -> list[LayoutBlock]:
        """分析 PDF 指定页面板面。

        Args:
            pdf_path: PDF 文件路径
            page_num: 页码（从 0 开始）
            dpi: 渲染 DPI

        Returns:
            版面块列表
        """
        import fitz  # PyMuPDF
        from PIL import Image

        doc = fitz.open(str(pdf_path))
        if page_num >= len(doc):
            logger.warning("Page %d out of range", page_num)
            doc.close()
            return []

        page = doc[page_num]
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = page.get_pixmap(matrix=mat)

        # 转换为 PIL Image
        import numpy as np

        img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        image = Image.fromarray(img_array)
        doc.close()

        blocks = self._analyze_pil_image(image)
        # 设置页码
        for block in blocks:
            block.page_number = page_num
        return blocks

    def _analyze_pil_image(self, image) -> list[LayoutBlock]:
        """分析 PIL 图片版面。

        Args:
            image: PIL Image 对象

        Returns:
            版面块列表
        """
        if self.use_model and self._model is not None:
            return self._analyze_with_model(image)
        else:
            return self._analyze_with_rules(image)

    def _analyze_with_model(self, image) -> list[LayoutBlock]:
        """使用模型分析版面。

        Args:
            image: PIL Image 对象

        Returns:
            版面块列表
        """
        import layoutparser as lp

        layout = self._model.detect(image)

        # 模型标签映射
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

    def _analyze_with_rules(self, image) -> list[LayoutBlock]:
        """使用规则分析版面（基于图片特征）。

        Args:
            image: PIL Image 对象

        Returns:
            版面块列表（基于整个图片作为文本区域）
        """
        # 规则模式：将整个图片识别为文本区域
        # 详细版面分析需要结合 OCR + 文本特征
        width, height = image.size
        return [
            LayoutBlock(
                layout_type=LayoutType.TEXT,
                bbox=(0, 0, float(width), float(height)),
                confidence=0.5,
                page_number=0,
            )
        ]

    def analyze_pdf_with_ocr(
        self,
        pdf_path: str | Path,
        page_num: int = 0,
        dpi: int = 200,
        min_confidence: float = 0.5,
    ) -> list[LayoutBlock]:
        """结合 OCR 进行 PDF 版面分析。

        这是推荐的使用方式，OCR 提供文字位置和置信度，
        结合规则推断版面类型。

        Args:
            pdf_path: PDF 文件路径
            page_num: 页码
            dpi: 渲染 DPI
            min_confidence: 最低置信度

        Returns:
            版面块列表
        """
        from app.core.rag.extractor.ocr_engine import get_ocr_engine

        ocr_engine = get_ocr_engine()
        ocr_results = ocr_engine.recognize_pdf_page(pdf_path, page_num, dpi)

        # 过滤低置信度结果
        ocr_results = [r for r in ocr_results if r.confidence >= min_confidence]

        if not ocr_results:
            return []

        # 根据 OCR 结果推断版面类型
        blocks = self._infer_layout_from_ocr(ocr_results, page_num)
        return blocks

    @classmethod
    def _infer_layout_from_ocr(
        cls,
        ocr_results,
        page_num: int = 0,
    ) -> list[LayoutBlock]:
        """从 OCR 结果推断版面类型。

        基于以下规则：
        1. 位于页面顶部/底部的短文本 -> 页眉/页脚
        2. 短而居中且字体可能较大的文本 -> 标题
        3. 包含大量结构化数据的区域 -> 表格
        4. 其他 -> 普通文本

        Args:
            ocr_results: OCR 结果列表
            page_num: 页码

        Returns:
            版面块列表
        """
        if not ocr_results:
            return []

        # 估算页面尺寸（基于 OCR 边界框）
        page_x0 = min(r.x0 for r in ocr_results)
        page_y0 = min(r.y0 for r in ocr_results)
        page_x1 = max(r.x1 for r in ocr_results)
        page_y1 = max(r.y1 for r in ocr_results)
        page_height = page_y1 - page_y0

        # 定义页眉页脚区域（页面顶部/底部 10%）
        header_threshold = page_height * 0.1
        footer_threshold = page_height * 0.9

        blocks = []
        for result in ocr_results:
            layout_type = cls._classify_block(result, page_y0, page_height, header_threshold, footer_threshold)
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

    @classmethod
    def _classify_block(
        cls,
        result,
        page_y0: float,
        page_height: float,
        header_threshold: float,
        footer_threshold: float,
    ) -> LayoutType:
        """分类版面块类型。

        Args:
            result: OCR 结果
            page_y0: 页面起始 y 坐标
            page_height: 页面高度
            header_threshold: 页眉阈值
            footer_threshold: 页脚阈值

        Returns:
            版面类型
        """
        text = result.text.strip()
        y_center = (result.y0 + result.y1) / 2 - page_y0

        # 页眉/页脚判断
        if y_center < header_threshold:
            return LayoutType.HEADER
        if y_center > footer_threshold:
            return LayoutType.FOOTER

        # 标题判断：短文本，通常不超过 50 字符
        if len(text) <= 50 and not text.endswith(("。", ".", "，", ",", "；", ";")):
            return LayoutType.TITLE

        # 默认文本
        return LayoutType.TEXT

    def filter_garbage(self, blocks: list[LayoutBlock]) -> list[LayoutBlock]:
        """过滤垃圾区域（页眉/页脚/参考文献）。

        Args:
            blocks: 版面块列表

        Returns:
            过滤后的版面块列表
        """
        return [b for b in blocks if b.layout_type not in self.GARBAGE_TYPES]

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
        """合并同类型的相邻块。

        Args:
            blocks: 同类型版面块列表
            tolerance: 合并容差

        Returns:
            合并后的版面块列表
        """
        if len(blocks) <= 1:
            return blocks

        # 按 y 坐标排序
        sorted_blocks = sorted(blocks, key=lambda b: b.y0)
        merged = [sorted_blocks[0]]

        for block in sorted_blocks[1:]:
            last = merged[-1]
            # 判断是否相邻
            if block.y0 - last.y1 <= tolerance and abs(block.x0 - last.x0) <= tolerance:
                # 合并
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
