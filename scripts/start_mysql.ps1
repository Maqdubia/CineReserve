# Starts the project-local MySQL 8.4 server using the bundled `mysql-data` folder.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\start_mysql.ps1
param(
    [string]$MySqlBase = 'C:\Program Files\MySQL\MySQL Server 8.4',
    [int]$Port = 3306
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$dataDir = Join-Path $projectRoot 'mysql-data'
$mysqld = Join-Path $MySqlBase 'bin\mysqld.exe'
$mysql = Join-Path $MySqlBase 'bin\mysql.exe'

if (-not (Test-Path $mysqld)) {
    throw "mysqld.exe not found at $mysqld. Pass -MySqlBase <path-to-MySQL-Server-8.4>."
}

# Already running? Just report success.
$listening = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
if ($listening) {
    Write-Host "MySQL is already listening on port $Port."
    exit 0
}

# First run: initialize the data directory if it does not exist yet.
if (-not (Test-Path (Join-Path $dataDir 'mysql.ibd'))) {
    Write-Host "Initializing MySQL data directory at $dataDir ..."
    & $mysqld --no-defaults --initialize-insecure "--basedir=$MySqlBase" "--datadir=$dataDir"
    if ($LASTEXITCODE -ne 0) { throw "MySQL initialization failed." }
}

Write-Host "Starting MySQL 8.4 on 127.0.0.1:$Port ..."
Start-Process -FilePath $mysqld `
    -ArgumentList "--no-defaults", "--basedir=`"$MySqlBase`"", "--datadir=`"$dataDir`"", "--port=$Port", '--bind-address=127.0.0.1', '--mysqlx=0', '--console' `
    -RedirectStandardOutput (Join-Path $dataDir 'stdout.log') `
    -RedirectStandardError (Join-Path $dataDir 'stderr.log') `
    -WindowStyle Hidden

for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    & $mysql --no-defaults -u root -h 127.0.0.1 -P $Port -e "SELECT 1;" 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "MySQL is up on 127.0.0.1:$Port (user: root, empty password)."
        exit 0
    }
}
throw "MySQL did not become ready in time. Check $dataDir\stderr.log"
