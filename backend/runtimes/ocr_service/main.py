"""Qianzhi OCR HTTP 服务。

协议与原先的 blazordevlab/paddleocrapi 保持一致，后端
`app/core/rag/extractor/ocr_engine.py` 无需改动即可调用：

    GET  /docs                       健康检查（OcrEngine._check_available 用）
    GET  /health
    POST /ocr/predict-by-file        multipart: file
    POST /ocr/predict-by-base64      JSON: {"image": "<base64>"}
    GET  /ocr/predict-by-path        query: path（仅限 /tmp/ocr 下）

响应格式固定为 {"resultcode": 200, "message": "Success",
"data": [[[bbox, [text, confidence]], ...]]}，与 OcrEngine._parse_api_response 对齐。
上游镜像损坏后改由 RapidOCR(ONNXRuntime, CPU) 提供识别能力。
"""

from __future__ import annotations

import base64
import binascii
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from PIL import Image
from pydantic import BaseModel

app = FastAPI(title="Qianzhi OCR Service", version="2.0")

# 允许按容器内路径识别，但只允许服务自己的临时目录，避免变成任意文件读取接口。
_ALLOWED_PATH_ROOT = Path("/tmp/ocr").resolve()

_engine: Any = None


def _get_engine() -> Any:
    """模型懒加载：容器启动即可通过 /health，首次识别时再载入 ONNX 模型。"""
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _engine = RapidOCR()
    return _engine


def _as_response(result: Any) -> dict[str, Any]:
    blocks: list[list[Any]] = []
    for item in result or []:
        if len(item) < 3:
            continue
        box, text, score = item[0], item[1], item[2]
        points = [
            [int(round(float(point[0]))), int(round(float(point[1])))]
            for point in box
        ]
        blocks.append([points, [str(text), float(score)]])
    return {"resultcode": 200, "message": "Success", "data": [blocks]}


def _recognize(image_bytes: bytes) -> dict[str, Any]:
    try:
        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        array = np.array(image)
        result, _elapse = _get_engine()(array)
    except HTTPException:
        raise
    except Exception as exc:  # 识别失败不能拖垮整个服务，返回明确的 500
        raise HTTPException(status_code=500, detail=f"OCR inference failed: {exc}") from exc
    return _as_response(result)


class Base64Request(BaseModel):
    image: str = ""
    image_base64: str = ""


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "rapidocr-onnxruntime"}


@app.post("/ocr/predict-by-file")
async def predict_by_file(file: UploadFile = File(...)) -> JSONResponse:
    payload = await file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="empty image file")
    return JSONResponse(_recognize(payload))


@app.post("/ocr/predict-by-base64")
def predict_by_base64(request: Base64Request) -> JSONResponse:
    raw = request.image or request.image_base64
    if "," in raw and raw.strip().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        payload = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="invalid base64 image") from exc
    if not payload:
        raise HTTPException(status_code=400, detail="empty image data")
    return JSONResponse(_recognize(payload))


@app.get("/ocr/predict-by-path")
def predict_by_path(path: str = Query(..., min_length=1)) -> JSONResponse:
    target = Path(path).resolve()
    if not target.is_relative_to(_ALLOWED_PATH_ROOT):
        raise HTTPException(status_code=403, detail="path outside /tmp/ocr is not allowed")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="image file not found")
    return JSONResponse(_recognize(target.read_bytes()))
