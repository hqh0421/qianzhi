# Qianzhi Local Dev Startup Script
# Usage: .\scripts\dev.ps1
# Stop: .\scripts\dev-stop.ps1 or close the backend/frontend terminal windows

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

# 1. Start Docker infrastructure (PostgreSQL + Redis + MinIO + Dify Sandbox)
Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Local Dev Environment"
Write-Host "========================================"
Write-Host ""
Write-Host "[1/3] Starting Docker (PostgreSQL + Redis + MinIO + SearXNG + Dify Sandbox + PaddleOCR)..."
docker compose -f "$root\docker\docker-compose.yaml" up -d db redis minio searxng qianzhi-sandbox paddleocr
if ($LASTEXITCODE -ne 0) {
    Write-Host "  Docker failed. Is Docker Desktop running?" -ForegroundColor Red
    exit 1
}
Write-Host "  PostgreSQL: localhost:15432" -ForegroundColor Green
Write-Host "  Redis:      localhost:16379" -ForegroundColor Green
Write-Host "  MinIO API:  localhost:19000" -ForegroundColor Green
Write-Host "  MinIO Console: http://localhost:19001" -ForegroundColor Green
Write-Host "  Sandbox:    http://localhost:18194" -ForegroundColor Green
Write-Host "  SearXNG:    http://localhost:18888" -ForegroundColor Green
Write-Host "  PaddleOCR:  http://localhost:18765" -ForegroundColor Green
Write-Host "  Waiting for DB..."
Start-Sleep -Seconds 3

# 1.1 Run init.sql to ensure schema is up-to-date (idempotent: uses CREATE IF NOT EXISTS)
Write-Host ""
Write-Host "  Syncing database schema from init.sql..."
$initSql = "$root\backend\sql\init.sql"
if (Test-Path $initSql) {
    # 使用 PGOPTIONS 抑制 NOTICE 级别消息，避免 PowerShell 误报为错误
    docker compose -f "$root\docker\docker-compose.yaml" exec -T -e PGOPTIONS="-c client_min_messages=WARNING" db psql -U postgres -d qianzhi --quiet --no-psqlrc -f /docker-entrypoint-initdb.d/01-init.sql 2>&1 | Out-Null
    Write-Host "  Database schema synced." -ForegroundColor Green
} else {
    Write-Host "  init.sql not found, skipping schema sync." -ForegroundColor Yellow
}

# 2. Start backend (FastAPI)
Write-Host ""
Write-Host "[2/4] Starting backend (FastAPI + uvicorn --reload)..."
$backendDir = "$root\backend"

if (-not (Test-Path "$backendDir\.venv\Scripts\activate.ps1")) {
    Write-Host "  Creating .venv with Python 3.12..."
    Set-Location $backendDir
    uv venv --python 3.12
    uv sync
}

$backendCmd = "chcp 65001 > `$null; Set-Location '$backendDir'; . .\.venv\Scripts\activate.ps1; Write-Host 'Backend: uvicorn --reload' -ForegroundColor Yellow; uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 18080"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $backendCmd) -WindowStyle Normal

Write-Host "  Backend:  http://localhost:18080" -ForegroundColor Green
Write-Host "  Swagger:  http://localhost:18080/docs" -ForegroundColor Green

# 3. Start Celery Worker
Write-Host ""
Write-Host "[3/4] Starting Celery Worker (watchfiles reload)..."
$workerScript = Join-Path $PSScriptRoot "dev-celery-worker.ps1"
$workerCmd = "chcp 65001 > `$null; Set-Location '$backendDir'; . .\.venv\Scripts\activate.ps1; Write-Host 'Celery Worker: watchfiles reload enabled' -ForegroundColor Yellow; .\.venv\Scripts\python.exe -m watchfiles --filter python --ignore-paths '.venv,logs,uploads,__pycache__,.pytest_cache' --target-type command 'powershell -ExecutionPolicy Bypass -File ""$workerScript""' app"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $workerCmd) -WindowStyle Normal

Write-Host "  Celery Worker started in new window" -ForegroundColor Green

# 4. Start frontend (Next.js)
Write-Host ""
Write-Host "[4/4] Starting frontend (Next.js + pnpm dev)..."
$webDir = "$root\apps\web"

$frontendCmd = "chcp 65001 > `$null; Set-Location '$webDir'; Write-Host 'Frontend: pnpm dev' -ForegroundColor Yellow; pnpm dev"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $frontendCmd) -WindowStyle Normal

Write-Host "  Frontend: http://localhost:3000" -ForegroundColor Green

# Done
Write-Host ""
Write-Host "========================================"
Write-Host "  All services started!"
Write-Host "========================================"
Write-Host ""
Write-Host "  Frontend:      http://localhost:3000"
Write-Host "  Backend:       http://localhost:18080"
Write-Host "  Swagger:       http://localhost:18080/docs"
Write-Host "  Sandbox:       http://localhost:18194"
Write-Host "  SearXNG:    http://localhost:18888"
Write-Host "  PaddleOCR:  http://localhost:18765"
Write-Host "  PostgreSQL:    localhost:15432"
Write-Host "  Redis:         localhost:16379"
Write-Host "  MinIO API:     localhost:19000"
Write-Host "  MinIO Console: http://localhost:19001"
Write-Host ""
Write-Host "  Stop: .\scripts\dev-stop.ps1"
Write-Host ""
