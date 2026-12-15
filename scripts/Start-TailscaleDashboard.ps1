[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ipaddress]$PhoneIP
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
$tailscaleExe = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
$laptopIP = (& $tailscaleExe ip -4 | Select-Object -First 1)
if ($LASTEXITCODE -ne 0 -or -not $laptopIP) { throw 'Tailscale must be signed in.' }
$laptopIP = $laptopIP.Trim()
$env:ALLOWED_HOSTS = "$laptopIP,localhost,127.0.0.1"
$env:ALLOWED_CLIENT_IPS = "$PhoneIP,$laptopIP,127.0.0.1,::1"
$env:DISPLAY_TIMEZONE = 'America/Toronto'
$env:OLLAMA_MODEL = 'gym-coach:1'
# Direct socket addresses enforce the phone allowlist; never trust proxy headers.
py -3.13 -m uvicorn app.main:app --host $laptopIP --port 8000 --no-proxy-headers --no-access-log
exit $LASTEXITCODE
