FROM node:22-alpine AS dependencies

WORKDIR /app

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY frontend/package.json frontend/package.json

RUN --mount=type=cache,id=qianzhi-frontend-pnpm,target=/root/.local/share/pnpm/store \
    export npm_config_registry=https://registry.npmmirror.com && \
    corepack enable && pnpm install --frozen-lockfile

FROM dependencies AS development
COPY frontend frontend
ENV NODE_ENV=development \
    NEXT_TELEMETRY_DISABLED=1
EXPOSE 8080
CMD ["pnpm", "--filter", "@qianzhi/frontend", "exec", "next", "dev", "-p", "8080", "--turbopack"]

FROM dependencies AS builder
COPY frontend frontend

ENV NEXT_TELEMETRY_DISABLED=1

# 明鉴评测入口（FR-19）：NEXT_PUBLIC_* 由 Next 在**构建期**内联进客户端包，
# 运行时再 docker run -e 是无效的——面板会静默隐藏入口。因此这里必须声明
# ARG，值由 scripts/build.ps1 -MingjianBaseUrl 传入；未传则留空，面板隐藏入口。
ARG NEXT_PUBLIC_MINGJIAN_BASE_URL=
ENV NEXT_PUBLIC_MINGJIAN_BASE_URL=${NEXT_PUBLIC_MINGJIAN_BASE_URL}

RUN pnpm --filter @qianzhi/frontend build

FROM node:22-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production
ENV PORT=8080

# 发布版本随镜像固化（由 scripts/build.ps1 -Version 注入），便于核对前端版本。
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}


# Next.js 15.5 在 pnpm monorepo 中的 standalone 产物是嵌套结构:
# server.js 位于 standalone/frontend/ 下,static/public 必须放入同一子目录,
# 否则启动即报 Cannot find module '/app/server.js'。
COPY --from=builder --chown=node:node /app/node_modules /node_modules
COPY --from=builder --chown=node:node /app/frontend/.next/standalone /app
COPY --from=builder --chown=node:node /app/frontend/.next/static /app/frontend/.next/static
COPY --from=builder --chown=node:node /app/frontend/public /app/frontend/public

EXPOSE 8080

USER node

CMD ["node", "frontend/server.js"]
