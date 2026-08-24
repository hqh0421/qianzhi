# Qianzhi Local Dev Stop Script
# Usage: .\scripts\dev-stop.ps1

$root = Split-Path -Parent $PSScriptRoot

function Stop-DevPythonProcess {
    param(
        [string]$Label,
        [string]$CommandPattern
    )

    $matches = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -match '^python(\.exe)?$' -and $_.CommandLine -match $CommandPattern
    }
    foreach ($process in $matches) {
        Write-Host "  Killing $Label PID $($process.ProcessId)"
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }
}

Write-Host ""
Write-Host "Stopping Qianzhi dev environment..."

# 1. Kill uvicorn (backend)
Write-Host "Stopping backend (uvicorn)..."
Stop-DevPythonProcess -Label "uvicorn" -CommandPattern "uvicorn.*app\.main:app"

# 2. Kill Celery worker
Write-Host "Stopping Celery worker..."
Stop-DevPythonProcess -Label "Celery worker" -CommandPattern "celery.*app\.tasks"
Stop-DevPythonProcess -Label "Celery watcher" -CommandPattern "watchfiles.*dev-celery-worker"

# 3. Kill pnpm / node (frontend)
Write-Host "Stopping frontend (pnpm dev)..."
$frontendPathPattern = [regex]::Escape((Join-Path $root "frontend"))
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -match '^(node|pnpm)(\.exe|\.cmd)?$' -and
    ($_.CommandLine -match $frontendPathPattern -or $_.CommandLine -match 'next(\.exe)? dev')
} | ForEach-Object {
    Write-Host "  Killing frontend PID $($_.ProcessId)"
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}

# 4. Kill backend/frontend terminal windows
Write-Host "Closing dev terminal windows..."
Get-Process powershell -ErrorAction SilentlyContinue | Where-Object {
    $_.Id -ne $PID -and $_.MainWindowTitle -ne ""
} | ForEach-Object {
    $title = $_.MainWindowTitle
    if ($title -match "uvicorn|celery|pnpm|Backend|Frontend|backend|frontend|Worker") {
        Write-Host "  Closing window: $title"
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
}

# 5. Stop Docker services
Write-Host "Stopping Docker services (db, redis, minio, searxng, sandbox, skill-runner, paddleocr)..."
docker compose -f "$root\docker\docker-compose.yaml" down
Write-Host "Docker stopped." -ForegroundColor Green

Write-Host ""
Write-Host "All services stopped."
Write-Host ""
