[CmdletBinding()]
param([Parameter(Mandatory=$true)][ipaddress]$PhoneIP)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$mutex = New-Object System.Threading.Mutex($false, 'Local\GymServerDashboardSupervisor')
$acquired = $false
try {
    try { $acquired = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $acquired = $true }
    if (-not $acquired) { exit 0 }
    $logDir = Join-Path $taskRoot 'logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $log = Join-Path $logDir 'startup.log'
    while ($true) {
        if ((Test-Path $log) -and (Get-Item $log).Length -gt 5MB) {
            Move-Item -LiteralPath $log -Destination "$log.previous" -Force
        }
        Add-Content $log "$(Get-Date -Format o) Starting dashboard"
        try {
            & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'Start-TailscaleDashboard.ps1') -PhoneIP $PhoneIP.IPAddressToString >> $log 2>&1
        } catch { Add-Content $log $_.Exception.Message }
        Add-Content $log "$(Get-Date -Format o) Dashboard stopped; retrying in 15 seconds"
        Start-Sleep -Seconds 15
    }
} finally {
    if ($acquired) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
