# 独立运行时镜像，不与主 API 镜像合并。
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir uv && \
    groupadd --gid 10001 qianzhi && \
    useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin qianzhi

COPY pyproject.toml ./
RUN --mount=type=cache,target=/root/.cache/uv \
    mkdir -p qianzhi_skill_runner && \
    touch qianzhi_skill_runner/__init__.py && \
    uv pip install --system . && \
    rm -rf qianzhi_skill_runner

COPY qianzhi_skill_runner ./qianzhi_skill_runner

USER 10001:10001

EXPOSE 18295

CMD ["uvicorn", "qianzhi_skill_runner.app:app", "--host", "0.0.0.0", "--port", "18295"]
