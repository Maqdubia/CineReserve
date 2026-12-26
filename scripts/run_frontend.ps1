# Runs the CineReserve React frontend with Vite on http://127.0.0.1:5173
# (Vite proxies /api requests to the Django API on http://127.0.0.1:8000).
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\run_frontend.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\run_frontend.ps1 -Port 5174 -BypassLock
#     (-BypassLock is only needed when another Vite dev server for this project is already running)
param(
    [string]$BindHost = '127.0.0.1',
    [int]$Port = 5173,
    [switch]$BypassLock
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $projectRoot 'frontend'

Set-Location $frontendDir

if (-not (Test-Path -LiteralPath (Join-Path $frontendDir 'node_modules'))) {
    Write-Host 'Installing frontend dependencies (npm install)...'
    npm install --no-fund --no-audit
    if ($LASTEXITCODE -ne 0) { throw 'npm install failed.' }
}

$devArgs = @('run', 'dev', '--', '--host', $BindHost, '--port', "$Port")
if ($BypassLock) { $devArgs += '--bypass-lock' }

Write-Host "Starting Vite dev server on http://$BindHost`:$Port (Ctrl+C to stop)..."
npm @devArgs
