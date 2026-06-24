# Qianzhi 一键部署脚本
# 用法：
#   .\deploy.ps1                    # 构建镜像 + 启动容器
#   .\deploy.ps1 -Version 1.0       # 构建指定版本 + 启动
#   .\deploy.ps1 -Stop              # 停止并移除容器
#   .\deploy.ps1 -Restart           # 重启容器
#   .\deploy.ps1 -Logs              # 查看容器日志
#   .\deploy.ps1 -Port 8888         # 指定端口启动
#   .\deploy.ps1 -DataDir /mnt/data # 指定数据目录
#   .\deploy.ps1 -BuildOnly         # 仅构建不启动

param(
    [string]$Version = "",
    [switch]$Stop,
    [switch]$Restart,
    [switch]$Logs,
    [switch]$BuildOnly,
    [int]$Port = 80,
    [string]$DataDir = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$imageName = "qianzhi"
$containerName = "qianzhi"
$volumeName = "qianzhi-data"

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Deploy"
Write-Host "========================================"
Write-Host ""

# ── 停止 ──
if ($Stop) {
    Write-Host "Stopping container..."
    docker stop $containerName 2>$null
    docker rm $containerName 2>$null
    Write-Host "  Container stopped and removed." -ForegroundColor Green
    Write-Host ""
    return
}

# ── 重启 ──
if ($Restart) {
    Write-Host "Restarting container..."
    docker restart $containerName
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  Container not found. Starting fresh..." -ForegroundColor Yellow
    } else {
        Write-Host "  Container restarted." -ForegroundColor Green
        Write-Host ""
        return
    }
}

# ── 查看日志 ──
if ($Logs) {
    docker logs -f $containerName
    return
}

# ── 构建 ──
$tag = if ($Version) { $Version } else { "latest" }
$imageTag = "${imageName}:${tag}"

# 检查镜像是否存在
$imageExists = docker images $imageTag --format "{{.Repository}}:{{.Tag}}" | Select-String $imageTag
if (-not $imageExists) {
    Write-Host "Image ${imageTag} not found, building..."
    Write-Host ""

    $buildParams = @{}
    if ($Version) { $buildParams["Version"] = $Version }
    & "$root\build.ps1" @buildParams

    if ($LASTEXITCODE -ne 0) {
        Write-Host "  Build failed!" -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "Image ${imageTag} already exists." -ForegroundColor Green
}

if ($BuildOnly) {
    Write-Host ""
    Write-Host "  Build complete. Skipping deploy." -ForegroundColor DarkGray
    Write-Host ""
    return
}

# ── 停止旧容器 ──
$running = docker ps --format "{{.Names}}" | Select-String "^${containerName}$"
if ($running) {
    Write-Host ""
    Write-Host "Stopping existing container..."
    docker stop $containerName
    docker rm $containerName
}

# ── 启动新容器 ──
Write-Host ""
Write-Host "Starting ${containerName}..."
Write-Host ""

$runArgs = @(
    "run", "-d",
    "--name", $containerName,
    "-p", "${Port}:80"
)

# 数据目录
if ($DataDir) {
    $runArgs += "-v"
    $runArgs += "${DataDir}:/data"
    Write-Host "  Data dir: $DataDir" -ForegroundColor DarkGray
} else {
    $runArgs += "-v"
    $runArgs += "${volumeName}:/data"
    Write-Host "  Data volume: $volumeName" -ForegroundColor DarkGray
}

# 自定义密码（通过环境变量注入）
if ($env:POSTGRES_PASSWORD) {
    $runArgs += "-e"
    $runArgs += "POSTGRES_PASSWORD=$env:POSTGRES_PASSWORD"
    Write-Host "  POSTGRES_PASSWORD: ****" -ForegroundColor DarkGray
}
if ($env:MINIO_ROOT_PASSWORD) {
    $runArgs += "-e"
    $runArgs += "MINIO_ROOT_PASSWORD=$env:MINIO_ROOT_PASSWORD"
    Write-Host "  MINIO_ROOT_PASSWORD: ****" -ForegroundColor DarkGray
}

$runArgs += $imageTag

docker @runArgs

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "  Start failed!" -ForegroundColor Red
    exit 1
}

# 等待服务启动
Write-Host ""
Write-Host "Waiting for services to start..."
Start-Sleep -Seconds 5

# 健康检查
try {
    $response = Invoke-WebRequest -Uri "http://localhost:${Port}" -TimeoutSec 5 -UseBasicParsing -ErrorAction SilentlyContinue
    Write-Host "  HTTP check: OK (status $($response.StatusCode))" -ForegroundColor Green
} catch {
    Write-Host "  HTTP check: starting up... (may take a moment)" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi is running!"
Write-Host "  http://localhost:${Port}"
Write-Host "========================================"
Write-Host ""
Write-Host "  Logs:    .\deploy.ps1 -Logs"
Write-Host "  Stop:    .\deploy.ps1 -Stop"
Write-Host "  Restart: .\deploy.ps1 -Restart"
Write-Host ""
