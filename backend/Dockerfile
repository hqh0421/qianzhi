FROM python:3.12-slim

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

# 安装 uv 包管理器
RUN pip install --no-cache-dir uv

# 复制依赖文件
COPY pyproject.toml uv.lock ./

# 安装依赖
RUN uv sync --frozen --no-dev

# 复制应用代码
COPY . .

ENV PATH="/app/.venv/bin:${PATH}"
ENV BROWSER_USE_EXECUTABLE_PATH=/usr/bin/chromium
ENV BROWSER_USE_DISABLE_EXTENSIONS=1

EXPOSE 8000

# 单容器运行时先迁移再启动；Compose 部署还会用独立 migration 服务做启动门禁。
CMD ["sh", "-c", "python -m alembic upgrade head && python -m alembic check && exec gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000"]
