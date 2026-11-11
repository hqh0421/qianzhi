# 独立运行时镜像，不与主 API 镜像合并。
# 固定 Debian 发行版，避免 python:3.12-slim 漂移后系统包名称变化导致生产构建失败。
FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 使用阿里云 Debian 镜像加速（必须走 HTTPS，原因同 backend/Dockerfile）
RUN sed -i -e 's|deb.debian.org|mirrors.aliyun.com|g' \
    -e 's|http://mirrors.aliyun.com|https://mirrors.aliyun.com|g' \
    /etc/apt/sources.list.d/debian.sources

RUN apt-get update && apt-get install -y --no-install-recommends \
        libcairo2 \
        libpango-1.0-0 \
        libpangocairo-1.0-0 \
        libgdk-pixbuf-2.0-0 \
        libffi-dev \
        shared-mime-info \
        libxml2-dev \
        libxslt1-dev \
        zlib1g-dev \
        libjpeg-dev \
        libpng-dev \
        libfreetype6-dev \
        liblcms2-dev \
        libwebp-dev \
        tcl8.6-dev \
        tk8.6-dev \
        python3-tk \
        libopenjp2-7-dev \
        libtiff-dev \
        libxcb1 \
        vim \
        curl \
        less \
        net-tools \
        procps \
        dnsutils \
        iputils-ping \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple uv \
    && groupadd --gid 10001 qianzhi \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin qianzhi

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,id=qianzhi-skill-runner-uv,target=/root/.cache/uv \
    mkdir -p qianzhi_skill_runner && \
    touch qianzhi_skill_runner/__init__.py && \
    UV_DEFAULT_INDEX=https://mirrors.aliyun.com/pypi/simple uv sync --frozen --no-dev && \
    rm -rf qianzhi_skill_runner

COPY qianzhi_skill_runner ./qianzhi_skill_runner

ENV PATH="/app/.venv/bin:${PATH}"

USER 10001:10001

EXPOSE 18295

CMD ["uvicorn", "qianzhi_skill_runner.app:app", "--host", "0.0.0.0", "--port", "18295"]
