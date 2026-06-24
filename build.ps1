# Qianzhi One-Click Build Script
# Usage:
#   .\build.ps1                        # Build qianzhi:latest
#   .\build.ps1 -Version 1.0           # Also tag qianzhi:1.0
#   .\build.ps1 -Save                  # Build and export tar to dist/
#   .\build.ps1 -Version 1.0 -Save     # Build + tag + export
#   .\build.ps1 -NoCache               # Build without cache

param(
    [string]$Version = "",
    [switch]$Save,
    [switch]$NoCache
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$imageName = "qianzhi"

Write-Host ""
Write-Host "========================================"
Write-Host "  Qianzhi All-in-One Image Builder"
Write-Host "========================================"
Write-Host ""

# Build args
$buildArgs = @("build", "-f", "$root\docker\Dockerfile", "-t", "${imageName}:latest")
if ($NoCache) {
    $buildArgs += "--no-cache"
}
$buildArgs += $root

# Build image
Write-Host "[1/2] Building ${imageName}:latest ..."
if ($NoCache) {
    Write-Host "  (no cache)" -ForegroundColor DarkGray
}
Write-Host ""

docker @buildArgs

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "  Build failed!" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "  Build succeeded: ${imageName}:latest" -ForegroundColor Green

# Version tag
if ($Version) {
    docker tag "${imageName}:latest" "${imageName}:${Version}"
    Write-Host "  Tagged: ${imageName}:${Version}" -ForegroundColor Green
}

# Export to tar
if ($Save) {
    $saveDir = "$root\dist"
    if (-not (Test-Path $saveDir)) {
        New-Item -ItemType Directory -Path $saveDir | Out-Null
    }

    Write-Host ""
    Write-Host "[2/2] Saving images to $saveDir ..."
    Write-Host ""

    $saveFile = "$saveDir\${imageName}-latest.tar"
    docker save -o $saveFile "${imageName}:latest"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  Save failed!" -ForegroundColor Red
        exit 1
    }
    $size = [math]::Round((Get-Item $saveFile).Length / 1MB, 1)
    Write-Host "  $saveFile ($size MB)" -ForegroundColor Green

    if ($Version) {
        $versionFile = "$saveDir\${imageName}-${Version}.tar"
        docker save -o $versionFile "${imageName}:${Version}"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  Save failed!" -ForegroundColor Red
            exit 1
        }
        $vsize = [math]::Round((Get-Item $versionFile).Length / 1MB, 1)
        Write-Host "  $versionFile ($vsize MB)" -ForegroundColor Green
    }
} else {
    Write-Host ""
    Write-Host "[2/2] Skipping save (use -Save to export tar)" -ForegroundColor DarkGray
}

# Show image info
Write-Host ""
Write-Host "========================================"
Write-Host "  Image Info"
Write-Host "========================================"
Write-Host ""
docker images $imageName --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}\t{{.CreatedAt}}"

Write-Host ""
Write-Host "  Next: .\deploy.ps1"
Write-Host ""
