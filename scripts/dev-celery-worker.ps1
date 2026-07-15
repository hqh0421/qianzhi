$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $root "backend")

if (Test-Path ".\.venv\Scripts\activate.ps1") {
    . .\.venv\Scripts\activate.ps1
}

uv run celery -A app.tasks worker --loglevel=info --pool=solo
