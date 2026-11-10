FROM python:3.12-slim-bookworm AS base

WORKDIR /app

# 使用腾讯云 Debian 镜像加速
RUN sed -i 's|deb.debian.org|mirrors.tencent.com|g' /etc/apt/sources.list.d/debian.sources

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    chromium \
    fonts-noto-cjk \
    vim \
    curl \
    less \
    net-tools \
    procps \
    dnsutils \
    iputils-ping \
    && rm -rf /var/lib/apt/lists/*

# 创建非 root 运行用户
RUN groupadd --gid 10000 qianzhi \
    && useradd --uid 10000 --gid 10000 --no-create-home --shell /usr/sbin/nologin qianzhi

# 安装 uv 包管理器（PyPI 官方源直连不稳定，走腾讯云镜像，与上面 apt 源一致）
RUN pip install --no-cache-dir -i https://mirrors.tencent.com/pypi/simple uv

# 开发目标：包含测试/格式化依赖，源码由开发 Compose 挂载。
FROM base AS development
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,id=qianzhi-backend-uv,target=/root/.cache/uv \
    UV_DEFAULT_INDEX=https://mirrors.tencent.com/pypi/simple uv sync --frozen --extra dev
COPY . .
ENV PATH="/app/.venv/bin:${PATH}" \
    BROWSER_USE_EXECUTABLE_PATH=/usr/bin/chromium \
    BROWSER_USE_DISABLE_EXTENSIONS=1 \
    HOME=/tmp
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000"]

# 生产目标：只包含生产依赖和不可变应用代码。
FROM base AS production
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,id=qianzhi-backend-uv,target=/root/.cache/uv \
    UV_DEFAULT_INDEX=https://mirrors.tencent.com/pypi/simple uv sync --frozen --no-dev

# 复制应用代码
COPY . .

# 非 root 运行用户(uid 10000)需要可写的日志目录,否则启动时
# setup_logging() 创建 /app/logs 会因权限不足而崩溃
RUN mkdir -p /app/logs && chown -R qianzhi:qianzhi /app/logs

ENV PATH="/app/.venv/bin:${PATH}"
ENV BROWSER_USE_EXECUTABLE_PATH=/usr/bin/chromium
ENV BROWSER_USE_DISABLE_EXTENSIONS=1
ENV HOME=/tmp

# 发布版本随镜像固化，/health 直接返回，线上即可回答"跑的是哪一版"。
# 由 scripts/build.ps1 -Version v2.4 注入；本地直接 docker build 时为 dev。
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

EXPOSE 8000

USER 10000:10000

# 生产环境通过 db 的 docker-entrypoint-initdb.d 初始化数据库，无需启动时迁移。
CMD ["gunicorn", "app.main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000"]
