# Build one day's Looki vlog and diary, logging to logs\looki-<date>.log.
# Usage: powershell -File examples\run_daily.ps1 [-Date YYYY-MM-DD] [-Python path\to\python.exe]
param(
    [string]$Date = (Get-Date -Format "yyyy-MM-dd"),
    [string]$Python = "python",
    [switch]$Refresh
)

$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root "logs"
$log = Join-Path $logDir "looki-$Date.log"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$extra = @()
if ($Refresh) {
    $extra += "--refresh"
}

Set-Location $root
$started = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
Add-Content -Path $log -Value "$started build started: $Date"

& $Python (Join-Path $root "scripts/pipeline.py") --date $Date @($extra) 2>&1 |
    Tee-Object -FilePath $log -Append
$status = $LASTEXITCODE
if ($null -eq $status) {
    $status = 1
}

$finished = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
Add-Content -Path $log -Value "$finished build finished: $Date (exit $status)"
exit $status