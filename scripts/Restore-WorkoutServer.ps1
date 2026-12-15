[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$BackupRoot)

$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
$dbSource = Join-Path $BackupRoot 'gymserver.sqlite3'
if (-not (Test-Path -LiteralPath $dbSource)) { throw 'Backup database is missing.' }
New-Item -ItemType Directory -Force -Path '.\data' | Out-Null
New-Item -ItemType Directory -Force -Path '.\media' | Out-Null
Copy-Item -LiteralPath $dbSource -Destination '.\data\gymserver.sqlite3' -Force
$mediaSource = Join-Path $BackupRoot 'media'
if (Test-Path -LiteralPath $mediaSource) {
    Get-ChildItem -LiteralPath '.\media' -Force | Remove-Item -Recurse -Force
    Copy-Item -LiteralPath $mediaSource -Destination '.\media' -Recurse -Force
}
Write-Output 'Database and media restore complete. Verify by starting the server and opening /health.'
