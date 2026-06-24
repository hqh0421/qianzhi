# 千智 All-in-One 镜像
# 所有服务打包进一个镜像：Nginx + 前端 + 后端 + Celery + PostgreSQL + Redis + MinIO + Sandbox
# 构建：docker build -f docker/Dockerfile -t qianzhi:latest .
# 运行：docker run -d -p 80:80 -v qianzhi-data:/data qianzhi:latest

# ── Stage 1: 构建前端 ──
FROM node:22-alpine AS frontend-builder

WORKDIR /app

# pnpm monorepo: root config + lock file + workspace definition
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web/package.json apps/web/package.json

RUN corepack enable && pnpm install --frozen-lockfile

# Copy frontend source
COPY apps/web apps/web

ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm --filter @qianzhi/web build

# ── Stage 2: 构建后端 ──
FROM python:3.12-slim AS backend-builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

COPY backend .

# ── Stage 3: 提取 Sandbox 二进制 ──
FROM langgenius/dify-sandbox:0.2.12 AS sandbox-src

# ── Stage 4: 最终运行镜像 ──
FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive

# 安装运行时依赖 + gosu（用于切换用户启动 PostgreSQL）
RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx \
    postgresql \
    redis-server \
    curl \
    ca-certificates \
    gnupg \
    gosu \
    && rm -rf /var/lib/apt/lists/*

# 安装 Node.js 22（前端 standalone server）
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# 下载 MinIO
RUN curl -fsSL https://dl.min.io/server/minio/release/linux-amd64/minio -o /usr/local/bin/minio \
    && chmod +x /usr/local/bin/minio

# ── 复制后端 ──
COPY --from=backend-builder /app /app
COPY --from=backend-builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=backend-builder /usr/local/bin /usr/local/bin

# ── 复制前端 ──
COPY --from=frontend-builder /app/.next/standalone /app/frontend
COPY --from=frontend-builder /app/.next/static /app/frontend/.next/static
COPY --from=frontend-builder /app/public /app/frontend/public

# ── 复制 Sandbox ──
COPY --from=sandbox-src /main /usr/local/bin/sandbox

# ── 数据目录 ──
RUN mkdir -p /data/postgresql /data/redis /data/minio /data/sandbox \
    && chown -R postgres:postgres /data/postgresql

# ── 配置文件 ──
COPY docker/nginx/prod.nginx.conf /etc/nginx/nginx.conf
COPY docker/start-all.sh /start-all.sh
RUN chmod +x /start-all.sh

# PostgreSQL 环境变量
ENV PGDATA=/data/postgresql
ENV POSTGRES_USER=postgres
ENV POSTGRES_PASSWORD=postgres
ENV POSTGRES_DB=qianzhi

EXPOSE 80

VOLUME ["/data"]

CMD ["/start-all.sh"]
