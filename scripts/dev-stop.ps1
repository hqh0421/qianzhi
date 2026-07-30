# Qianzhi Local Dev Stop Script
# Usage: .\scripts\dev-stop.ps1

$root = Split-Path -Parent $PSScriptRoot

Write-Host ""
Write-Host "Stopping Qianzhi dev environment..."

# 1. Kill uvicorn (backend)
Write-Host "Stopping backend (uvicorn)..."
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object {
    try { $_.CommandLine -match "uvicorn" } catch { $false }
} | ForEach-Object {
    Write-Host "  Killing PID $($_.Id)"
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}

# 2. Kill Celery worker
Write-Host "Stopping Celery worker..."
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object {
    try { $_.CommandLine -match "celery" } catch { $false }
} | ForEach-Object {
    Write-Host "  Killing PID $($_.Id)"
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}
# Also kill any leftover python processes from celery
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object {
    try { $_.MainModule.FileName -match "celery|qianzhi" } catch { $false }
} | ForEach-Object {
    Write-Host "  Killing PID $($_.Id)"
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}

# 3. Kill pnpm / node (frontend)
Write-Host "Stopping frontend (pnpm dev)..."
Get-Process -Name node -ErrorAction SilentlyContinue | Where-Object {
    try { $_.CommandLine -match "next-server|pnpm|qianzhi" } catch { $false }
} | ForEach-Object {
    Write-Host "  Killing PID $($_.Id)"
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}
Get-Process -Name pnpm -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "  Killing PID $($_.Id)"
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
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
