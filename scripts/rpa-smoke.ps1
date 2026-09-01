# Qianzhi self-hosted RPA infrastructure smoke test.
# Requires: Steel and qianzhi-rpa-worker started by scripts/dev.ps1.
param(
    [string]$SteelUrl = "http://127.0.0.1:18300",
    [string]$WorkerUrl = "http://127.0.0.1:18310",
    [string]$WorkerToken = "change-me-rpa-worker",
    [string]$WorkerCdpUrl = "http://steel-browser:9223",
    [string]$TargetUrl = "https://example.com"
)

$ErrorActionPreference = "Stop"
$sessionId = ""

try {
    $health = Invoke-RestMethod -Uri "$WorkerUrl/health" -TimeoutSec 5
    if ($health.status -ne "ok") { throw "RPA Worker health check failed" }

    $steelSession = Invoke-RestMethod -Method Post -Uri "$SteelUrl/v1/sessions" `
        -ContentType "application/json" -Body '{"timeout":120000}' -TimeoutSec 20
    $sessionId = [string]$steelSession.id
    $cdpUrl = [string]$(if ($steelSession.websocketUrl) { $steelSession.websocketUrl } else { $steelSession.connectUrl })
    if (-not $sessionId -or -not $cdpUrl) { throw "Steel did not return session id and CDP URL" }

    $target = [Uri]$TargetUrl
    $payload = @{
        runId = "smoke-$([guid]::NewGuid().ToString('N'))"
        workspaceId = "smoke-workspace"
        userId = "smoke-user"
        browserSessionId = $sessionId
        cdpUrl = $(if ($WorkerCdpUrl) { $WorkerCdpUrl } else { $cdpUrl })
        allowedDomains = @($target.Host)
        timeoutMs = 60000
        commands = @(
            @{ action = "open"; url = $TargetUrl }
            @{ action = "snapshot" }
            @{ action = "close" }
        )
    } | ConvertTo-Json -Depth 8
    $headers = @{ Authorization = "Bearer $WorkerToken" }
    $result = Invoke-RestMethod -Method Post -Uri "$WorkerUrl/v1/runs" `
        -Headers $headers -ContentType "application/json" -Body $payload -TimeoutSec 90
    if ($result.status -ne "succeeded") {
        throw "RPA smoke failed: $($result | ConvertTo-Json -Depth 8 -Compress)"
    }
    $snapshot = ($result.steps | Where-Object action -eq "snapshot" | Select-Object -First 1).stdout
    if (-not $snapshot) { throw "RPA smoke returned no accessibility snapshot" }
    Write-Host "RPA smoke passed: Steel session -> remote CDP -> agent-browser -> snapshot -> close" -ForegroundColor Green
} finally {
    if ($sessionId) {
        try {
            Invoke-RestMethod -Method Post -Uri "$SteelUrl/v1/sessions/$sessionId/release" `
                -ContentType "application/json" -Body '{}' -TimeoutSec 10 | Out-Null
        } catch {
            Write-Warning "Steel session release failed: $($_.Exception.Message)"
        }
    }
}
