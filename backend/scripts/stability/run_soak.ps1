# 18/FR-6 多实例持续负载长稳——夜间例行 runner（工具链）。
#
# PRD 验收判据：连续两个夜间周期——零卡死、零快照异常膨胀、零租约泄漏。
# 本脚本只负责单夜执行与产物落盘；「连续两夜」由排期在两个夜间各触发一次，
# 结果 CSV 存 output/soak-<date>/，映射表按两夜结果回填。
#
# 前置环境变量：SOAK_HOST / SOAK_EMAIL / SOAK_PASSWORD；locust 已安装
# （uv pip install locust）。
#
# 用法：./run_soak.ps1 [-Hours 12]
param(
    [int]$Hours = 12
)

$ErrorActionPreference = "Stop"
$stamp = Get-Date -Format "yyyyMMdd"
$outDir = "output/soak-$stamp"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

Write-Host "soak 开始：$Hours 小时，产物 $outDir"
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    locust -f scripts/stability/soak_locustfile.py --headless `
        -u ([int]($env:SOAK_USERS ?? "10")) -r 2 -t "$Hours$h" `
        --csv "$outDir/soak" --only-summary --loglevel INFO
} finally {
    Pop-Location
}
Write-Host "soak 结束。请人工核对 CSV：零卡死（无 5xx 尖峰）、零租约泄漏（pg 活跃租约数回落基线）。"
