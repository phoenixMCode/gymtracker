<# Read-only local inventory. Does not inspect keys or contact external services.
   Router WAN address, ISP policy and real cellular tests remain manual checks. #>
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)][int]$DashboardPort = 8000
)
$ErrorActionPreference = 'Stop'

function Read-Check {
    param([string]$Name, [scriptblock]$Action)
    try {
        [pscustomobject]@{ Check = $Name; Status = 'Observed'; Details = @(& $Action) }
    } catch {
        [pscustomobject]@{ Check = $Name; Status = 'Unavailable'; Details = $_.Exception.Message }
    }
}

$checks = @(
    Read-Check 'Network addresses and gateways' {
        Get-NetIPConfiguration | Select-Object InterfaceAlias,
            @{Name='IPv4'; Expression={ @($_.IPv4Address.IPAddress) }},
            @{Name='IPv6'; Expression={ @($_.IPv6Address.IPAddress) }},
            @{Name='Gateway'; Expression={ @($_.IPv4DefaultGateway.NextHop) }}
    }
    Read-Check 'Routes (check candidate tunnel subnet for conflicts)' {
        Get-NetRoute | Select-Object InterfaceAlias, DestinationPrefix, NextHop
    }
    Read-Check 'WireGuard installation' {
        [pscustomobject]@{
            Installed = Test-Path -LiteralPath (Join-Path $env:ProgramFiles 'WireGuard\wireguard.exe')
        }
    }
    Read-Check 'WireGuard services' {
        Get-Service | Where-Object Name -Like 'WireGuard*' | Select-Object Name, Status, StartType
    }
    Read-Check 'Firewall profiles' {
        Get-NetFirewallProfile | Select-Object Name, Enabled, DefaultInboundAction
    }
    Read-Check 'Dashboard and Ollama listeners' {
        Get-NetTCPConnection -State Listen | Where-Object LocalPort -In @($DashboardPort, 11434) |
            Select-Object LocalAddress, LocalPort
    }
    Read-Check 'Power configuration' { powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE }
)
[pscustomobject]@{
    CheckedAtUtc = [DateTime]::UtcNow.ToString('o')
    RemoteAccessVerified = $false
    Checks = $checks
    ManualChecks = @(
        'Read router WAN address; compare with public address and ask ISP about inbound access.',
        'Confirm no subnet overlap before choosing tunnel addresses.',
        'Verify firewall scope and absence of broader app allow rules.',
        'Test authorized cellular access, tunnel-off failure and unauthorized-device failure.',
        'Test home Wi-Fi access and startup after reboot.'
    )
} | ConvertTo-Json -Depth 7
