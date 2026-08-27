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


COPY --from=builder --chown=node:node /app/node_modules /node_modules
COPY --from=builder --chown=node:node /app/frontend/.next/standalone /app
COPY --from=builder --chown=node:node /app/frontend/.next/static /app/.next/static
COPY --from=builder --chown=node:node /app/frontend/public /app/public

EXPOSE 8080

USER node

CMD ["node", "server.js"]
