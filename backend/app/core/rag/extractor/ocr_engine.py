"""OCR 引擎 - 基于 PaddleOCR 的中文/英文文字识别。

参考 RAGFlow deepdoc/vision/ocr.py 设计，提供：
1. 文本检测（DB 算法）
2. 文字识别（CRNN）
3. 版面分析辅助 OCR
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("rag.extractor.ocr")


class OcrResult:
    """OCR 识别结果。"""

    def __init__(self, text: str, confidence: float, bbox: list[tuple[int, int]]):
        self.text = text
        self.confidence = confidence
        self.bbox = bbox  # 四点坐标 [(x0,y0), (x1,y1), (x2,y2), (x3,y3)]

    @property
    def x0(self) -> int:
        return min(p[0] for p in self.bbox)

    @property
    def y0(self) -> int:
        return min(p[1] for p in self.bbox)

    @property
    def x1(self) -> int:
        return max(p[0] for p in self.bbox)

    @property
    def y1(self) -> int:
        return max(p[1] for p in self.bbox)

    def __repr__(self) -> str:
        return f"OcrResult(text={self.text!r}, confidence={self.confidence:.2f})"


class OcrEngine:
    """OCR 引擎 - 封装 PaddleOCR。

    支持中英文文字检测与识别，可从图片/PDF 页面提取文字。
    """

    def __init__(
        self,
        lang: str = "ch",
        use_angle_cls: bool = True,
        use_gpu: bool = False,
        show_log: bool = False,
    ):
        """初始化 OCR 引擎。

        Args:
            lang: 识别语言，'ch'(中文), 'en'(英文), 'ch_en'(中英文混合)
            use_angle_cls: 是否使用文字方向分类
            use_gpu: 是否使用 GPU
            show_log: 是否显示 PaddleOCR 日志
        """
        self.lang = lang
        self.use_angle_cls = use_angle_cls
        self._ocr = None
        self._init_kwargs = {
            "use_angle_cls": use_angle_cls,
            "use_gpu": use_gpu,
            "show_log": show_log,
            "lang": lang,
        }

    def _get_ocr(self):
        """懒加载 PaddleOCR 实例。"""
        if self._ocr is None:
            try:
                from paddleocr import PaddleOCR

                self._ocr = PaddleOCR(**self._init_kwargs)
                logger.info("PaddleOCR initialized successfully (lang=%s)", self.lang)
            except ImportError:
                logger.warning(
                    "PaddleOCR not installed. Install with: pip install paddlepaddle paddleocr. "
                    "OCR features will be unavailable."
                )
                self._ocr = False  # Mark as unavailable
            except Exception as e:
                logger.error("Failed to initialize PaddleOCR: %s", e)
                self._ocr = False
        return self._ocr if self._ocr else None

    def recognize_image(self, image_path: str | Path) -> list[OcrResult]:
        """识别图片中的文字。

        Args:
            image_path: 图片路径

        Returns:
            OCR 结果列表
        """
        ocr = self._get_ocr()
        if ocr is None:
            logger.warning("OCR engine not available, returning empty result")
            return []

        result = ocr.ocr(str(image_path), cls=self.use_angle_cls)
        return self._parse_result(result)

    def recognize_from_array(self, image_array) -> list[OcrResult]:
        """从 numpy 数组识别文字。

        Args:
            image_array: numpy 图像数组 (H, W, C)

        Returns:
            OCR 结果列表
        """
        ocr = self._get_ocr()
        if ocr is None:
            return []

        result = ocr.ocr(image_array, cls=self.use_angle_cls)
        return self._parse_result(result)

    def recognize_pdf_page(self, pdf_path: str | Path, page_num: int = 0, dpi: int = 200) -> list[OcrResult]:
        """识别 PDF 指定页面的文字。

        Args:
            pdf_path: PDF 文件路径
            page_num: 页码（从 0 开始）
            dpi: 渲染 DPI

        Returns:
            OCR 结果列表
        """
        import fitz  # PyMuPDF

        doc = fitz.open(str(pdf_path))
        if page_num >= len(doc):
            logger.warning("Page %d out of range (total %d pages)", page_num, len(doc))
            doc.close()
            return []

        page = doc[page_num]
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = page.get_pixmap(matrix=mat)
        import numpy as np

        img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        doc.close()

        return self.recognize_from_array(img_array)

    @staticmethod
    def _parse_result(result: list | None) -> list[OcrResult]:
        """解析 PaddleOCR 输出。

        PaddleOCR 输出格式:
        [[
            [bbox, (text, confidence)],
            [bbox, (text, confidence)],
            ...
        ]]
        """
        if not result or not result[0]:
            return []

        ocr_results = []
        for line in result[0]:
            bbox = line[0]
            text, confidence = line[1]
            # Convert bbox to list of tuples
            bbox_tuples = [tuple(point) for point in bbox]
            ocr_results.append(OcrResult(text=str(text), confidence=float(confidence), bbox=bbox_tuples))

        return ocr_results

    def extract_text(self, image_path: str | Path, min_confidence: float = 0.5) -> str:
        """提取图片文字，返回纯文本。

        Args:
            image_path: 图片路径
            min_confidence: 最低置信度阈值

        Returns:
            提取的纯文本
        """
        results = self.recognize_image(image_path)
        texts = [r.text for r in results if r.confidence >= min_confidence]
        # 按 y 坐标排序（从上到下）
        return "\n".join(texts)

    def is_available(self) -> bool:
        """检查 OCR 引擎是否可用。"""
        return self._get_ocr() is not None


# 全局 OCR 实例（懒加载）
_global_ocr_engine: OcrEngine | None = None


def get_ocr_engine(lang: str = "ch") -> OcrEngine:
    """获取全局 OCR 引擎实例。

    Args:
        lang: 识别语言

    Returns:
        OcrEngine 实例
    """
    global _global_ocr_engine
    if _global_ocr_engine is None:
        _global_ocr_engine = OcrEngine(lang=lang)
    return _global_ocr_engine
