#!/bin/bash
set -e

echo "========================================="
echo "  Qianzhi All-in-One"
echo "========================================="

DATA_DIR="/data"

# ── 1. PostgreSQL ──
echo "[1/6] Starting PostgreSQL..."
if [ ! -f "$DATA_DIR/postgresql/PG_VERSION" ]; then
    echo "  Initializing database..."
    gosu postgres initdb -D "$DATA_DIR/postgresql" --auth-host=md5
    echo "host all all 0.0.0.0/0 md5" >> "$DATA_DIR/postgresql/pg_hba.conf"
    echo "local all all trust" >> "$DATA_DIR/postgresql/pg_hba.conf"
fi
gosu postgres pg_ctl -D "$DATA_DIR/postgresql" -l "$DATA_DIR/postgresql.log" start -w
gosu postgres psql -c "ALTER USER postgres PASSWORD 'postgres';" 2>/dev/null || true
gosu postgres psql -c "CREATE DATABASE qianzhi;" 2>/dev/null || true

# 执行 init.sql
if [ -f /app/backend/sql/init.sql ]; then
    gosu postgres psql -d qianzhi -f /app/backend/sql/init.sql 2>/dev/null || true
fi

# ── 2. Redis ──
echo "[2/6] Starting Redis..."
redis-server --daemonize yes --dir "$DATA_DIR/redis" --logfile "$DATA_DIR/redis.log" --port 6379

# ── 3. MinIO ──
echo "[3/6] Starting MinIO..."
MINIO_ROOT_USER="${MINIO_ROOT_USER:-minioadmin}"
MINIO_ROOT_PASSWORD="${MINIO_ROOT_PASSWORD:-minioadmin}"
MINIO_BUCKET="${MINIO_BUCKET:-qianzhi}"
minio server "$DATA_DIR/minio" --address ":9000" --console-address ":9001" \
    > "$DATA_DIR/minio.log" 2>&1 &
sleep 2

# ── 4. Sandbox ──
echo "[4/6] Starting Sandbox..."
export API_KEY="${CODE_EXECUTION_API_KEY:-dify-sandbox}"
export GIN_MODE=release
export WORKER_TIMEOUT=15
export ENABLE_NETWORK=true
export SANDBOX_PORT=8194
sandbox > "$DATA_DIR/sandbox.log" 2>&1 &

# ── 5. 后端 gunicorn ──
echo "[5/6] Starting Backend..."
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/qianzhi}"
export REDIS_URL="${REDIS_URL:-redis://127.0.0.1:6379/0}"
export CELERY_BROKER_URL="${CELERY_BROKER_URL:-redis://127.0.0.1:6379/1}"
export CELERY_RESULT_BACKEND="${CELERY_RESULT_BACKEND:-redis://127.0.0.1:6379/2}"
export MINIO_ENDPOINT="${MINIO_ENDPOINT:-127.0.0.1:9000}"
export CODE_EXECUTION_ENDPOINT="${CODE_EXECUTION_ENDPOINT:-http://127.0.0.1:8194}"

cd /app
gunicorn app.main:app \
    -w 4 \
    -k uvicorn.workers.UvicornWorker \
    -b 127.0.0.1:8000 \
    --timeout 120 \
    --access-logfile "$DATA_DIR/gunicorn-access.log" \
    --error-logfile "$DATA_DIR/gunicorn-error.log" \
    > "$DATA_DIR/backend.log" 2>&1 &

# ── 6. 前端 ──
echo "[6/6] Starting Frontend..."
cd /app/frontend
BACKEND_API_URL="${BACKEND_API_URL:-http://127.0.0.1:8000}" node server.js \
    > "$DATA_DIR/frontend.log" 2>&1 &

# ── Nginx ──
echo "  Starting Nginx..."
nginx

echo ""
echo "========================================="
echo "  Qianzhi is ready!"
echo "  http://localhost:80"
echo "========================================="
echo ""
echo "  Logs: docker exec <container> tail -f /data/*.log"
echo "  Data: docker volume or /data inside container"
echo ""

# 等待所有子进程
wait
