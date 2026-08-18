FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web/package.json apps/web/package.json

RUN corepack enable && pnpm install --frozen-lockfile

COPY apps/web apps/web

ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm --filter @qianzhi/web build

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
COPY --from=builder /app/apps/web/.next/standalone /app
COPY --from=builder /app/apps/web/.next/static /app/.next/static
COPY --from=builder /app/apps/web/public /app/public

EXPOSE 8080

CMD ["node", "server.js"]
