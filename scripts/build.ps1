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
#   .\scripts\build.ps1 -Only backend                    # 只构建 backend
#   .\scripts\build.ps1 -Only backend,web -Push          # 构建并推送 backend 和 web
#   .\scripts\build.ps1 -Only skill-runner,rpa-worker -Version 1.0
#   .\scripts\build.ps1 -SkipBuild -Push                 # 纯推送，不构建（使用已有镜像）
#   .\scripts\build.ps1 -SkipBuild -Only backend -Push   # 只推送 backend，不构建

param(
    [string]$Version = "",
    [switch]$Save,
    [switch]$NoCache,
    [switch]$Push,
    [switch]$SkipBuild,
    [string[]]$Only = @()
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$tag = if ($Version) { $Version } else { "latest" }

# 判断是否应该构建指定镜像
function Test-ShouldBuild {
    param([string]$ImageName)
    if ($Only.Count -eq 0) { return $true }
    return $Only -contains $ImageName
}

# 验证 -Only 参数
$validImages = @("backend", "web", "skill-runner", "rpa-worker")
foreach ($img in $Only) {
    if ($validImages -notcontains $img) {
        Write-Host "Error: Invalid image name '$img'. Valid options: $($validImages -join ', ')" -ForegroundColor Red
        exit 1
    }
}

if ($Only.Count -gt 0) {
    Write-Host "Building only: $($Only -join ', ')" -ForegroundColor Cyan
}

# 镜像仓库配置
$registry = "crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com"
$namespace = "qianzhi0127"
$registryPrefix = "$registry/$namespace"

# 本地镜像名称
$backendImageLatest = "qianzhi-backend:v1"
$webImageLatest = "qianzhi-web:v1"
$skillRunnerImageLatest = "qianzhi-skill-runner:v1"
$rpaWorkerImageLatest = "qianzhi-rpa-worker:v1"
$backendImageVersion = "qianzhi-backend:$tag"
$webImageVersion = "qianzhi-web:$tag"
$skillRunnerImageVersion = "qianzhi-skill-runner:$tag"
$rpaWorkerImageVersion = "qianzhi-rpa-worker:$tag"

# 远程镜像名称
$backendRemoteLatest = "$registryPrefix/qianzhi-backend:v1"
$webRemoteLatest = "$registryPrefix/qianzhi-web:v1"
$skillRunnerRemoteLatest = "$registryPrefix/qianzhi-skill-runner:v1"
$rpaWorkerRemoteLatest = "$registryPrefix/qianzhi-rpa-worker:v1"
$backendRemoteVersion = "$registryPrefix/qianzhi-backend:$tag"
$webRemoteVersion = "$registryPrefix/qianzhi-web:$tag"
$skillRunnerRemoteVersion = "$registryPrefix/qianzhi-skill-runner:$tag"
$rpaWorkerRemoteVersion = "$registryPrefix/qianzhi-rpa-worker:$tag"

# 第三方镜像列表
$tpOriginal = @("nginx:alpine", "langgenius/dify-sandbox:0.2.12", "docker.1ms.run/pgvector/pgvector:pg16", "redis:7-alpine", "minio/minio:latest", "blazordevlab/paddleocrapi:latest", "searxng/searxng:latest", "ghcr.io/steel-dev/steel-browser:latest")
$tpLocal = @("qianzhi-nginx:v1", "qianzhi-sandbox:v1", "qianzhi-postgres:v1", "qianzhi-redis:v1", "qianzhi-minio:v1", "qianzhi-paddleocr:v1", "qianzhi-searxng:v1", "qianzhi-steel-browser:v1")

# Bundle 中需要导出的所有镜像
$bundleImages = @($backendImageLatest, $webImageLatest, $skillRunnerImageLatest, $rpaWorkerImageLatest)
$bundleImages += $tpLocal

function Invoke-Docker {
    param(
        [string[]]$CommandArgs,
        [string]$ErrorMessage
    )

    # docker 可能向 stderr 输出警告信息，临时关闭 Stop 模式避免误中断
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        docker @CommandArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Host ""
            Write-Host "  $ErrorMessage" -ForegroundColor Red
            exit 1
        }
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Test-ImageExists {
    param([string]$Image)

    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        docker image inspect $Image *> $null
        return ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Test-RemoteImageUpToDate {
    param([string]$LocalImage, [string]$RemoteImage)

    # 比对本地镜像 config digest 与远程 manifest 中的 config digest,
    # 一致则说明远程已是同一镜像,跳过推送。
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $localId = docker image inspect --format '{{.Id}}' $LocalImage 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $localId) { return $false }

        $remoteManifestJson = docker manifest inspect $RemoteImage 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $remoteManifestJson) { return $false }

        $remoteManifest = $remoteManifestJson | ConvertFrom-Json
        $remoteConfigDigest = $remoteManifest.config.digest
        if (-not $remoteConfigDigest) { return $false }

        return ($localId -eq $remoteConfigDigest)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Remove-RegistryTag {
    param(
        [string]$RemoteImage,
        [string]$KeepImage
    )

    # 推送完成后清理本地 crpi- 前缀别名。只有当保留的短名 tag 与远程 tag
    # 指向同一镜像时才删除,避免误删镜像层。
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if (-not (Test-ImageExists $RemoteImage)) { return }
        $remoteId = docker image inspect --format '{{.Id}}' $RemoteImage 2>$null
        $keepId = docker image inspect --format '{{.Id}}' $KeepImage 2>$null
        if (-not $keepId -or $remoteId -ne $keepId) {
            Write-Host "  Skipped removing $RemoteImage (differs from $KeepImage)" -ForegroundColor Yellow
            return
        }
        docker rmi $RemoteImage *> $null
        Write-Host "  Removed local tag: $RemoteImage" -ForegroundColor DarkGray
    } finally {
        $ErrorActionPreference = $previousPreference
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
    # Compose 中所有 ${VAR:?} 强制插值变量:校验时若环境未设置则注入占位值。
    # 真实凭据只存在于部署机 docker/.env,构建机无需持有。
    $placeholderVars = @(
        "SECRET_KEY",
        "POSTGRES_PASSWORD",
        "REDIS_PASSWORD",
        "MINIO_ROOT_USER",
        "MINIO_ROOT_PASSWORD",
        "CODE_EXECUTION_API_KEY",
        "SKILL_RUNNER_INTERNAL_TOKEN",
        "API_ENCRYPTION_KEY",
        "INTEGRATION_OAUTH_CALLBACK_BASE_URL",
        "RPA_WORKER_INTERNAL_TOKEN",
        "RPA_BROWSER_PUBLIC_DOMAIN"
    )
    $originalValues = @{}
    try {
        foreach ($name in $placeholderVars) {
            $originalValues[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
            if (-not $originalValues[$name]) {
                [Environment]::SetEnvironmentVariable($name, "build-validation-only", "Process")
            }
        }

        docker compose -f $composeFile config --quiet
        if ($LASTEXITCODE -ne 0) {
            throw "Production Compose validation failed."
        }

        $services = @(docker compose -f $composeFile config --services)
        if ($LASTEXITCODE -ne 0 -or $services -notcontains "qianzhi-skill-runner" -or $services -notcontains "rpa-worker" -or $services -notcontains "steel-browser") {
            throw "Production Compose does not include the complete Skill/RPA runtime."
        }

        $images = @(docker compose -f $composeFile config --images)
        if ($LASTEXITCODE -ne 0 -or $images -notcontains $skillRunnerRemoteLatest) {
            throw "Production Compose does not reference $skillRunnerRemoteLatest."
        }
        if ($images -notcontains $rpaWorkerRemoteLatest) {
            throw "Production Compose does not reference $rpaWorkerRemoteLatest."
        }
    } finally {
        foreach ($name in $placeholderVars) {
            if ($null -eq $originalValues[$name]) {
                [Environment]::SetEnvironmentVariable($name, $null, "Process")
            } else {
                [Environment]::SetEnvironmentVariable($name, $originalValues[$name], "Process")
            }
        }
    }
}

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Stack Bundle Builder"
Write-Host "========================================"
Write-Host ""

if ($SkipBuild) {
    Write-Host "  SkipBuild mode: skipping image builds, using existing local images." -ForegroundColor Cyan
    Write-Host ""
} else {
    Write-Host "Validating production Compose (including Skill Runner) ..."
    Test-ProductionCompose
    Write-Host "  Production Compose is valid and includes Skill Runner." -ForegroundColor Green
    Write-Host ""
}

Write-Host "[1/6] Building backend image ..."
if ($SkipBuild -or -not (Test-ShouldBuild "backend")) {
    Write-Host "  Skipped" -ForegroundColor DarkGray
} else {
    # 检查并删除本地旧版本
    if (Test-ImageExists $backendImageLatest) {
        Write-Host "  Found existing $backendImageLatest, removing ..." -ForegroundColor Yellow
        docker rmi -f $backendImageLatest
    }
    if ($Version -and (Test-ImageExists $backendImageVersion)) {
        Write-Host "  Found existing $backendImageVersion, removing ..." -ForegroundColor Yellow
        docker rmi -f $backendImageVersion
    }
    $backendArgs = @("build", "--provenance=false", "-f", "$root\backend\Dockerfile", "-t", $backendImageLatest)
    if ($NoCache) {
        $backendArgs += "--no-cache"
        Write-Host "  backend: no cache" -ForegroundColor DarkGray
    }
    $backendArgs += "$root\backend"
    Invoke-Docker -CommandArgs $backendArgs -ErrorMessage "Backend image build failed!"
    Write-Host "  Built: $backendImageLatest" -ForegroundColor Green
}

Write-Host ""
Write-Host "[2/6] Building Skill Runner image ..."
if ($SkipBuild -or -not (Test-ShouldBuild "skill-runner")) {
    Write-Host "  Skipped" -ForegroundColor DarkGray
} else {
    # 检查并删除本地旧版本
    if (Test-ImageExists $skillRunnerImageLatest) {
        Write-Host "  Found existing $skillRunnerImageLatest, removing ..." -ForegroundColor Yellow
        docker rmi -f $skillRunnerImageLatest
    }
    if ($Version -and (Test-ImageExists $skillRunnerImageVersion)) {
        Write-Host "  Found existing $skillRunnerImageVersion, removing ..." -ForegroundColor Yellow
        docker rmi -f $skillRunnerImageVersion
    }
    $skillRunnerRoot = "$root\backend\runtimes\skill_runner"
    $skillRunnerArgs = @("build", "--provenance=false", "-f", "$skillRunnerRoot\Dockerfile", "-t", $skillRunnerImageLatest)
    if ($NoCache) {
        $skillRunnerArgs += "--no-cache"
        Write-Host "  skill-runner: no cache" -ForegroundColor DarkGray
    }
    $skillRunnerArgs += $skillRunnerRoot
    Invoke-Docker -CommandArgs $skillRunnerArgs -ErrorMessage "Skill Runner image build failed!"
    Write-Host "  Built: $skillRunnerImageLatest" -ForegroundColor Green
}

Write-Host ""
Write-Host "[3/7] Building RPA Worker image ..."
if ($SkipBuild -or -not (Test-ShouldBuild "rpa-worker")) {
    Write-Host "  Skipped" -ForegroundColor DarkGray
} else {
    $rpaWorkerRoot = "$root\backend\runtimes\rpa_worker"
    $rpaWorkerArgs = @("build", "--provenance=false", "-f", "$rpaWorkerRoot\Dockerfile", "-t", $rpaWorkerImageLatest)
    if ($NoCache) { $rpaWorkerArgs += "--no-cache" }
    $rpaWorkerArgs += $rpaWorkerRoot
    Invoke-Docker -CommandArgs $rpaWorkerArgs -ErrorMessage "RPA Worker image build failed!"
    Write-Host "  Built: $rpaWorkerImageLatest" -ForegroundColor Green
}

Write-Host ""
Write-Host "[4/7] Building web image ..."
if ($SkipBuild -or -not (Test-ShouldBuild "web")) {
    Write-Host "  Skipped" -ForegroundColor DarkGray
} else {
    # 检查并删除本地旧版本
    if (Test-ImageExists $webImageLatest) {
        Write-Host "  Found existing $webImageLatest, removing ..." -ForegroundColor Yellow
        docker rmi -f $webImageLatest
    }
    if ($Version -and (Test-ImageExists $webImageVersion)) {
        Write-Host "  Found existing $webImageVersion, removing ..." -ForegroundColor Yellow
        docker rmi -f $webImageVersion
    }
    $webArgs = @("build", "--provenance=false", "-f", "$root\frontend\Dockerfile", "-t", $webImageLatest)
    if ($NoCache) {
        $webArgs += "--no-cache"
        Write-Host "  web: no cache" -ForegroundColor DarkGray
    }
    $webArgs += "$root"
    Invoke-Docker -CommandArgs $webArgs -ErrorMessage "Web image build failed!"
    Write-Host "  Built: $webImageLatest" -ForegroundColor Green
}

Write-Host ""
Write-Host "[5/7] Pulling third-party images and re-tagging ..."
if ($SkipBuild) {
    Write-Host "  Skipped" -ForegroundColor DarkGray
} else {
    for ($i = 0; $i -lt $tpOriginal.Count; $i++) {
        $originalImage = $tpOriginal[$i]
        $localImage = $tpLocal[$i]
        
        # 检查是否有本地镜像，如果没有就拉取
        if (-not (Test-ImageExists $originalImage)) {
            Write-Host "  Pulling: $originalImage" -ForegroundColor DarkGray
            Invoke-Docker -CommandArgs @("pull", $originalImage) -ErrorMessage "Failed to pull image $originalImage"
        } else {
            Write-Host "  Using local image: $originalImage" -ForegroundColor DarkGray
        }

        # 删除旧的本地标记（如果存在）
        if (Test-ImageExists $localImage) {
            docker rmi -f $localImage
        }
        
        # 重新标记为 qianzhi 开头的镜像
        Invoke-Docker -CommandArgs @("tag", $originalImage, $localImage) -ErrorMessage "Failed to tag $originalImage to $localImage"
        Write-Host "  Re-tagged: $originalImage -> $localImage" -ForegroundColor Green
    }
    Write-Host "  All third-party images ready." -ForegroundColor Green
}

if ($Version) {
    Write-Host ""
    Write-Host "  Tagging version images ..."
    if (Test-ShouldBuild "backend") {
        docker tag $backendImageLatest $backendImageVersion
        Write-Host "  Tagged: $backendImageVersion" -ForegroundColor Green
    }
    if (Test-ShouldBuild "web") {
        docker tag $webImageLatest $webImageVersion
        Write-Host "  Tagged: $webImageVersion" -ForegroundColor Green
    }
    if (Test-ShouldBuild "skill-runner") {
        docker tag $skillRunnerImageLatest $skillRunnerImageVersion
        Write-Host "  Tagged: $skillRunnerImageVersion" -ForegroundColor Green
    }
    if (Test-ShouldBuild "rpa-worker") {
        docker tag $rpaWorkerImageLatest $rpaWorkerImageVersion
        Write-Host "  Tagged: $rpaWorkerImageVersion" -ForegroundColor Green
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "  Version tag failed!" -ForegroundColor Red
        exit 1
    }
}

if (-not $Save) {
    Write-Host ""
    Write-Host "[6/7] Skipping bundle export (use -Save to generate delivery package)" -ForegroundColor DarkGray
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
    Write-Host "[6/7] Exporting stack bundle ..."
    $saveArgs = @("save", "-o", $imagesTar) + $bundleImages
    Invoke-Docker -CommandArgs $saveArgs -ErrorMessage "Image bundle export failed!"

    Copy-BundleFile -Source (Join-Path $root "docker/docker-compose.bundle.yaml") -Destination (Join-Path $bundleDir "docker-compose.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker/nginx/nginx.conf") -Destination (Join-Path $bundleDir "nginx/nginx.conf")
    Copy-BundleFile -Source (Join-Path $root "docker/volumes/sandbox/conf/config.yaml") -Destination (Join-Path $bundleDir "volumes/sandbox/conf/config.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker/volumes/sandbox/dependencies/python-requirements.txt") -Destination (Join-Path $bundleDir "volumes/sandbox/dependencies/python-requirements.txt")

    @"
Qianzhi stack bundle
1. docker load -i images.tar
2. Create a .env file next to docker-compose.yaml with strong random values for:
   SECRET_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD, MINIO_ROOT_USER,
   MINIO_ROOT_PASSWORD, CODE_EXECUTION_API_KEY, SKILL_RUNNER_INTERNAL_TOKEN,
   RPA_WORKER_INTERNAL_TOKEN, RPA_BROWSER_PUBLIC_DOMAIN,
   API_ENCRYPTION_KEY, INTEGRATION_OAUTH_CALLBACK_BASE_URL
   (note: POSTGRES_PASSWORD must match the password already set inside an
    existing pgdata volume; MINIO root credentials must match an existing
    minio_data volume or MinIO will fail to start)
3. docker compose -f docker-compose.yaml up -d
Included custom images:
- $backendImageLatest
- $webImageLatest
- $skillRunnerImageLatest
- $rpaWorkerImageLatest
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
    Write-Host "[7/7] Skipping push to registry (use -Push to push images)" -ForegroundColor DarkGray
} else {
    Write-Host ""
    Write-Host "[7/7] Pushing images to registry ..."
    Write-Host "  Registry: $registry" -ForegroundColor DarkGray
    Write-Host "  Namespace: $namespace" -ForegroundColor DarkGray
    Write-Host ""

    # 标记远程镜像
    Write-Host "  Tagging images for remote registry ..."
    if (Test-ShouldBuild "backend") {
        Invoke-Docker -CommandArgs @("tag", $backendImageLatest, $backendRemoteLatest) -ErrorMessage "Failed to tag $backendImageLatest to $backendRemoteLatest"
        if ($Version) {
            Invoke-Docker -CommandArgs @("tag", $backendImageLatest, $backendRemoteVersion) -ErrorMessage "Failed to tag $backendImageLatest to $backendRemoteVersion"
        }
    }
    if (Test-ShouldBuild "web") {
        Invoke-Docker -CommandArgs @("tag", $webImageLatest, $webRemoteLatest) -ErrorMessage "Failed to tag $webImageLatest to $webRemoteLatest"
        if ($Version) {
            Invoke-Docker -CommandArgs @("tag", $webImageLatest, $webRemoteVersion) -ErrorMessage "Failed to tag $webImageLatest to $webRemoteVersion"
        }
    }
    if (Test-ShouldBuild "skill-runner") {
        Invoke-Docker -CommandArgs @("tag", $skillRunnerImageLatest, $skillRunnerRemoteLatest) -ErrorMessage "Failed to tag $skillRunnerImageLatest to $skillRunnerRemoteLatest"
        if ($Version) {
            Invoke-Docker -CommandArgs @("tag", $skillRunnerImageLatest, $skillRunnerRemoteVersion) -ErrorMessage "Failed to tag $skillRunnerImageLatest to $skillRunnerRemoteVersion"
        }
    }
    if (Test-ShouldBuild "rpa-worker") {
        Invoke-Docker -CommandArgs @("tag", $rpaWorkerImageLatest, $rpaWorkerRemoteLatest) -ErrorMessage "Failed to tag RPA Worker image"
        if ($Version) { Invoke-Docker -CommandArgs @("tag", $rpaWorkerImageLatest, $rpaWorkerRemoteVersion) -ErrorMessage "Failed to tag RPA Worker version image" }
    }
    
    # 标记第三方镜像为远程格式（指定 -Only 时跳过，第三方镜像通常在首次全量推送后已在仓库中）
    if ($Only.Count -eq 0) {
        for ($i = 0; $i -lt $tpLocal.Count; $i++) {
            $localImage = $tpLocal[$i]
            $remoteImage = "$registryPrefix/$localImage"
            Invoke-Docker -CommandArgs @("tag", $localImage, $remoteImage) -ErrorMessage "Failed to tag $localImage to $remoteImage"
            Write-Host "  Tagged: $localImage -> $remoteImage" -ForegroundColor Green
        }
    } else {
        Write-Host "  Skipping third-party image tagging (-Only specified)" -ForegroundColor DarkGray
    }
    
    Write-Host "  Tagged successfully" -ForegroundColor Green
    Write-Host ""

    # 推送镜像
    if (Test-ShouldBuild "backend") {
        Write-Host "  Pushing backend image ..."
        Invoke-Docker -CommandArgs @("push", $backendRemoteLatest) -ErrorMessage "Failed to push backend image"
        Write-Host "  Pushed: $backendRemoteLatest" -ForegroundColor Green
        if ($Version) {
            Invoke-Docker -CommandArgs @("push", $backendRemoteVersion) -ErrorMessage "Failed to push backend version image"
            Write-Host "  Pushed: $backendRemoteVersion" -ForegroundColor Green
        }
    }

    if (Test-ShouldBuild "web") {
        Write-Host "  Pushing web image ..."
        Invoke-Docker -CommandArgs @("push", $webRemoteLatest) -ErrorMessage "Failed to push web image"
        Write-Host "  Pushed: $webRemoteLatest" -ForegroundColor Green
        if ($Version) {
            Invoke-Docker -CommandArgs @("push", $webRemoteVersion) -ErrorMessage "Failed to push web version image"
            Write-Host "  Pushed: $webRemoteVersion" -ForegroundColor Green
        }
    }

    if (Test-ShouldBuild "skill-runner") {
        Write-Host "  Pushing skill-runner image ..."
        Invoke-Docker -CommandArgs @("push", $skillRunnerRemoteLatest) -ErrorMessage "Failed to push skill-runner image"
        Write-Host "  Pushed: $skillRunnerRemoteLatest" -ForegroundColor Green
        if ($Version) {
            Invoke-Docker -CommandArgs @("push", $skillRunnerRemoteVersion) -ErrorMessage "Failed to push skill-runner version image"
            Write-Host "  Pushed: $skillRunnerRemoteVersion" -ForegroundColor Green
        }
    }
    if (Test-ShouldBuild "rpa-worker") {
        Write-Host "  Pushing RPA Worker image ..."
        Invoke-Docker -CommandArgs @("push", $rpaWorkerRemoteLatest) -ErrorMessage "Failed to push RPA Worker image"
        if ($Version) { Invoke-Docker -CommandArgs @("push", $rpaWorkerRemoteVersion) -ErrorMessage "Failed to push RPA Worker version image" }
    }
    
    if ($Only.Count -eq 0) {
        Write-Host ""
        Write-Host "  Pushing third-party images ..."
        for ($i = 0; $i -lt $tpLocal.Count; $i++) {
            $localImage = $tpLocal[$i]
            $remoteImage = "$registryPrefix/$localImage"
            if (Test-RemoteImageUpToDate -LocalImage $localImage -RemoteImage $remoteImage) {
                Write-Host "  Skipped (already up-to-date): $remoteImage" -ForegroundColor DarkGray
                continue
            }
            Invoke-Docker -CommandArgs @("push", $remoteImage) -ErrorMessage "Failed to push $remoteImage"
            Write-Host "  Pushed: $remoteImage" -ForegroundColor Green
        }
    } else {
        Write-Host ""
        Write-Host "  Skipping third-party image push (-Only specified)" -ForegroundColor DarkGray
    }

    # 推送成功后清理本地 crpi- 前缀 tag：这些只是推送用的别名，
    # 镜像层仍由 qianzhi-*:v1 短名持有，删除别名不影响本地镜像。
    Write-Host ""
    Write-Host "  Cleaning up local registry-prefixed tags ..."
    if (Test-ShouldBuild "backend") {
        Remove-RegistryTag -RemoteImage $backendRemoteLatest -KeepImage $backendImageLatest
        if ($Version) { Remove-RegistryTag -RemoteImage $backendRemoteVersion -KeepImage $backendImageLatest }
    }
    if (Test-ShouldBuild "web") {
        Remove-RegistryTag -RemoteImage $webRemoteLatest -KeepImage $webImageLatest
        if ($Version) { Remove-RegistryTag -RemoteImage $webRemoteVersion -KeepImage $webImageLatest }
    }
    if (Test-ShouldBuild "skill-runner") {
        Remove-RegistryTag -RemoteImage $skillRunnerRemoteLatest -KeepImage $skillRunnerImageLatest
        if ($Version) { Remove-RegistryTag -RemoteImage $skillRunnerRemoteVersion -KeepImage $skillRunnerImageLatest }
    }
    if (Test-ShouldBuild "rpa-worker") {
        Remove-RegistryTag -RemoteImage $rpaWorkerRemoteLatest -KeepImage $rpaWorkerImageLatest
        if ($Version) { Remove-RegistryTag -RemoteImage $rpaWorkerRemoteVersion -KeepImage $rpaWorkerImageLatest }
    }
    if ($Only.Count -eq 0) {
        foreach ($localImage in $tpLocal) {
            Remove-RegistryTag -RemoteImage "$registryPrefix/$localImage" -KeepImage $localImage
        }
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
