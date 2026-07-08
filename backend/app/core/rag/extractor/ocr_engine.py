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
        return min(p[0] for p in self.bbox) if self.bbox else 0

    @property
    def y0(self) -> int:
        return min(p[1] for p in self.bbox) if self.bbox else 0

    @property
    def x1(self) -> int:
        return max(p[0] for p in self.bbox) if self.bbox else 0

    @property
    def y1(self) -> int:
        return max(p[1] for p in self.bbox) if self.bbox else 0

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
        """懒加载 PaddleOCR 实例。

        修复：self._ocr = False 时（标记不可用），原代码 return self._ocr
        会返回 False（truthy），导致调用方误判为可用。
        """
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
        return self._ocr if self._ocr is not False else None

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
        或者 None (无文字)
        """
        if not result:
            return []

        # PaddleOCR 可能返回 [[...]] 或直接返回 []
        if isinstance(result, list) and len(result) > 0:
            if result[0] is None:
                return []
            lines = result[0] if isinstance(result[0], list) else result
        else:
            return []

        ocr_results = []
        for line in lines:
            try:
                if not line or len(line) < 2:
                    continue
                bbox = line[0]
                text_confidence = line[1]
                # 处理 (text, confidence) 元组或列表
                if isinstance(text_confidence, (list, tuple)) and len(text_confidence) >= 2:
                    text, confidence = text_confidence[0], text_confidence[1]
                else:
                    continue
                # Convert bbox to list of tuples
                bbox_tuples = [tuple(point) for point in bbox]
                ocr_results.append(OcrResult(text=str(text), confidence=float(confidence), bbox=bbox_tuples))
            except (IndexError, ValueError, TypeError) as e:
                logger.warning("Failed to parse OCR result line: %s, error: %s", line, e)
                continue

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


# 全局 OCR 实例缓存（按语言隔离，修复语言参数锁定问题）
_global_ocr_engines: dict[str, OcrEngine] = {}


def get_ocr_engine(lang: str = "ch") -> OcrEngine:
    """获取全局 OCR 引擎实例（按语言隔离）。

    Args:
        lang: 识别语言

    Returns:
        OcrEngine 实例
    """
    if lang not in _global_ocr_engines:
        _global_ocr_engines[lang] = OcrEngine(lang=lang)
    return _global_ocr_engines[lang]
