# Runs the CineReserve Django API on http://127.0.0.1:8000
# Requires MySQL to be running (scripts\start_mysql.ps1) and the project .venv.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\run_backend.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\run_backend.ps1 -NoReload -Port 8001
param(
    [string]$BindHost = '127.0.0.1',
    [int]$Port = 8000,
    [switch]$NoReload,
    [switch]$SkipMigrate,
    [switch]$SkipSeed
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $projectRoot 'backend'
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    throw "Python virtual environment not found at $python. Create it and install backend\requirements.txt first (see README)."
}

Set-Location $backendDir

if (-not $SkipMigrate) {
    Write-Host 'Applying database migrations...'
    & $python manage.py migrate --noinput
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed. Is MySQL running? Try scripts\start_mysql.ps1.' }
}

if (-not $SkipSeed) {
    & $python manage.py seed_data | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'Seeding failed.' }
}

$runArgs = @('manage.py', 'runserver', "$BindHost`:$Port")
if ($NoReload) { $runArgs += '--noreload' }

Write-Host "Starting Django API on http://$BindHost`:$Port (Ctrl+C to stop)..."
& $python @runArgs
