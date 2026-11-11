"""OCR 引擎 - 基于 PaddleOCR Docker 服务的 HTTP 客户端。

原先直接导入 paddleocr Python 包，现在通过 Docker 部署的独立 OCR
REST API 服务进行文字识别，避免在应用容器内安装庞大的推理依赖。

服务镜像：自建 backend/runtimes/ocr_service（RapidOCR / ONNXRuntime CPU），
协议与原 blazordevlab/paddleocrapi 保持一致；该上游镜像层损坏后不再使用。
API 端点（由 docker-compose 中的 paddleocr 服务提供）：
  POST /ocr/predict-by-file     - 上传图片文件识别
  POST /ocr/predict-by-base64   - base64 编码图片识别
  GET  /ocr/predict-by-path     - 本地路径识别
"""

from __future__ import annotations

import io
from pathlib import Path

import httpx

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.ocr")

# OCR 服务地址
OCR_SERVICE_URL = settings.ocr_service_url
OCR_TIMEOUT = 120.0  # OCR 识别超时（秒）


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
    """OCR 引擎 - 通过 HTTP 调用 Docker PaddleOCR 服务。

    支持中英文文字检测与识别，可从图片/PDF 页面提取文字。
    替代原有的直接 PaddleOCR Python 导入方式。
    """

    def __init__(
        self,
        lang: str = "ch",
        use_angle_cls: bool = True,
        service_url: str | None = None,
    ):
        """初始化 OCR 引擎。

        Args:
            lang: 识别语言，'ch'(中文), 'en'(英文)
            use_angle_cls: 是否使用文字方向分类
            service_url: OCR 服务地址，默认从配置读取
        """
        self.lang = lang
        self.use_angle_cls = use_angle_cls
        self._service_url = (service_url or OCR_SERVICE_URL).rstrip("/")
        self._available: bool | None = None  # None = 未检测

    def _check_available(self) -> bool:
        """检查 OCR 服务是否可用。

        成功（200）会永久缓存；失败会重试最多 3 次（间隔 3 秒），
        避免 PaddleOCR 启动时模型下载中产生的 502 被误判为永久不可用。
        """
        if self._available is True:
            return True

        import time as _time

        for attempt in range(1, 6):
            try:
                with httpx.Client(timeout=5.0, transport=httpx.HTTPTransport()) as client:
                    resp = client.get(f"{self._service_url}/docs")
                    if resp.status_code == 200:
                        self._available = True
                        logger.info("PaddleOCR service available at %s", self._service_url)
                        return True
                    else:
                        logger.warning(
                            "PaddleOCR service returned status %d (attempt %d/5)",
                            resp.status_code,
                            attempt,
                        )
            except Exception as e:
                logger.warning(
                    "PaddleOCR service not available at %s: %s (attempt %d/5)",
                    self._service_url,
                    e,
                    attempt,
                )

            if attempt < 5:
                _time.sleep(5)

        return False

    def _call_ocr_api(self, image_bytes: bytes, filename: str = "image.png") -> list[OcrResult]:
        """调用 OCR 服务的 /ocr/predict-by-file 接口。

        Args:
            image_bytes: 图片二进制数据
            filename: 文件名（用于后缀判断）

        Returns:
            OCR 结果列表
        """
        if not self._check_available():
            return []

        try:
            with httpx.Client(timeout=OCR_TIMEOUT, transport=httpx.HTTPTransport()) as client:
                files = {"file": (filename, image_bytes, "image/png")}
                resp = client.post(
                    f"{self._service_url}/ocr/predict-by-file",
                    files=files,
                )
                resp.raise_for_status()
                result = resp.json()
        except httpx.TimeoutException:
            logger.error("OCR service timeout (>%.0fs)", OCR_TIMEOUT)
            return []
        except httpx.HTTPStatusError as e:
            logger.error("OCR service HTTP error: %s", e)
            return []
        except Exception as e:
            logger.error("OCR service call failed: %s", e)
            return []

        return self._parse_api_response(result)

    @staticmethod
    def _parse_api_response(response: dict) -> list[OcrResult]:
        """解析预构建镜像的 API 响应。

        OCR 服务的统一响应格式（沿用原 PaddleOCR FastAPI 协议）:
        {
            "resultcode": 200,
            "message": "Success",
            "data": [
                [  # page 0
                    [  # text block 0
                        [[x1,y1],[x2,y2],[x3,y3],[x4,y4]],  # bbox 4 个角
                        ["识别的文本", 置信度]               # [text, confidence]
                    ]
                ]
            ]
        }
        """
        if not isinstance(response, dict):
            logger.warning("OCR API response is not a dict: %s", type(response))
            return []

        if response.get("resultcode") != 200:
            logger.warning("OCR API returned error: %s", response.get("message"))
            return []

        pages = response.get("data", [])
        if not pages or not isinstance(pages, list):
            return []

        ocr_results = []
        for page in pages:
            if not isinstance(page, list):
                continue
            for block in page:
                if not isinstance(block, list) or len(block) < 2:
                    continue

                bbox_raw, text_info = block[0], block[1]

                # 提取文本和置信度
                text = ""
                confidence = 1.0
                if isinstance(text_info, list) and len(text_info) >= 1:
                    text = str(text_info[0]) if text_info[0] is not None else ""
                    if len(text_info) >= 2 and text_info[1] is not None:
                        confidence = float(text_info[1])

                if not text.strip():
                    continue

                # 解析 bbox
                try:
                    bbox = [tuple(int(v) for v in point) for point in bbox_raw]
                    ocr_results.append(
                        OcrResult(
                            text=text,
                            confidence=confidence,
                            bbox=bbox,
                        )
                    )
                except (ValueError, TypeError) as e:
                    logger.warning(
                        "Failed to parse OCR result item: %s, error: %s",
                        {"text": text, "bbox": bbox_raw},
                        e,
                    )

        return ocr_results

    def recognize_image(self, image_path: str | Path) -> list[OcrResult]:
        """识别图片中的文字。

        Args:
            image_path: 图片路径

        Returns:
            OCR 结果列表
        """
        try:
            with open(image_path, "rb") as f:
                image_bytes = f.read()
            filename = Path(image_path).name or "image.png"
            return self._call_ocr_api(image_bytes, filename=filename)
        except OSError as e:
            logger.error("Failed to read image file %s: %s", image_path, e)
            return []

    def recognize_from_array(self, image_array) -> list[OcrResult]:
        """从 numpy 数组识别文字。

        将 numpy 数组编码为 PNG 字节流后发送给 OCR 服务。

        Args:
            image_array: numpy 图像数组 (H, W, C)

        Returns:
            OCR 结果列表
        """
        try:
            import numpy as np
            from PIL import Image

            # 确保数组是 uint8 类型
            if image_array.dtype != np.uint8:
                image_array = image_array.astype(np.uint8)

            # 如果数组是 2D（灰度图），转为 3 通道
            if image_array.ndim == 2:
                image_array = np.stack([image_array] * 3, axis=-1)

            img = Image.fromarray(image_array)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            image_bytes = buf.read()
        except ImportError as e:
            logger.error("Missing dependency for array conversion: %s", e)
            return []
        except Exception as e:
            logger.error("Failed to convert array to image: %s", e)
            return []

        return self._call_ocr_api(image_bytes, filename="array.png")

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
        return self._check_available()


# 全局 OCR 实例缓存（按语言隔离）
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
