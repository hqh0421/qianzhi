# Qianzhi Bundle Build Script
# Purpose:
#   - Build custom web/backend images
#   - Pull third-party dependency images used by compose
#   - Export all images + compose/config files into one downloadable bundle
#   - Push images to remote registry
#
# Usage:
#   .\scripts\build.ps1
#   .\scripts\build.ps1 -Version 1.0
#   .\scripts\build.ps1 -Save
#   .\scripts\build.ps1 -Version 1.0 -Save
#   .\scripts\build.ps1 -NoCache
#   .\scripts\build.ps1 -Push
#   .\scripts\build.ps1 -Version 1.0 -Push

param(
    [string]$Version = "",
    [switch]$Save,
    [switch]$NoCache,
    [switch]$Push
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$tag = if ($Version) { $Version } else { "latest" }

# 镜像仓库配置
$registry = "crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com"
$namespace = "qianzhi0127"
$registryPrefix = "$registry/$namespace"

# 本地镜像名称
$backendImageLatest = "qianzhi-backend:v1"
$webImageLatest = "qianzhi-web:v1"
$skillRunnerImageLatest = "qianzhi-skill-runner:v1"
$backendImageVersion = "qianzhi-backend:$tag"
$webImageVersion = "qianzhi-web:$tag"
$skillRunnerImageVersion = "qianzhi-skill-runner:$tag"

# 远程镜像名称
$backendRemoteLatest = "$registryPrefix/qianzhi-backend:v1"
$webRemoteLatest = "$registryPrefix/qianzhi-web:v1"
$skillRunnerRemoteLatest = "$registryPrefix/qianzhi-skill-runner:v1"
$backendRemoteVersion = "$registryPrefix/qianzhi-backend:$tag"
$webRemoteVersion = "$registryPrefix/qianzhi-web:$tag"
$skillRunnerRemoteVersion = "$registryPrefix/qianzhi-skill-runner:$tag"

# 第三方镜像列表
$tpOriginal = @("nginx:alpine", "langgenius/dify-sandbox:0.2.12", "docker.1ms.run/pgvector/pgvector:pg16", "redis:7-alpine", "minio/minio:latest")
$tpLocal = @("qianzhi-nginx:v1", "qianzhi-sandbox:v1", "qianzhi-postgres:v1", "qianzhi-redis:v1", "qianzhi-minio:v1")

# Bundle 中需要导出的所有镜像
$bundleImages = @($backendImageLatest, $webImageLatest, $skillRunnerImageLatest)
$bundleImages += $tpLocal

function Invoke-Docker {
    param(
        [string[]]$CommandArgs,
        [string]$ErrorMessage
    )

    docker @CommandArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "  $ErrorMessage" -ForegroundColor Red
        exit 1
    }
}

function Copy-BundleFile {
    param(
        [string]$Source,
        [string]$Destination
    )

    $destDir = Split-Path -Parent $Destination
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir | Out-Null
    }
    Copy-Item -Path $Source -Destination $Destination -Force
}

function Test-ProductionCompose {
    $composeFile = Join-Path $root "docker/docker-compose.bundle.yaml"
    $originalToken = [Environment]::GetEnvironmentVariable("SKILL_RUNNER_INTERNAL_TOKEN", "Process")
    try {
        if (-not $originalToken) {
            $env:SKILL_RUNNER_INTERNAL_TOKEN = "build-validation-only"
        }

        docker compose -f $composeFile config --quiet
        if ($LASTEXITCODE -ne 0) {
            throw "Production Compose validation failed."
        }

        $services = @(docker compose -f $composeFile config --services)
        if ($LASTEXITCODE -ne 0 -or $services -notcontains "qianzhi-skill-runner") {
            throw "Production Compose does not include qianzhi-skill-runner."
        }

        $images = @(docker compose -f $composeFile config --images)
        if ($LASTEXITCODE -ne 0 -or $images -notcontains $skillRunnerRemoteLatest) {
            throw "Production Compose does not reference $skillRunnerRemoteLatest."
        }
    } finally {
        if ($null -eq $originalToken) {
            Remove-Item Env:SKILL_RUNNER_INTERNAL_TOKEN -ErrorAction SilentlyContinue
        } else {
            $env:SKILL_RUNNER_INTERNAL_TOKEN = $originalToken
        }
    }
}

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Stack Bundle Builder"
Write-Host "========================================"
Write-Host ""

Write-Host "Validating production Compose (including Skill Runner) ..."
Test-ProductionCompose
Write-Host "  Production Compose is valid and includes Skill Runner." -ForegroundColor Green
Write-Host ""

Write-Host "[1/6] Building backend image ..."
# 检查并删除本地旧版本
docker image inspect $backendImageLatest *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "  Found existing $backendImageLatest, removing ..." -ForegroundColor Yellow
    docker rmi -f $backendImageLatest
}
if ($Version) {
    docker image inspect $backendImageVersion *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Found existing $backendImageVersion, removing ..." -ForegroundColor Yellow
        docker rmi -f $backendImageVersion
    }
}
$backendArgs = @("build", "-f", "$root\backend\Dockerfile", "-t", $backendImageLatest)
if ($NoCache) {
    $backendArgs += "--no-cache"
    Write-Host "  backend: no cache" -ForegroundColor DarkGray
}
$backendArgs += "$root\backend"
Invoke-Docker -CommandArgs $backendArgs -ErrorMessage "Backend image build failed!"
Write-Host "  Built: $backendImageLatest" -ForegroundColor Green

Write-Host ""
Write-Host "[2/6] Building Skill Runner image ..."
# 检查并删除本地旧版本
docker image inspect $skillRunnerImageLatest *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "  Found existing $skillRunnerImageLatest, removing ..." -ForegroundColor Yellow
    docker rmi -f $skillRunnerImageLatest
}
if ($Version) {
    docker image inspect $skillRunnerImageVersion *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Found existing $skillRunnerImageVersion, removing ..." -ForegroundColor Yellow
        docker rmi -f $skillRunnerImageVersion
    }
}
$skillRunnerRoot = "$root\backend\runtimes\skill_runner"
$skillRunnerArgs = @("build", "-f", "$skillRunnerRoot\Dockerfile", "-t", $skillRunnerImageLatest)
if ($NoCache) {
    $skillRunnerArgs += "--no-cache"
    Write-Host "  skill-runner: no cache" -ForegroundColor DarkGray
}
$skillRunnerArgs += $skillRunnerRoot
Invoke-Docker -CommandArgs $skillRunnerArgs -ErrorMessage "Skill Runner image build failed!"
Write-Host "  Built: $skillRunnerImageLatest" -ForegroundColor Green

Write-Host ""
Write-Host "[3/6] Building web image ..."
# 检查并删除本地旧版本
docker image inspect $webImageLatest *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "  Found existing $webImageLatest, removing ..." -ForegroundColor Yellow
    docker rmi -f $webImageLatest
}
if ($Version) {
    docker image inspect $webImageVersion *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Found existing $webImageVersion, removing ..." -ForegroundColor Yellow
        docker rmi -f $webImageVersion
    }
}
$webArgs = @("build", "-f", "$root\apps\web\Dockerfile", "-t", $webImageLatest)
if ($NoCache) {
    $webArgs += "--no-cache"
    Write-Host "  web: no cache" -ForegroundColor DarkGray
}
$webArgs += "$root"
Invoke-Docker -CommandArgs $webArgs -ErrorMessage "Web image build failed!"
Write-Host "  Built: $webImageLatest" -ForegroundColor Green

Write-Host ""
Write-Host "[4/6] Pulling third-party images and re-tagging ..."
for ($i = 0; $i -lt $tpOriginal.Count; $i++) {
    $originalImage = $tpOriginal[$i]
    $localImage = $tpLocal[$i]
    
    # 检查是否有本地镜像，如果没有就拉取
    docker image inspect $originalImage *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  Pulling: $originalImage" -ForegroundColor DarkGray
        Invoke-Docker -CommandArgs @("pull", $originalImage) -ErrorMessage "Failed to pull image $originalImage"
    } else {
        Write-Host "  Using local image: $originalImage" -ForegroundColor DarkGray
    }
    
    # 删除旧的本地标记（如果存在）
    docker image inspect $localImage *> $null
    if ($LASTEXITCODE -eq 0) {
        docker rmi -f $localImage
    }
    
    # 重新标记为 qianzhi 开头的镜像
    Invoke-Docker -CommandArgs @("tag", $originalImage, $localImage) -ErrorMessage "Failed to tag $originalImage to $localImage"
    Write-Host "  Re-tagged: $originalImage -> $localImage" -ForegroundColor Green
}
Write-Host "  All third-party images ready." -ForegroundColor Green

if ($Version) {
    docker tag $backendImageLatest $backendImageVersion
    docker tag $webImageLatest $webImageVersion
    docker tag $skillRunnerImageLatest $skillRunnerImageVersion
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "  Version tag failed!" -ForegroundColor Red
        exit 1
    }
    Write-Host ""
    Write-Host "  Tagged: $backendImageVersion" -ForegroundColor Green
    Write-Host "  Tagged: $webImageVersion" -ForegroundColor Green
    Write-Host "  Tagged: $skillRunnerImageVersion" -ForegroundColor Green
}

if (-not $Save) {
    Write-Host ""
    Write-Host "[5/6] Skipping bundle export (use -Save to generate delivery package)" -ForegroundColor DarkGray
} else {
    $distDir = Join-Path $root "dist"
    $bundleDir = Join-Path $distDir "qianzhi-stack-$tag"
    $zipFile = Join-Path $distDir "qianzhi-stack-$tag.zip"
    $imagesTar = Join-Path $bundleDir "images.tar"
    $readmeFile = Join-Path $bundleDir "README.txt"

    if (Test-Path $bundleDir) { Remove-Item -LiteralPath $bundleDir -Recurse -Force }
    if (Test-Path $zipFile) { Remove-Item -LiteralPath $zipFile -Force }
    if (-not (Test-Path $distDir)) { New-Item -ItemType Directory -Path $distDir | Out-Null }
    New-Item -ItemType Directory -Path $bundleDir | Out-Null

    Write-Host ""
    Write-Host "[5/6] Exporting stack bundle ..."
    $saveArgs = @("save", "-o", $imagesTar) + $bundleImages
    Invoke-Docker -CommandArgs $saveArgs -ErrorMessage "Image bundle export failed!"

    Copy-BundleFile -Source (Join-Path $root "docker/docker-compose.bundle.yaml") -Destination (Join-Path $bundleDir "docker-compose.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker/nginx/nginx.conf") -Destination (Join-Path $bundleDir "nginx/nginx.conf")
    Copy-BundleFile -Source (Join-Path $root "docker/volumes/sandbox/conf/config.yaml") -Destination (Join-Path $bundleDir "volumes/sandbox/conf/config.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker/volumes/sandbox/dependencies/python-requirements.txt") -Destination (Join-Path $bundleDir "volumes/sandbox/dependencies/python-requirements.txt")

    @"
Qianzhi stack bundle
1. docker load -i images.tar
2. Set a random SKILL_RUNNER_INTERNAL_TOKEN environment variable.
3. docker compose -f docker-compose.yaml up -d
Included custom images:
- $backendImageLatest
- $webImageLatest
- $skillRunnerImageLatest
Included third-party images (re-tagged):
"@ | Set-Content -Path $readmeFile -Encoding UTF8

foreach ($img in $tpLocal) {
    "- $img" | Add-Content -Path $readmeFile -Encoding UTF8
}

    # Compress-Archive 有文件大小限制（~2GB），images.tar 通常更大，改用 tar 创建 zip
    Push-Location $distDir
    tar -a -c -f $zipFile (Split-Path $bundleDir -Leaf)
    Pop-Location
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "  Zip creation failed!" -ForegroundColor Red
        exit 1
    }

    $tarSize = [math]::Round((Get-Item $imagesTar).Length / 1MB, 1)
    $zipSize = [math]::Round((Get-Item $zipFile).Length / 1MB, 1)
    Write-Host "  images.tar ($tarSize MB)" -ForegroundColor Green
    Write-Host "  $zipFile ($zipSize MB)" -ForegroundColor Green
}

if (-not $Push) {
    Write-Host ""
    Write-Host "[6/6] Skipping push to registry (use -Push to push images)" -ForegroundColor DarkGray
} else {
    Write-Host ""
    Write-Host "[6/6] Pushing images to registry ..."
    Write-Host "  Registry: $registry" -ForegroundColor DarkGray
    Write-Host "  Namespace: $namespace" -ForegroundColor DarkGray
    Write-Host ""

    # 标记远程镜像
    Write-Host "  Tagging images for remote registry ..."
    Invoke-Docker -CommandArgs @("tag", $backendImageLatest, $backendRemoteLatest) -ErrorMessage "Failed to tag $backendImageLatest to $backendRemoteLatest"
    Invoke-Docker -CommandArgs @("tag", $webImageLatest, $webRemoteLatest) -ErrorMessage "Failed to tag $webImageLatest to $webRemoteLatest"
    Invoke-Docker -CommandArgs @("tag", $skillRunnerImageLatest, $skillRunnerRemoteLatest) -ErrorMessage "Failed to tag $skillRunnerImageLatest to $skillRunnerRemoteLatest"
    if ($Version) {
        Invoke-Docker -CommandArgs @("tag", $backendImageLatest, $backendRemoteVersion) -ErrorMessage "Failed to tag $backendImageLatest to $backendRemoteVersion"
        Invoke-Docker -CommandArgs @("tag", $webImageLatest, $webRemoteVersion) -ErrorMessage "Failed to tag $webImageLatest to $webRemoteVersion"
        Invoke-Docker -CommandArgs @("tag", $skillRunnerImageLatest, $skillRunnerRemoteVersion) -ErrorMessage "Failed to tag $skillRunnerImageLatest to $skillRunnerRemoteVersion"
    }
    
    # 标记第三方镜像为远程格式
    for ($i = 0; $i -lt $tpLocal.Count; $i++) {
        $localImage = $tpLocal[$i]
        $remoteImage = "$registryPrefix/$localImage"
        Invoke-Docker -CommandArgs @("tag", $localImage, $remoteImage) -ErrorMessage "Failed to tag $localImage to $remoteImage"
        Write-Host "  Tagged: $localImage -> $remoteImage" -ForegroundColor Green
    }
    
    Write-Host "  Tagged successfully" -ForegroundColor Green
    Write-Host ""

    # 推送镜像
    Write-Host "  Pushing backend image ..."
    Invoke-Docker -CommandArgs @("push", $backendRemoteLatest) -ErrorMessage "Failed to push backend image"
    Write-Host "  Pushed: $backendRemoteLatest" -ForegroundColor Green

    Write-Host "  Pushing web image ..."
    Invoke-Docker -CommandArgs @("push", $webRemoteLatest) -ErrorMessage "Failed to push web image"
    Write-Host "  Pushed: $webRemoteLatest" -ForegroundColor Green

    Write-Host "  Pushing skill-runner image ..."
    Invoke-Docker -CommandArgs @("push", $skillRunnerRemoteLatest) -ErrorMessage "Failed to push skill-runner image"
    Write-Host "  Pushed: $skillRunnerRemoteLatest" -ForegroundColor Green

    if ($Version) {
        Write-Host ""
        Write-Host "  Pushing version tags ..."
        Invoke-Docker -CommandArgs @("push", $backendRemoteVersion) -ErrorMessage "Failed to push backend version image"
        Write-Host "  Pushed: $backendRemoteVersion" -ForegroundColor Green

        Invoke-Docker -CommandArgs @("push", $webRemoteVersion) -ErrorMessage "Failed to push web version image"
        Write-Host "  Pushed: $webRemoteVersion" -ForegroundColor Green

        Invoke-Docker -CommandArgs @("push", $skillRunnerRemoteVersion) -ErrorMessage "Failed to push skill-runner version image"
        Write-Host "  Pushed: $skillRunnerRemoteVersion" -ForegroundColor Green
    }
    
    Write-Host ""
    Write-Host "  Pushing third-party images ..."
    for ($i = 0; $i -lt $tpLocal.Count; $i++) {
        $remoteImage = "$registryPrefix/$($tpLocal[$i])"
        Invoke-Docker -CommandArgs @("push", $remoteImage) -ErrorMessage "Failed to push $remoteImage"
        Write-Host "  Pushed: $remoteImage" -ForegroundColor Green
    }

    Write-Host ""
    Write-Host "  All images pushed successfully!" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Note: Make sure you are logged in to the registry first" -ForegroundColor Yellow
    Write-Host "  docker login --username=hqhsec $registry" -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "========================================"
Write-Host "  Stack Images"
Write-Host "========================================"
Write-Host ""
docker images --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}\t{{.CreatedAt}}" | Select-String "qianzhi-"
Write-Host ""
Write-Host "  Build complete."
Write-Host ""
