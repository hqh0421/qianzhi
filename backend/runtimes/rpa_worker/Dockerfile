FROM node:24-bookworm-slim

WORKDIR /app

ENV NODE_ENV=production \
    AGENT_BROWSER_CONTENT_BOUNDARIES=1 \
    AGENT_BROWSER_MAX_OUTPUT=30000

COPY package.json package-lock.json ./
RUN --mount=type=cache,id=qianzhi-rpa-worker-npm,target=/root/.npm \
    npm ci --omit=dev --ignore-scripts=false

COPY server.mjs ./

RUN groupadd --gid 10002 qianzhi && \
    useradd --uid 10002 --gid 10002 --no-create-home --shell /usr/sbin/nologin qianzhi && \
    mkdir -p /tmp/qianzhi-rpa && chown -R qianzhi:qianzhi /tmp/qianzhi-rpa /app

USER 10002:10002

EXPOSE 18310

CMD ["node", "server.mjs"]
