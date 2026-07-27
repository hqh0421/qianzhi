# Qianzhi Bundle Build Script
# Purpose:
#   - Build custom web/backend images
#   - Pull third-party dependency images used by compose
#   - Export all images + compose/config files into one downloadable bundle
#
# Usage:
#   .\scripts\build.ps1
#   .\scripts\build.ps1 -Version 1.0
#   .\scripts\build.ps1 -Save
#   .\scripts\build.ps1 -Version 1.0 -Save
#   .\scripts\build.ps1 -NoCache

param(
    [string]$Version = "",
    [switch]$Save,
    [switch]$NoCache
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$tag = if ($Version) { $Version } else { "latest" }

$backendImageLatest = "qianzhi-backend:v1"
$webImageLatest = "qianzhi-web:v1"
$skillRunnerImageLatest = "qianzhi-skill-runner:v1"
$backendImageVersion = "qianzhi-backend:$tag"
$webImageVersion = "qianzhi-web:$tag"
$skillRunnerImageVersion = "qianzhi-skill-runner:$tag"

$thirdPartyImages = @(
    "nginx:alpine",
    "langgenius/dify-sandbox:0.2.12",
    "docker.1ms.run/pgvector/pgvector:pg16",
    "redis:7-alpine",
    "minio/minio:latest"
)

$bundleImages = @(
    $backendImageLatest,
    $webImageLatest,
    $skillRunnerImageLatest
) + $thirdPartyImages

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

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi Stack Bundle Builder"
Write-Host "========================================"
Write-Host ""

Write-Host "[1/5] Building backend image ..."
$backendArgs = @("build", "-f", "$root\backend\Dockerfile", "-t", $backendImageLatest)
if ($NoCache) {
    $backendArgs += "--no-cache"
    Write-Host "  backend: no cache" -ForegroundColor DarkGray
}
$backendArgs += "$root\backend"
Invoke-Docker -CommandArgs $backendArgs -ErrorMessage "Backend image build failed!"
Write-Host "  Built: $backendImageLatest" -ForegroundColor Green

Write-Host ""
Write-Host "[2/5] Building Skill Runner image ..."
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
Write-Host "[3/5] Building web image ..."
$webArgs = @("build", "-f", "$root\apps\web\Dockerfile", "-t", $webImageLatest)
if ($NoCache) {
    $webArgs += "--no-cache"
    Write-Host "  web: no cache" -ForegroundColor DarkGray
}
$webArgs += $root
Invoke-Docker -CommandArgs $webArgs -ErrorMessage "Web image build failed!"
Write-Host "  Built: $webImageLatest" -ForegroundColor Green

Write-Host ""
Write-Host "[4/5] Pulling third-party images ..."
foreach ($image in $thirdPartyImages) {
    docker image inspect $image *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Using local image: $image" -ForegroundColor DarkGray
        continue
    }

    Write-Host "  Pulling: $image" -ForegroundColor DarkGray
    Invoke-Docker -CommandArgs @("pull", $image) -ErrorMessage "Failed to pull image $image"
}
Write-Host "  Dependency images ready." -ForegroundColor Green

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
    Write-Host "[5/5] Skipping bundle export (use -Save to generate delivery package)" -ForegroundColor DarkGray
} else {
    $distDir = Join-Path $root "dist"
    $bundleDir = Join-Path $distDir "qianzhi-stack-$tag"
    $zipFile = Join-Path $distDir "qianzhi-stack-$tag.zip"
    $imagesTar = Join-Path $bundleDir "images.tar"
    $readmeFile = Join-Path $bundleDir "README.txt"

    if (Test-Path $bundleDir) {
        Remove-Item -LiteralPath $bundleDir -Recurse -Force
    }
    if (Test-Path $zipFile) {
        Remove-Item -LiteralPath $zipFile -Force
    }
    if (-not (Test-Path $distDir)) {
        New-Item -ItemType Directory -Path $distDir | Out-Null
    }
    New-Item -ItemType Directory -Path $bundleDir | Out-Null

    Write-Host ""
    Write-Host "[5/5] Exporting stack bundle ..."
    $saveArgs = @("save", "-o", $imagesTar) + $bundleImages
    Invoke-Docker -CommandArgs $saveArgs -ErrorMessage "Image bundle export failed!"

    Copy-BundleFile -Source (Join-Path $root "docker\docker-compose.bundle.yaml") -Destination (Join-Path $bundleDir "docker-compose.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker\nginx\nginx.conf") -Destination (Join-Path $bundleDir "nginx\nginx.conf")
    Copy-BundleFile -Source (Join-Path $root "docker\volumes\sandbox\conf\config.yaml") -Destination (Join-Path $bundleDir "volumes\sandbox\conf\config.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker\volumes\sandbox\dependencies\python-requirements.txt") -Destination (Join-Path $bundleDir "volumes\sandbox\dependencies\python-requirements.txt")

    @"
Qianzhi stack bundle

1. docker load -i images.tar
2. Set a random SKILL_RUNNER_INTERNAL_TOKEN environment variable.
3. docker compose -f docker-compose.yaml up -d

Included custom images:
- $backendImageLatest
- $webImageLatest
- $skillRunnerImageLatest

Included third-party images:
- nginx:alpine
- langgenius/dify-sandbox:0.2.12
- docker.1ms.run/pgvector/pgvector:pg16
- redis:7-alpine
- minio/minio:latest
"@ | Set-Content -Path $readmeFile -Encoding UTF8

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

Write-Host ""
Write-Host "========================================"
Write-Host "  Stack Images"
Write-Host "========================================"
Write-Host ""
docker images --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}\t{{.CreatedAt}}" | Select-String "qianzhi-backend|qianzhi-web|qianzhi-skill-runner|nginx|dify-sandbox|pgvector|redis|minio"

Write-Host ""
Write-Host "  Build complete."
Write-Host ""
