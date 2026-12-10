# Qianzhi Bundle Build Script
# Purpose:
#   - Build custom web/backend images
#   - Pull third-party dependency images used by compose
#   - Export all images + compose/config files into one downloadable bundle
#   - Push images to remote registry
#
# Image tag rule (single source of truth: the release version):
#   - Custom images (web/backend/skill-runner/rpa-worker) are tagged with the
#     release version only, e.g. qianzhi-backend:v2.4. There is NO floating
#     "v1"/"latest" alias any more: the branch name, the version number and the
#     image tag must never share one value, otherwise "which version is running
#     online" cannot be answered.
#   - Third-party images keep their upstream tag (qianzhi-postgres:pg16, ...).
#     They do not change with the app release and must not borrow its version.
#
# Version resolution order: -Version > APP_IMAGE_TAG env > exact git tag on HEAD
# > dev-<short sha>. Pushing to the registry requires a real release version.
#
# Usage:
#   .\scripts\build.ps1 -Version v2.4              # build release images
#   .\scripts\build.ps1 -Version v2.4 -Save         # + export delivery bundle
#   .\scripts\build.ps1 -Version v2.4 -Push         # + push to registry
#   .\scripts\build.ps1                             # local build, tag dev-<sha>
#   .\scripts\build.ps1 -Only backend,web -Version v2.4 -Push
#   .\scripts\build.ps1 -Version v2.4 -MingjianBaseUrl http://mingjian.example.com
#   .\scripts\build.ps1 -SkipBuild -Only backend -Push -Version v2.4
#   .\scripts\build.ps1 -Version v2.4 -DryRun       # print resolved plan only
#
# Version rules: omc/references/release-versioning.md
# Version registry: doc/product/00-*.md (version map) (must contain the tag before push)

param(
    [string]$Version = "",
    [switch]$Save,
    [switch]$NoCache,
    [switch]$Push,
    [switch]$SkipBuild,
    [string[]]$Only = @(),
    [switch]$AllowDowngrade,
    [switch]$DryRun,
    # 明鉴前端基址（FR-19）：形如 http://mingjian.example.com。NEXT_PUBLIC_*
    # 在构建期被内联进客户端包，只能在构建时传入；留空则不显示评测详情入口。
    [string]$MingjianBaseUrl = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

# ---------------------------------------------------------------------------
# Release version: single judgement point. Do not re-implement the comparison
# logic elsewhere; scripts/deploy-v2-remote.sh mirrors this exact pattern.
# A release version looks like v2.4 or v2.4.1. Branch names (v2), floating
# aliases (v1/latest) are NOT versions and must not be used as image tags.
# ---------------------------------------------------------------------------
$versionPattern = '^v[0-9]+\.[0-9]+(\.[0-9]+)?$'

function ConvertTo-VersionKey {
    param([string]$Tag)
    if ($Tag -notmatch $versionPattern) { return $null }
    $parts = ($Tag -replace '^v', '').Split('.')
    $major = [int]$parts[0]
    $minor = [int]$parts[1]
    $patch = 0
    if ($parts.Count -gt 2) { $patch = [int]$parts[2] }
    return [version]::new($major, $minor, $patch)
}

function Invoke-Git {
    param([string[]]$CommandArgs)
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & git -C $root @CommandArgs 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        return $out
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}

function Get-ExactGitTag {
    $tag = Invoke-Git @("describe", "--tags", "--exact-match", "HEAD")
    if (-not $tag) { return $null }
    return ($tag | Select-Object -First 1).ToString().Trim()
}

function Get-ShortCommit {
    $sha = Invoke-Git @("rev-parse", "--short=7", "HEAD")
    if (-not $sha) { return $null }
    return ($sha | Select-Object -First 1).ToString().Trim()
}

function Get-MaxReleaseTag {
    $tags = Invoke-Git @("tag", "-l", "v[0-9]*")
    if (-not $tags) { return $null }
    $versions = @()
    foreach ($t in @($tags)) {
        $key = ConvertTo-VersionKey $t.Trim()
        if ($null -ne $key) {
            $versions += [pscustomobject]@{ Tag = $t.Trim(); Key = $key }
        }
    }
    if ($versions.Count -eq 0) { return $null }
    return ($versions | Sort-Object Key | Select-Object -Last 1).Tag
}

function Test-VersionRegistered {
    param([string]$Tag)
    # 目录内以 ASCII 前缀定位映射表，避免在脚本里写中文文件名：
    # Windows PowerShell 5.1 按 ANSI 读取无 BOM 的 UTF-8 脚本，
    # 中文字面量会变乱码，导致路径查找永远失败。
    $mapDir = Join-Path $root "doc/product"
    if (-not (Test-Path -LiteralPath $mapDir)) { return $false }
    $mapFile = Get-ChildItem -LiteralPath $mapDir -Filter "00-*.md" -File | Select-Object -First 1
    if (-not $mapFile) { return $false }
    $content = Get-Content -LiteralPath $mapFile.FullName -Raw -Encoding UTF8
    return ($content -match ("(?m)^\|\s*" + [regex]::Escape($Tag) + "\s*\|"))
}

# ---------------------------------------------------------------------------
# Resolve image tag
# ---------------------------------------------------------------------------
$imageTag = ""
$versionSource = ""

# 只认“用户在此次运行前设置的环境变量”。脚本自己会写 APP_IMAGE_TAG 供 compose 插值，
# 若不先捕获，同一进程内重复调用会把上一次的派生值当成用户输入。
$envTagFromUser = $env:APP_IMAGE_TAG

if ($Version) {
    $candidate = $Version.Trim()
    if ($candidate -match '^[0-9]+\.[0-9]+(\.[0-9]+)?$') { $candidate = "v$candidate" }
    if ($candidate -notmatch $versionPattern) {
        Write-Host "Error: invalid -Version '$Version'. Expected vMAJOR.MINOR or vMAJOR.MINOR.PATCH (e.g. v2.4)." -ForegroundColor Red
        Write-Host "       'v1' / 'latest' are branch names or floating aliases, not release versions." -ForegroundColor Red
        exit 1
    }
    $imageTag = $candidate
    $versionSource = "parameter -Version"
} elseif ($envTagFromUser) {
    $candidate = $envTagFromUser.Trim()
    if ($candidate -notmatch $versionPattern) {
        Write-Host "Error: APP_IMAGE_TAG='$candidate' is not a release version (expected vMAJOR.MINOR[.PATCH])." -ForegroundColor Red
        Write-Host "       Unset it or pass -Version v2.4." -ForegroundColor Red
        exit 1
    }
    $imageTag = $candidate
    $versionSource = "environment APP_IMAGE_TAG"
} else {
    $exact = Get-ExactGitTag
    if ($exact -and $exact -match $versionPattern) {
        $imageTag = $exact
        $versionSource = "exact git tag on HEAD"
    } else {
        $sha = Get-ShortCommit
        if ($sha) {
            $imageTag = "dev-$sha"
            $versionSource = "working tree (not a release tag)"
        } else {
            $imageTag = "dev"
            $versionSource = "no git metadata"
        }
    }
}

$isRelease = ($imageTag -match $versionPattern)
$commit = Get-ShortCommit
if (-not $commit) { $commit = "unknown" }

# ---------------------------------------------------------------------------
# Guards: push is a release action, it must be traceable.
# ---------------------------------------------------------------------------
if ($Push -and -not $isRelease) {
    Write-Host "Error: -Push requires a release version, current tag is '$imageTag'." -ForegroundColor Red
    Write-Host "       Run: .\scripts\build.ps1 -Version v2.4 -Push" -ForegroundColor Yellow
    exit 1
}

if ($Push -and $isRelease -and -not (Test-VersionRegistered $imageTag)) {
    Write-Host "Error: $imageTag is not registered in doc/product/00-*.md (version map)." -ForegroundColor Red
    Write-Host "       Register the version (git tag / requirement coverage) before pushing." -ForegroundColor Yellow
    exit 1
}

if ($isRelease) {
    $maxReleased = Get-MaxReleaseTag
    if ($maxReleased) {
        $targetKey = ConvertTo-VersionKey $imageTag
        $maxKey = ConvertTo-VersionKey $maxReleased
        if ($null -ne $targetKey -and $null -ne $maxKey -and $targetKey -lt $maxKey) {
            if (-not $AllowDowngrade) {
                Write-Host "Error: $imageTag is lower than the highest existing tag $maxReleased." -ForegroundColor Red
                Write-Host "       Use -AllowDowngrade only for an intentional rebuild of an old version." -ForegroundColor Yellow
                exit 1
            }
            Write-Host "Warning: $imageTag is lower than $maxReleased, -AllowDowngrade passed explicitly." -ForegroundColor Yellow
        }
    }

    $dirty = Invoke-Git @("status", "--porcelain")
    if ($dirty) {
        Write-Host "Warning: working tree has uncommitted changes; the image will not match tag $imageTag." -ForegroundColor Yellow
        Write-Host "         Commit first, then tag, so the released image can be traced back to a commit." -ForegroundColor Yellow
    }
}

# Compose interpolation of APP_IMAGE_TAG is scoped to the validation call below:
# writing it process-wide would leak into the next run in the same shell and
# silently re-label a dev build with an old release tag.

# 验证 -Only 参数
$validImages = @("backend", "web", "skill-runner", "rpa-worker", "ocr")
foreach ($img in $Only) {
    if ($validImages -notcontains $img) {
        Write-Host "Error: Invalid image name '$img'. Valid options: $($validImages -join ', ')" -ForegroundColor Red
        exit 1
    }
}

# 镜像仓库配置
$registry = "crpi-li5klpxia1drjg7b.cn-hangzhou.personal.cr.aliyuncs.com"
$namespace = "qianzhi0127"
$registryPrefix = "$registry/$namespace"

# Custom images: one canonical tag per image, no floating alias.
$images = [ordered]@{
    "backend"      = [pscustomobject]@{ Name = "qianzhi-backend";      Dockerfile = "backend/Dockerfile";                        Context = "$root\backend" }
    "skill-runner" = [pscustomobject]@{ Name = "qianzhi-skill-runner"; Dockerfile = "backend\runtimes\skill_runner\Dockerfile";  Context = "$root\backend\runtimes\skill_runner" }
    "rpa-worker"   = [pscustomobject]@{ Name = "qianzhi-rpa-worker";   Dockerfile = "backend\runtimes\rpa_worker\Dockerfile";    Context = "$root\backend\runtimes\rpa_worker" }
    "web"          = [pscustomobject]@{ Name = "qianzhi-web";          Dockerfile = "frontend/Dockerfile";                       Context = "$root" }
    # OCR 曾直接使用第三方 blazordevlab/paddleocrapi:latest，其 892MB 层在
    # 生产构建机上稳定下载截断（magic number mismatch），现改为自建同协议镜像。
    "ocr"          = [pscustomobject]@{ Name = "qianzhi-paddleocr";    Dockerfile = "backend/runtimes/ocr_service/Dockerfile";   Context = "$root\backend\runtimes\ocr_service" }
}
foreach ($key in $images.Keys) {
    $images[$key] | Add-Member -NotePropertyName LocalImage -NotePropertyValue "$($images[$key].Name):$imageTag"
    $images[$key] | Add-Member -NotePropertyName RemoteImage -NotePropertyValue "$registryPrefix/$($images[$key].Name):$imageTag"
}

# 第三方镜像：保留上游 tag，与产品版本解耦（换版本不该重推基础镜像）
$thirdParty = @(
    [pscustomobject]@{ Original = "nginx:alpine";                          LocalImage = "qianzhi-nginx:alpine" }
    [pscustomobject]@{ Original = "langgenius/dify-sandbox:0.2.12";        LocalImage = "qianzhi-sandbox:0.2.12" }
    [pscustomobject]@{ Original = "docker.1ms.run/pgvector/pgvector:pg16"; LocalImage = "qianzhi-postgres:pg16" }
    [pscustomobject]@{ Original = "redis:7-alpine";                        LocalImage = "qianzhi-redis:7-alpine" }
    [pscustomobject]@{ Original = "minio/minio:latest";                    LocalImage = "qianzhi-minio:latest" }
    [pscustomobject]@{ Original = "searxng/searxng:latest";                LocalImage = "qianzhi-searxng:latest" }
    [pscustomobject]@{ Original = "ghcr.io/steel-dev/steel-browser:latest"; LocalImage = "qianzhi-steel-browser:latest" }
)

function Test-ShouldBuild {
    param([string]$ImageName)
    if ($Only.Count -eq 0) { return $true }
    return $Only -contains $ImageName
}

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

        # 仅在本次 compose 调用期间注入 tag，结束即还原，避免污染调用方进程环境。
        $previousImageTag = $env:APP_IMAGE_TAG
        $env:APP_IMAGE_TAG = $imageTag
        docker compose -f $composeFile config --quiet
        if ($LASTEXITCODE -ne 0) {
            throw "Production Compose validation failed."
        }

        $services = @(docker compose -f $composeFile config --services)
        if ($LASTEXITCODE -ne 0 -or $services -notcontains "qianzhi-skill-runner" -or $services -notcontains "rpa-worker" -or $services -notcontains "steel-browser") {
            throw "Production Compose does not include the complete Skill/RPA runtime."
        }

        $composeImages = @(docker compose -f $composeFile config --images)
        if ($LASTEXITCODE -ne 0 -or $composeImages -notcontains $images["skill-runner"].RemoteImage) {
            throw "Production Compose does not reference $($images['skill-runner'].RemoteImage)."
        }
        if ($composeImages -notcontains $images["rpa-worker"].RemoteImage) {
            throw "Production Compose does not reference $($images['rpa-worker'].RemoteImage)."
        }
        if ($composeImages -notcontains $images["web"].RemoteImage) {
            throw "Production Compose does not reference $($images['web'].RemoteImage)."
        }
    } finally {
        $env:APP_IMAGE_TAG = $previousImageTag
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
Write-Host "  Image tag : $imageTag"
Write-Host "  Source    : $versionSource"
Write-Host "  Commit    : $commit"
Write-Host "  Type      : $(if ($isRelease) { 'release' } else { 'dev (local only)' })"
Write-Host ""

if ($DryRun) {
    foreach ($key in $images.Keys) {
        Write-Host "  [dry-run] $($images[$key].LocalImage)  <-  $($images[$key].Dockerfile)"
    }
    foreach ($tp in $thirdParty) {
        Write-Host "  [dry-run] $($tp.LocalImage)  <-  $($tp.Original)"
    }
    Write-Host "  [dry-run] bundle: dist/qianzhi-stack-$imageTag.zip"
    Write-Host "  [dry-run] push: $(if ($Push) { 'yes' } else { 'no' }); save: $(if ($Save) { 'yes' } else { 'no' })"
    exit 0
}

if ($SkipBuild) {
    Write-Host "  SkipBuild mode: skipping image builds, using existing local images." -ForegroundColor Cyan
    Write-Host ""
} else {
    Write-Host "Validating production Compose (including Skill Runner) ..."
    Test-ProductionCompose
    Write-Host "  Production Compose is valid and includes Skill Runner." -ForegroundColor Green
    Write-Host ""
}

$step = 0
$totalSteps = 7
foreach ($key in $images.Keys) {
    $step++
    $image = $images[$key]
    Write-Host "[$step/$totalSteps] Building $key image ..."
    if ($SkipBuild -or -not (Test-ShouldBuild $key)) {
        Write-Host "  Skipped" -ForegroundColor DarkGray
        Write-Host ""
        continue
    }
    if (Test-ImageExists $image.LocalImage) {
        Write-Host "  Found existing $($image.LocalImage), removing ..." -ForegroundColor Yellow
        docker rmi -f $image.LocalImage
    }
    if ($key -eq "backend") {
        # 场景包（RSI golden 任务集）随镜像分发：backend 构建上下文只有 backend/，
        # 仓库根的 agent-scenarios 不在内——构建前暂存进上下文（backend/agent-scenarios
        # 在 .gitignore 排除），Dockerfile 烤到 /app/agent-scenarios。
        $scenarioSource = Join-Path $root "agent-scenarios"
        $scenarioTarget = Join-Path $root "backend\agent-scenarios"
        if (Test-Path $scenarioSource) {
            if (Test-Path $scenarioTarget) { Remove-Item -Recurse -Force $scenarioTarget }
            Copy-Item -Path $scenarioSource -Destination $scenarioTarget -Recurse -Force
            Write-Host "  Staged agent-scenarios into backend build context" -ForegroundColor DarkGray
        } else {
            Write-Host "  WARNING: $scenarioSource not found; image will have no scenario packs" -ForegroundColor Yellow
        }
    }
    $buildArgs = @("build", "--provenance=false", "-f", (Join-Path $root $image.Dockerfile), "-t", $image.LocalImage)
    if ($key -eq "backend" -or $key -eq "web") {
        $buildArgs += @("--build-arg", "APP_VERSION=$imageTag")
    }
    if ($key -eq "web") {
        if ($MingjianBaseUrl) {
            $buildArgs += @("--build-arg", "NEXT_PUBLIC_MINGJIAN_BASE_URL=$MingjianBaseUrl")
            Write-Host "  MingJian entry: $MingjianBaseUrl" -ForegroundColor DarkGray
        } else {
            Write-Host "  MingJian entry: disabled (-MingjianBaseUrl not set)" -ForegroundColor Yellow
        }
    }
    if ($NoCache) {
        $buildArgs += "--no-cache"
        Write-Host "  $key : no cache" -ForegroundColor DarkGray
    }
    $buildArgs += $image.Context
    Invoke-Docker -CommandArgs $buildArgs -ErrorMessage "$key image build failed!"
    Write-Host "  Built: $($image.LocalImage)" -ForegroundColor Green
    Write-Host ""
}

$step++
Write-Host "[$step/$totalSteps] Pulling third-party images and re-tagging ..."
# Skip third-party pull/re-tag when -Only restricts the run to custom images;
# -Save still needs the full third-party set for bundle export (see below).
if ($SkipBuild -or ($Only.Count -gt 0 -and -not $Save)) {
    Write-Host "  Skipped" -ForegroundColor DarkGray
} else {
    foreach ($tp in $thirdParty) {
        if (-not (Test-ImageExists $tp.Original)) {
            Write-Host "  Pulling: $($tp.Original)" -ForegroundColor DarkGray
            Invoke-Docker -CommandArgs @("pull", $tp.Original) -ErrorMessage "Failed to pull image $($tp.Original)"
        } else {
            Write-Host "  Using local image: $($tp.Original)" -ForegroundColor DarkGray
        }
        if (Test-ImageExists $tp.LocalImage) {
            docker rmi -f $tp.LocalImage *> $null
        }
        Invoke-Docker -CommandArgs @("tag", $tp.Original, $tp.LocalImage) -ErrorMessage "Failed to tag $($tp.Original) to $($tp.LocalImage)"
        Write-Host "  Re-tagged: $($tp.Original) -> $($tp.LocalImage)" -ForegroundColor Green
    }
    Write-Host "  All third-party images ready." -ForegroundColor Green
}
Write-Host ""

$step++
if (-not $Save) {
    Write-Host "[$step/$totalSteps] Skipping bundle export (use -Save to generate delivery package)" -ForegroundColor DarkGray
} else {
    $distDir = Join-Path $root "dist"
    $bundleDir = Join-Path $distDir "qianzhi-stack-$imageTag"
    $zipFile = Join-Path $distDir "qianzhi-stack-$imageTag.zip"
    $imagesTar = Join-Path $bundleDir "images.tar"
    $readmeFile = Join-Path $bundleDir "README.txt"
    $versionFile = Join-Path $bundleDir "VERSION"

    if (Test-Path $bundleDir) { Remove-Item -LiteralPath $bundleDir -Recurse -Force }
    if (Test-Path $zipFile) { Remove-Item -LiteralPath $zipFile -Force }
    if (-not (Test-Path $distDir)) { New-Item -ItemType Directory -Path $distDir | Out-Null }
    New-Item -ItemType Directory -Path $bundleDir | Out-Null

    Write-Host "[$step/$totalSteps] Exporting stack bundle ($imageTag) ..."
    $bundleImages = @()
    foreach ($key in $images.Keys) { $bundleImages += $images[$key].LocalImage }
    foreach ($tp in $thirdParty) { $bundleImages += $tp.LocalImage }

    $saveArgs = @("save", "-o", $imagesTar) + $bundleImages
    Invoke-Docker -CommandArgs $saveArgs -ErrorMessage "Image bundle export failed!"

    # 交付包内的 compose 直接写死本次发布 tag：拿到包即可回答"这是哪一版"，
    # 不依赖部署机手工设置环境变量（少一个错版来源）。
    $bundleCompose = Join-Path $bundleDir "docker-compose.yaml"
    (Get-Content -LiteralPath (Join-Path $root "docker/docker-compose.bundle.yaml") -Raw -Encoding UTF8) `
        -replace '\$\{APP_IMAGE_TAG[^}]*\}', $imageTag |
        Set-Content -LiteralPath $bundleCompose -Encoding UTF8

    Copy-BundleFile -Source (Join-Path $root "docker/nginx/nginx.conf") -Destination (Join-Path $bundleDir "nginx/nginx.conf")
    Copy-BundleFile -Source (Join-Path $root "docker/volumes/sandbox/conf/config.yaml") -Destination (Join-Path $bundleDir "volumes/sandbox/conf/config.yaml")
    Copy-BundleFile -Source (Join-Path $root "docker/volumes/sandbox/dependencies/python-requirements.txt") -Destination (Join-Path $bundleDir "volumes/sandbox/dependencies/python-requirements.txt")

    @"
release=$imageTag
commit=$commit
built_at=$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')
built_by=scripts/build.ps1
"@ | Set-Content -LiteralPath $versionFile -Encoding UTF8

    @"
Qianzhi stack bundle - release $imageTag (commit $commit)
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
4. Verify the running version: docker compose exec backend curl -s localhost:8000/health
Included custom images (tag $imageTag):
"@ | Set-Content -Path $readmeFile -Encoding UTF8

    foreach ($key in $images.Keys) {
        "- $($images[$key].LocalImage)" | Add-Content -Path $readmeFile -Encoding UTF8
    }
    "Included third-party images (upstream tags):" | Add-Content -Path $readmeFile -Encoding UTF8
    foreach ($tp in $thirdParty) {
        "- $($tp.LocalImage)" | Add-Content -Path $readmeFile -Encoding UTF8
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
Write-Host ""

$step++
if (-not $Push) {
    Write-Host "[$step/$totalSteps] Skipping push to registry (use -Push to push images)" -ForegroundColor DarkGray
} else {
    Write-Host "[$step/$totalSteps] Pushing images to registry ($imageTag) ..."
    Write-Host "  Registry: $registry" -ForegroundColor DarkGray
    Write-Host "  Namespace: $namespace" -ForegroundColor DarkGray
    Write-Host ""

    foreach ($key in $images.Keys) {
        if (-not (Test-ShouldBuild $key)) { continue }
        $image = $images[$key]
        Write-Host "  Pushing $key image ..."
        Invoke-Docker -CommandArgs @("tag", $image.LocalImage, $image.RemoteImage) -ErrorMessage "Failed to tag $($image.LocalImage) to $($image.RemoteImage)"
        Invoke-Docker -CommandArgs @("push", $image.RemoteImage) -ErrorMessage "Failed to push $($image.RemoteImage)"
        Write-Host "  Pushed: $($image.RemoteImage)" -ForegroundColor Green
    }

    # 第三方镜像通常首次全量推送后已在仓库中，-Only 时跳过
    if ($Only.Count -eq 0) {
        Write-Host ""
        Write-Host "  Pushing third-party images ..."
        foreach ($tp in $thirdParty) {
            $remoteImage = "$registryPrefix/$($tp.LocalImage)"
            if (Test-RemoteImageUpToDate -LocalImage $tp.LocalImage -RemoteImage $remoteImage) {
                Write-Host "  Skipped (already up-to-date): $remoteImage" -ForegroundColor DarkGray
                continue
            }
            Invoke-Docker -CommandArgs @("tag", $tp.LocalImage, $remoteImage) -ErrorMessage "Failed to tag $($tp.LocalImage)"
            Invoke-Docker -CommandArgs @("push", $remoteImage) -ErrorMessage "Failed to push $remoteImage"
            Write-Host "  Pushed: $remoteImage" -ForegroundColor Green
        }
    } else {
        Write-Host ""
        Write-Host "  Skipping third-party image push (-Only specified)" -ForegroundColor DarkGray
    }

    # 推送成功后清理本地 crpi- 前缀 tag：这些只是推送用的别名，
    # 镜像层仍由 qianzhi-*:<tag> 短名持有，删除别名不影响本地镜像。
    Write-Host ""
    Write-Host "  Cleaning up local registry-prefixed tags ..."
    foreach ($key in $images.Keys) {
        if (-not (Test-ShouldBuild $key)) { continue }
        $image = $images[$key]
        Remove-RegistryTag -RemoteImage $image.RemoteImage -KeepImage $image.LocalImage
    }
    if ($Only.Count -eq 0) {
        foreach ($tp in $thirdParty) {
            Remove-RegistryTag -RemoteImage "$registryPrefix/$($tp.LocalImage)" -KeepImage $tp.LocalImage
        }
    }

    Write-Host ""
    Write-Host "  All images pushed successfully!" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Next steps (release bookkeeping, run manually):" -ForegroundColor Cyan
    Write-Host "    1) git tag -a $imageTag $commit -m 'release $imageTag'" -ForegroundColor DarkGray
    Write-Host "    2) append a row for $imageTag to doc/product/00-*.md (version map)" -ForegroundColor DarkGray
    Write-Host "    3) bash scripts/deploy-v2-remote.sh $imageTag" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  Note: Make sure you are logged in to the registry first" -ForegroundColor Yellow
    Write-Host "  docker login --username=hqhsec $registry" -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "========================================"
Write-Host "  Stack Images ($imageTag)"
Write-Host "========================================"
Write-Host ""
docker images --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}\t{{.CreatedAt}}" | Select-String "qianzhi-"
Write-Host ""
Write-Host "  Build complete: $imageTag"
Write-Host ""
