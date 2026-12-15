[CmdletBinding()]
param([Parameter(Mandatory=$true)][ipaddress]$PhoneIP)
$ErrorActionPreference = 'Stop'
$watcher = Join-Path $PSScriptRoot 'Watch-Dashboard.ps1'
$powershell = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$command = '"{0}" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{1}" -PhoneIP {2}' -f $powershell, $watcher, $PhoneIP.IPAddressToString
$startupFile = Join-Path ([Environment]::GetFolderPath('Startup')) 'GymServer.vbs'
$vbs = 'CreateObject("WScript.Shell").Run "' + $command.Replace('"', '""') + '", 0, False'
Set-Content -LiteralPath $startupFile -Value $vbs -Encoding Unicode
Start-Process -FilePath "$env:SystemRoot\System32\wscript.exe" -ArgumentList ('"{0}"' -f $startupFile) -WindowStyle Hidden
Write-Output "Installed sign-in startup and launched dashboard: $startupFile"
