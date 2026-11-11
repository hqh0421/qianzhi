# Qianzhi OCR 服务：替代上游 blazordevlab/paddleocrapi:latest。
# 该上游镜像的 892MB 层在本机/代理环境稳定下载截断并报
# "failed to copy: invalid input: magic number mismatch"，Docker Hub 直连、
# 1ms 代理与 BuildKit 独立拉取三条路径均失败，无法作为生产依赖。
#
# 这里用 CPU 版 RapidOCR(ONNXRuntime) 自建同协议服务，保持
# backend/app/core/rag/extractor/ocr_engine.py 的 /ocr/* 契约不变。
FROM python:3.11-slim

ENV PIP_INDEX_URL=https://mirrors.tencent.com/pypi/simple \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# rapidocr-onnxruntime 依赖 opencv-python（带 GUI 链接，运行时需要 libxcb 等
# X11 库）；服务端无显示环境，改装 opencv-python-headless 并卸掉带 GUI 的版本，
# 避免识别时报 "libxcb.so.1: cannot open shared object file"。
RUN pip install --no-cache-dir \
    fastapi \
    uvicorn \
    python-multipart \
    pillow \
    numpy \
    onnxruntime \
    rapidocr-onnxruntime \
 && pip uninstall --no-cache-dir -y opencv-python \
 && pip install --no-cache-dir opencv-python-headless

COPY main.py /app/main.py

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
