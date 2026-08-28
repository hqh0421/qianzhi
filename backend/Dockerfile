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

# 创建非 root 运行用户
RUN groupadd --gid 10000 qianzhi \
    && useradd --uid 10000 --gid 10000 --no-create-home --shell /usr/sbin/nologin qianzhi

# 安装 uv 包管理器
RUN pip install --no-cache-dir uv

# 复制依赖文件
COPY pyproject.toml uv.lock ./

# 安装依赖
RUN uv sync --frozen --no-dev

# 复制应用代码
COPY . .

# 非 root 运行用户(uid 10000)需要可写的日志目录,否则启动时
# setup_logging() 创建 /app/logs 会因权限不足而崩溃
RUN mkdir -p /app/logs && chown -R qianzhi:qianzhi /app/logs

ENV PATH="/app/.venv/bin:${PATH}"
ENV BROWSER_USE_EXECUTABLE_PATH=/usr/bin/chromium
ENV BROWSER_USE_DISABLE_EXTENSIONS=1
ENV HOME=/tmp

EXPOSE 8000

USER 10000:10000

# 生产环境通过 db 的 docker-entrypoint-initdb.d 初始化数据库，无需启动时迁移。
CMD ["gunicorn", "app.main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000"]
