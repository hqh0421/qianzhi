FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY frontend/package.json frontend/package.json

RUN corepack enable && pnpm install --frozen-lockfile

COPY frontend frontend

ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm --filter @qianzhi/frontend build

FROM node:22-alpine AS runner

WORKDIR /app

ENV NODE_ENV=production
ENV PORT=8080

# 安装基础调试工具
RUN apk add --no-cache \
    vim \
    curl \
    less \
    net-tools \
    bind-tools \
    iproute2 \
    procps

COPY --from=builder /app/node_modules /node_modules
COPY --from=builder /app/frontend/.next/standalone /app
COPY --from=builder /app/frontend/.next/static /app/.next/static
COPY --from=builder /app/frontend/public /app/public

EXPOSE 8080

CMD ["node", "server.js"]
