FROM python:3.12-slim-bookworm AS base

WORKDIR /app

# 使用腾讯云 Debian 镜像加速（必须走 HTTPS：HTTP 会被 302 到 HTTPS，
# apt 不跟随重定向时会收到空响应并报 Clearsigned file isn't valid / NOSPLIT）
RUN sed -i -e 's|deb.debian.org|mirrors.tencent.com|g' \
    -e 's|http://mirrors.tencent.com|https://mirrors.tencent.com|g' \
    /etc/apt/sources.list.d/debian.sources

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

# 复制应用代码（含 Alembic 迁移脚本，.dockerignore 不得排除 migrations/）
COPY . .

# RSI golden 任务集随镜像分发：FR-18 一键编排的基线阶段在容器内读取
# agent-scenarios/*/evals。build.ps1 构建前把仓库根的场景包暂存进构建上下文
# （backend/agent-scenarios，gitignore 排除），此处烤进镜像固定位置。
COPY agent-scenarios /app/agent-scenarios

# 发布镜像自带迁移脚本是部署硬前提：deploy-v2-remote.sh 与 compose 的
# migrations 服务都在容器内跑 alembic upgrade head。构建期直接断言，
# 避免 .dockerignore 被误改后「镜像能构建、线上迁移静默失败」。
RUN set -eu; \
    test -f /app/alembic.ini || { echo "FATAL: /app/alembic.ini missing in production image" >&2; exit 1; }; \
    test -f /app/migrations/env.py || { echo "FATAL: /app/migrations missing in production image" >&2; exit 1; }; \
    test -f /app/agent-scenarios/research/evals/tasks-v0.yaml || { echo "FATAL: /app/agent-scenarios missing in production image" >&2; exit 1; }

# 18/FR-1 内核零上游：生产依赖闭包不得出现 langchain/langgraph（守卫测试
# test_agent_engine_boundary 反转后的镜像侧对偶；uv.lock 层面已无此二包，
# 这里防的是「lock 干净但 sync 后闭包被污染」）。镜像内 uv venv 无 pip，
# 用 uv pip list 口径核对——不要换成 pip list（既往踩坑）。
RUN set -eu; \
    if uv pip list --python /app/.venv/bin/python 2>/dev/null | grep -iE '^(langchain|langgraph)( +|$)'; then \
        echo "FATAL: upstream agent framework packages found in production image closure" >&2; exit 1; \
    fi; \
    echo "kernel dependency closure clean: no langchain/langgraph in production image"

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

# 数据库 schema 唯一来源是 Alembic：首次部署由 compose 的 migrations 一次性服务执行，
# 更新部署由 scripts/deploy-v2-remote.sh 在 backend 容器内执行；本镜像不自动迁移。
CMD ["gunicorn", "app.main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000"]
