param(
    [string]$BaseUrl = "http://localhost:3000",
    [switch]$SkipBackendTests,
    [switch]$SkipBrowser
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$web = Join-Path $root "frontend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

function Invoke-Gate([string]$Name, [scriptblock]$Command) {
    Write-Host "`n[$Name]" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Name 失败（退出码 $LASTEXITCODE）" }
}

if (-not (Test-Path -LiteralPath $python)) {
    throw "缺少 backend/.venv。请先运行 uv sync --project backend。"
}

Push-Location $backend
try {
    Invoke-Gate "Alembic 单 head" {
        $heads = & $python -m alembic heads 2>&1
        $heads | Write-Host
        $headCount = @($heads | Where-Object { $_ -match '\(head\)' }).Count
        if ($headCount -ne 1) { throw "期望 1 个 Alembic head，实际为 $headCount" }
    }
    Invoke-Gate "真实数据库升级" { & $python -m alembic upgrade head }
    Invoke-Gate "ORM/迁移差异" { & $python -m alembic check }
    Invoke-Gate "当前数据库版本" { & $python -m alembic current --check-heads }

    if (-not $SkipBackendTests) {
        Invoke-Gate "V1 后端关键回归" {
            & $python -m pytest -q -p no:cacheprovider `
                tests/test_development_database_migrations.py `
                tests/test_idor_workspace_integration.py `
                tests/test_conversation_authorization.py `
                tests/test_workflow_preview_transaction.py `
                tests/test_workflow_as_tool.py `
                tests/test_workflow_cancellation.py `
                tests/test_workspace_agent_catalog.py `
                tests/test_workspace_agent_run_service.py `
                tests/test_agent_harness.py `
                tests/test_super_agent_tool_policy.py `
                tests/test_workspace_agent_routing.py `
                tests/test_agent_approval_resume.py `
                tests/test_agent_approval_decision_schema.py `
                tests/test_subagent_execution_strategy.py `
                tests/test_file_scope_permissions.py `
                tests/test_knowledge_task_workspace_scope.py `
                tests/test_model_authorization.py
        }
    }
} finally {
    Pop-Location
}

Push-Location $root
try {
    Invoke-Gate "前端类型检查" { pnpm --filter @qianzhi/frontend type-check }
} finally {
    Pop-Location
}

if (-not $SkipBrowser) {
    try {
        $health = Invoke-WebRequest -Uri "$BaseUrl/login" -UseBasicParsing -TimeoutSec 10
        if ($health.StatusCode -ne 200) { throw "HTTP $($health.StatusCode)" }
    } catch {
        throw "浏览器验收需要已启动的前端和后端：$BaseUrl（$($_.Exception.Message)）"
    }
    Push-Location $web
    try {
        $env:E2E_BASE_URL = $BaseUrl
        Invoke-Gate "真实浏览器跨模块验收" { pnpm test:e2e -- v1-platform-acceptance.spec.ts }
    } finally {
        Remove-Item Env:E2E_BASE_URL -ErrorAction SilentlyContinue
        Pop-Location
    }
}

Write-Host "`nV1 平台整体验收通过。" -ForegroundColor Green
