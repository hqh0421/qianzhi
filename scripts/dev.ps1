# Qianzhi Local Dev Startup Script
# Usage: .\scripts\dev.ps1 [-OAuthCallbackBaseUrl http://localhost:3000]
# Stop: .\scripts\dev-stop.ps1 or close the backend/frontend terminal windows

param(
    [string]$OAuthCallbackBaseUrl = "http://localhost:3000",
    [string]$OAuthProxyUrl = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$originalDir = Get-Location

function Assert-CommandAvailable([string]$Name, [string]$InstallHint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "缺少命令 '$Name'。$InstallHint"
    }
}

Assert-CommandAvailable "docker" "请安装并启动 Docker Desktop。"
Assert-CommandAvailable "uv" "请安装 uv，并确保它已加入 PATH。"
Assert-CommandAvailable "pnpm" "请通过 Corepack 或 npm 安装 pnpm 10。"

docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "当前 Docker 未提供 Compose v2；请升级 Docker Desktop。"
}

$oauthCallbackBaseUrl = $OAuthCallbackBaseUrl.TrimEnd('/')
if ($oauthCallbackBaseUrl -notmatch '^https?://[^/]+$') {
    throw "OAuthCallbackBaseUrl 必须是包含协议、主机和可选端口的基础地址，例如 http://localhost:3000"
}
$gmailCallbackUrl = "$oauthCallbackBaseUrl/api/v1/integrations/oauth/gmail/callback"
$oauthProxyUrl = $OAuthProxyUrl.Trim()
if ($oauthProxyUrl -and $oauthProxyUrl -notmatch '^https?://[^/]+(?::\d+)?$') {
    throw "OAuthProxyUrl 必须是 HTTP(S) 代理地址，例如 http://127.0.0.1:12334"
}
$backendEnvironment = "`$env:INTEGRATION_OAUTH_CALLBACK_BASE_URL='$oauthCallbackBaseUrl'; `$env:APP_PUBLIC_URL='$oauthCallbackBaseUrl'"
$backendEnvironment += "; `$env:STEEL_BROWSER_URL='http://127.0.0.1:18300'"
$backendEnvironment += "; `$env:STEEL_WORKER_CDP_URL='http://steel-browser:9223'"
$backendEnvironment += "; `$env:RPA_WORKER_ENDPOINT='http://127.0.0.1:18310'; `$env:RPA_WORKER_INTERNAL_TOKEN='change-me-rpa-worker'"
$backendEnvironment += "; `$env:RPA_SESSION_STORE='redis'"
if ($oauthProxyUrl) {
    # A command-line value takes precedence. Without it, retain the local
    # backend/.env value instead of overwriting it with an empty setting.
    $backendEnvironment += "; `$env:INTEGRATION_OAUTH_PROXY_URL='$oauthProxyUrl'"
}

# 1. Start Docker infrastructure (including the isolated Skill Runner)
Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Local Dev Environment"
Write-Host "========================================"
Write-Host ""
Write-Host "[1/5] Starting Docker (PostgreSQL + Redis + MinIO + SearXNG + Dify Sandbox + Skill Runner + PaddleOCR + Steel Browser)..."
docker compose -f "$root\docker\docker-compose.yaml" up -d db redis minio searxng qianzhi-sandbox qianzhi-skill-runner paddleocr steel-browser rpa-worker
if ($LASTEXITCODE -ne 0) {
    Write-Host "  Docker failed. Is Docker Desktop running?" -ForegroundColor Red
    exit 1
}
Write-Host "  PostgreSQL: localhost:15432" -ForegroundColor Green
Write-Host "  Redis:      localhost:16379" -ForegroundColor Green
Write-Host "  MinIO API:  localhost:19000" -ForegroundColor Green
Write-Host "  MinIO Console: http://localhost:19001" -ForegroundColor Green
Write-Host "  Sandbox:    http://localhost:18194" -ForegroundColor Green
Write-Host "  Skill Runner: http://localhost:18295" -ForegroundColor Green
Write-Host "  SearXNG:    http://localhost:18888" -ForegroundColor Green
Write-Host "  PaddleOCR:  http://localhost:18765" -ForegroundColor Green
Write-Host "  Steel Browser: http://localhost:18300" -ForegroundColor Green
Write-Host "  RPA Worker: http://localhost:18310" -ForegroundColor Green
Write-Host "  Waiting for DB..."
Start-Sleep -Seconds 3

# 2. Start backend (FastAPI)
Write-Host ""
$backendDir = "$root\backend"

if (-not (Test-Path "$backendDir\.venv\Scripts\activate.ps1")) {
    Write-Host "  Creating .venv with Python 3.12..."
    Set-Location $backendDir
    uv venv --python 3.12
}

Write-Host "  Synchronizing locked backend development dependencies..."
Set-Location $backendDir
uv sync --extra dev --frozen
if ($LASTEXITCODE -ne 0) {
    Write-Host "  Backend dependency sync failed." -ForegroundColor Red
    exit 1
}

Write-Host "  Applying Alembic migrations..."
Set-Location $backendDir
uv run python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Write-Host "  Database migration failed; backend was not started." -ForegroundColor Red
    exit 1
}
uv run python -m alembic check
if ($LASTEXITCODE -ne 0) {
    Write-Host "  ORM models changed without a matching migration; startup aborted." -ForegroundColor Red
    Write-Host "  Generate one if needed: uv run python -m alembic revision --autogenerate -m 'describe_change'" -ForegroundColor DarkGray
    exit 1
}
Write-Host "  Database schema is at Alembic head." -ForegroundColor Green

Write-Host "[2/5] Starting backend (FastAPI + uvicorn --reload)..."

$backendCmd = "chcp 65001 > `$null; Set-Location '$backendDir'; . .\.venv\Scripts\activate.ps1; $backendEnvironment; Write-Host 'Backend: uvicorn --reload' -ForegroundColor Yellow; Write-Host 'Gmail OAuth callback: $gmailCallbackUrl' -ForegroundColor Cyan; if ('$oauthProxyUrl') { Write-Host 'Gmail OAuth proxy: $oauthProxyUrl' -ForegroundColor Cyan }; uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 18080"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $backendCmd) -WindowStyle Normal

Write-Host "  Backend:  http://localhost:18080" -ForegroundColor Green
Write-Host "  Swagger:  http://localhost:18080/docs" -ForegroundColor Green
Write-Host "  Gmail OAuth callback: $gmailCallbackUrl" -ForegroundColor Cyan
if ($oauthProxyUrl) { Write-Host "  Gmail OAuth proxy: $oauthProxyUrl" -ForegroundColor Cyan }

# 3. Start Celery Worker
Write-Host ""
Write-Host "[3/5] Starting Celery Worker (watchfiles reload)..."
$workerScript = Join-Path $PSScriptRoot "dev-celery-worker.ps1"
$workerCmd = "chcp 65001 > `$null; Set-Location '$backendDir'; . .\.venv\Scripts\activate.ps1; Write-Host 'Celery Worker: watchfiles reload enabled' -ForegroundColor Yellow; .\.venv\Scripts\python.exe -m watchfiles --filter python --ignore-paths '.venv,logs,uploads,__pycache__,.pytest_cache' --target-type command 'powershell -ExecutionPolicy Bypass -File ""$workerScript""' app"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $workerCmd) -WindowStyle Normal

Write-Host "  Celery Worker started in new window" -ForegroundColor Green

# 4. Start frontend (Next.js)
Write-Host ""
Write-Host "[4/5] Starting frontend (Next.js + pnpm dev --turbopack)..."
$webDir = "$root\frontend"

# 清除旧版 webpack 缓存，避免 Turbopack 不兼容
$nextDevDir = "$webDir\.next-dev"
if (Test-Path -LiteralPath $nextDevDir) {
    Write-Host "  Clearing old webpack cache (.next-dev) for Turbopack compatibility..." -ForegroundColor DarkGray
    Remove-Item -Recurse -Force $nextDevDir
}

$frontendCmd = "chcp 65001 > `$null; Set-Location '$webDir'; Write-Host 'Frontend: pnpm dev' -ForegroundColor Yellow; pnpm dev"
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $frontendCmd) -WindowStyle Normal

Write-Host "  Frontend: http://localhost:3000" -ForegroundColor Green

# 5. Warm up: 后台预热首页编译，让第一次打开不卡
Write-Host ""
Write-Host "[5/5] Warming up frontend compilation..."
Start-Job -Name "warmup-frontend" -ScriptBlock {
  $url = "http://localhost:3000"
  $timeout = [DateTime]::Now.AddSeconds(45)
  # 等待 dev server 就绪
  while ([DateTime]::Now -lt $timeout) {
    try {
      $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
      if ($response.StatusCode -eq 200) { break }
    } catch { Start-Sleep -Seconds 2 }
  }
} | Out-Null
Write-Host "  Frontend warm-up job started in background" -ForegroundColor Green

# Done
Write-Host ""
Write-Host "========================================"
Write-Host "  All services started!"
Write-Host "========================================"
Write-Host ""
Write-Host "  Frontend:      http://localhost:3000"
Write-Host "  Backend:       http://localhost:18080"
Write-Host "  Swagger:       http://localhost:18080/docs"
Write-Host "  Gmail callback: $gmailCallbackUrl"
Write-Host "  Sandbox:       http://localhost:18194"
Write-Host "  Skill Runner:  http://localhost:18295"
Write-Host "  SearXNG:    http://localhost:18888"
Write-Host "  PaddleOCR:  http://localhost:18765"
Write-Host "  Steel Browser: http://localhost:18300"
Write-Host "  RPA Worker:    http://localhost:18310"
Write-Host "  PostgreSQL:    localhost:15432"
Write-Host "  Redis:         localhost:16379"
Write-Host "  MinIO API:     localhost:19000"
Write-Host "  MinIO Console: http://localhost:19001"
Write-Host ""
Write-Host "  Stop: .\scripts\dev-stop.ps1"
Write-Host ""

# Restore original directory so the terminal doesn't end up in backend/
Set-Location $originalDir
