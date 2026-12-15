[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Destination,
    [string]$Database = ".\data\gymserver.sqlite3",
    [string]$Media = ".\media",
    [string]$Config = ".\.env"
)

$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupRoot = Join-Path $Destination "gymserver-$timestamp"
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

if (-not (Test-Path -LiteralPath $Database)) { throw "Database not found: $Database" }
& py -3.13 -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $Database (Join-Path $backupRoot 'gymserver.sqlite3')
if ($LASTEXITCODE -ne 0) { throw 'SQLite consistent backup failed.' }

if (Test-Path -LiteralPath $Media) {
    Copy-Item -LiteralPath $Media -Destination (Join-Path $backupRoot 'media') -Recurse -Force
}
if (Test-Path -LiteralPath $Config) {
    Copy-Item -LiteralPath $Config -Destination $backupRoot -Force
}
Copy-Item -LiteralPath .\.env.example -Destination $backupRoot -Force
Write-Output $backupRoot
