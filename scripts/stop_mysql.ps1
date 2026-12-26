# Stops the project-local MySQL server (if running) on the given port.
param(
    [int]$Port = 3306
)

$conn = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $conn) {
    Write-Host "Nothing is listening on port $Port."
    exit 0
}
Stop-Process -Id $conn.OwningProcess -Force
Write-Host "Stopped MySQL process $($conn.OwningProcess) on port $Port."
