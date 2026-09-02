# Qianzhi containerized local development startup
# Usage: .\scripts\dev.ps1 [-OAuthCallbackBaseUrl http://localhost:3000]
# First run builds missing :dev images. Source-only changes use bind mounts/hot reload.

param(
    [string]$OAuthCallbackBaseUrl = "http://localhost:3000",
    [string]$OAuthProxyUrl = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $root "docker\docker-compose.yaml"

function Assert-CommandAvailable([string]$Name, [string]$InstallHint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Missing command '$Name'. $InstallHint"
    }
}

Assert-CommandAvailable "docker" "Install and start Docker Desktop."
docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose v2 is required. Upgrade Docker Desktop."
}

$oauthCallbackBaseUrl = $OAuthCallbackBaseUrl.TrimEnd('/')
if ($oauthCallbackBaseUrl -notmatch '^https?://[^/]+$') {
    throw "OAuthCallbackBaseUrl must contain scheme, host, and optional port, for example http://localhost:3000"
}
$oauthProxyUrl = $OAuthProxyUrl.Trim()
if ($oauthProxyUrl -and $oauthProxyUrl -notmatch '^https?://[^/]+(?::\d+)?$') {
    throw "OAuthProxyUrl must be an HTTP(S) proxy URL, for example http://127.0.0.1:12334"
}

$env:INTEGRATION_OAUTH_CALLBACK_BASE_URL = $oauthCallbackBaseUrl
$env:APP_PUBLIC_URL = $oauthCallbackBaseUrl
if ($oauthProxyUrl) {
    $env:INTEGRATION_OAUTH_PROXY_URL = $oauthProxyUrl
}

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Containerized Dev Environment"
Write-Host "========================================"
Write-Host ""
Write-Host "Checking local development images..."

$devImageTargets = @(
    @{ Image = "qianzhi-backend:dev"; Service = "backend" },
    @{ Image = "qianzhi-web:dev"; Service = "web" },
    @{ Image = "qianzhi-skill-runner:dev"; Service = "qianzhi-skill-runner" },
    @{ Image = "qianzhi-rpa-worker:dev"; Service = "rpa-worker" }
)
$missingServices = @()
foreach ($target in $devImageTargets) {
    docker image inspect $target.Image *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  Missing $($target.Image); scheduling build." -ForegroundColor Yellow
        $missingServices += $target.Service
    } else {
        Write-Host "  Reusing $($target.Image)" -ForegroundColor DarkGray
    }
}

if ($missingServices.Count -gt 0) {
    Write-Host "Building missing development images: $($missingServices -join ', ')"
    docker compose -f $composeFile build $missingServices
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Development image build failed." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "All development images already exist; skipping image build." -ForegroundColor Green
}

Write-Host "Starting all services without implicit builds or pulls..."

docker compose -f $composeFile up -d --no-build
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker startup failed. Inspect Compose logs for details." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "  Frontend:       http://localhost:3000" -ForegroundColor Green
Write-Host "  Backend:        http://localhost:18080" -ForegroundColor Green
Write-Host "  Swagger:        http://localhost:18080/docs" -ForegroundColor Green
Write-Host "  Skill Runner:   http://localhost:18295" -ForegroundColor Green
Write-Host "  RPA Worker:     http://localhost:18310" -ForegroundColor Green
Write-Host "  Steel Browser:  http://localhost:18300" -ForegroundColor Green
Write-Host "  PostgreSQL:     localhost:15432" -ForegroundColor Green
Write-Host "  Redis:          localhost:16379" -ForegroundColor Green
Write-Host "  MinIO Console:  http://localhost:19001" -ForegroundColor Green
Write-Host ""
Write-Host "Backend/Web source changes auto reload; Skill/RPA changes require a container restart." -ForegroundColor DarkGray
Write-Host "Dependency or Dockerfile changes require: docker compose -f .\docker\docker-compose.yaml up -d --build <service>" -ForegroundColor DarkGray
Write-Host "Logs: docker compose -f .\docker\docker-compose.yaml logs -f <service>" -ForegroundColor DarkGray
Write-Host "Stop: .\scripts\dev-stop.ps1" -ForegroundColor DarkGray
Write-Host ""
