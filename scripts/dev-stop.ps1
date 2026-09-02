# Qianzhi containerized local development stop script
# Usage: .\scripts\dev-stop.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $root "docker\docker-compose.yaml"

Write-Host ""
Write-Host "Stopping Qianzhi containerized dev environment..."
docker compose -f $composeFile down
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Compose stop failed." -ForegroundColor Red
    exit 1
}
Write-Host "All Qianzhi development services stopped." -ForegroundColor Green
Write-Host "Named data volumes and development images were preserved." -ForegroundColor DarkGray
Write-Host ""
