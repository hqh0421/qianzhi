# 18/FR-6 第二夜 soak 启动器（夜间例行）。
# 由 Windows 计划任务（schtasks，22:00 一次性）调用，不依赖任何会话。
# 产物：backend/output/soak-night2-<date>/soak_*.csv + locust.log
# 审计口径见 evals/soak/audit_soak.py（增量基线 = 夜1结束时 audit json）。

$ErrorActionPreference = "Continue"
$stamp = Get-Date -Format "yyyyMMdd"
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)  # backend/
$logDir = Join-Path $repo "output\soak-night2-$stamp"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$transcript = Join-Path $logDir "start.log"
Start-Transcript -Path $transcript -Append | Out-Null

try {
    # 1) 栈健康守卫：不健康则拉起 bundle 栈（本地镜像，不 pull）
    $health = ""
    try {
        $health = docker exec qianzhi-backend curl -s -m 5 localhost:8000/health
    } catch { $health = "" }
    if ($health -notmatch "ok") {
        Write-Host "[soak-night2] stack unhealthy ('$health'), starting bundle stack..."
        $env:RPA_BROWSER_PUBLIC_DOMAIN = "http://localhost"
        $env:APP_IMAGE_TAG = "dev-63d93de"
        Push-Location (Join-Path $repo "..\docker")
        docker compose -p qianzhi-v27-local -f docker-compose.bundle.yaml up -d --pull never
        Pop-Location
        Start-Sleep -Seconds 30
        $health = docker exec qianzhi-backend curl -s -m 5 localhost:8000/health
    }
    Write-Host "[soak-night2] stack health: $health"
    if ($health -notmatch "ok") {
        Write-Host "[soak-night2] FATAL: stack still unhealthy, aborting soak run."
        exit 1
    }

    # 2) 启动 8h soak（隐藏窗口独立进程，日志落盘）
    $env:SOAK_HOST = "http://localhost"
    $env:SOAK_EMAIL = "soak-runner@qianzhi.local"
    $env:SOAK_PASSWORD = "Soak#2026-Locust"
    $locust = Join-Path $repo ".venv\Scripts\locust.exe"
    $locustfile = Join-Path $PSScriptRoot "soak_locustfile.py"
    $outPrefix = Join-Path $logDir "soak"
    $locustLog = Join-Path $logDir "locust.log"

    Start-Process -FilePath $locust `
        -ArgumentList @("-f", $locustfile, "--headless", "-u", "10", "-r", "2", "-t", "8h", `
                        "--csv", $outPrefix, "--only-summary", "--loglevel", "INFO") `
        -WorkingDirectory $repo `
        -RedirectStandardOutput $locustLog `
        -RedirectStandardError (Join-Path $logDir "locust.err.log") `
        -WindowStyle Hidden | Out-Null
    Write-Host "[soak-night2] locust started (8h), output: $logDir"
} finally {
    Stop-Transcript | Out-Null
}
