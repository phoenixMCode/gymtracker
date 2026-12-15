# Private access commissioning

## Active approach: Tailscale (user approved 2026-11-24)

This section supersedes the original WireGuard commissioning instructions below.
Do not change router settings, forward ports, or enable bridge mode. The user
approved the Tailscale hosted account exception. Application data stays local.

1. Install Tailscale on Windows and iPhone using the official installers:
   https://tailscale.com/download/windows and https://tailscale.com/download/ios .
2. Sign in on both with the same account. Accept the iPhone VPN configuration.
3. Inspect `tailscale status` and `tailscale ip -4` on Windows to obtain the actual
   device addresses. Never substitute the home LAN address for the Tailscale IP.
4. Bind Uvicorn only to the laptop's Tailscale address on port 8000. Restrict
   access to the phone's Tailscale address and TCP 8000 with tailnet policy and
   an appropriately scoped Windows firewall rule. Verify effective policy;
   default tailnet access is not evidence of phone-only isolation.
5. Keep Ollama on loopback. Do not enable Funnel, exit-node routing or subnet
   routing. No public dashboard is required.
6. In Safari use `http://<laptop-tailscale-ip>:8000/health`. Test on cellular with
   Tailscale on, then confirm a fresh request fails with it off. Test an
   unauthorized device and repeat after laptop reboot.
7. Configure unattended Windows operation and app startup only after account
   login; verify service behavior and address availability after reboot. Keep
   device expiry/reauthentication in the operating checklist. Remove a lost
   phone from the Tailscale admin console and verify revoked access.

Account sign-in and iPhone configuration require the user. Remote-access
acceptance remains pending until the real phone tests pass. A relayed Tailscale
connection is acceptable; no router configuration is required by this plan.

## Historical self-hosted WireGuard approach (superseded; do not execute)

Status: NOT VERIFIED. The plan requires private access before workout features.
The user reports nothing installed. Local inventory on 2026-11-24 found Wi-Fi
10.0.0.197 with gateway 10.0.0.1. These are LAN addresses, not evidence of a
public ISP address. Global IPv6 addresses and a default IPv6 route were observed,
but inbound reachability is untested. WireGuard is absent; port 11434 already has
a loopback-only listener. AC sleep timeout is zero (disabled). All firewall
profiles are enabled; effective rule scope still requires review. No router,
firewall, power or startup changes have been made.

## 1. Establish reachability

Run from the project root:

```powershell
.\scripts\Test-PrivateAccessReadiness.ps1
```

If local script execution is disabled, the tested one-process invocation is:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Test-PrivateAccessReadiness.ps1
```

This does not change the persistent Windows execution policy.

This reads local state only. An unavailable check is unknown, not a pass. Keep
inventory output private. It includes network addresses but never reads keys.

Open the router's management page at its gateway and find its WAN/Internet
address, model and ISP connection details. Do not enable remote router management.
Compare its WAN IPv4 with the public IPv4 observed from the same home connection.
10.0.0.0/8, 172.16.0.0/12 and 192.168.0.0/16 are private ranges;
100.64.0.0/10 indicates shared address space commonly used by CGNAT. A private
WAN can also mean a second router that you control. Ask the ISP whether inbound
UDP is possible and whether a public address costs extra. A public-looking
address alone does not prove inbound reachability.

If IPv4 is blocked, verify globally routed IPv6, router inbound firewall support,
and IPv6 availability on the phone's cellular connection. IPv6 uses an inbound
firewall permission instead of IPv4 port forwarding. If neither path works,
record the blocker: direct self-hosted remote access is not feasible under the
current connection. Do not silently introduce a paid service or hosted relay.

## 2. Install and pair only after feasibility is established

Use the official [WireGuard installers](https://www.wireguard.com/install/) for
Windows and iPhone. In each app create an empty tunnel so private keys are
generated on their own device. Exchange only public keys. Keep actual tunnel
configuration outside this repository in WireGuard's protected configuration
store. Never paste private keys into chat, logs or WORK.md.

Reserve the laptop's LAN address in the router. Candidate tunnel addresses below
are examples: check all laptop routes, home LANs and other VPNs for overlap first.
Use tunnel name `GymPhone` on Windows and exactly one phone peer.

Windows example (replace placeholders inside WireGuard):

```ini
[Interface]
PrivateKey = <generated on Windows>
Address = 10.77.42.1/32
ListenPort = 51820

[Peer]
PublicKey = <iPhone public key>
AllowedIPs = 10.77.42.2/32
```

iPhone example:

```ini
[Interface]
PrivateKey = <generated on iPhone>
Address = 10.77.42.2/32

[Peer]
PublicKey = <Windows public key>
Endpoint = <reachable public IPv4>:51820
AllowedIPs = 10.77.42.1/32
PersistentKeepalive = 25
```

For IPv6 endpoints use `[public-IPv6-address]:51820`. The inner tunnel can still
use these IPv4 addresses. Do not route 0.0.0.0/0 or the whole LAN. Do not enable
Windows forwarding or Internet Connection Sharing. If the public IP changes,
update only the phone's Endpoint; its Safari bookmark remains unchanged.
The [WireGuard quick start](https://www.wireguard.com/quickstart/) explains peers
and the optional 25-second NAT keepalive.

## 3. Restrict listeners and firewall

Forward only UDP 51820 from the router to the laptop's reserved LAN address.
Never forward TCP 8000 or Ollama's 11434. On Windows allow the WireGuard UDP
listener on the physical Wi-Fi interface. Its source must accommodate a roaming
phone; peer authentication occurs in WireGuard.

Once the tunnel is active, run the existing temporary scaffold from the project
root with an explicit bind address (the current app does not load .env itself):

```powershell
py -3.13 -m uvicorn app.main:app --host 10.77.42.1 --port 8000
```

Python 3.13 currently passes the scaffold tests; the planned 3.12 environment
remains to be validated. Keep Ollama on 127.0.0.1 if installed later.

Review the actual interface names first. The following elevated PowerShell
commands are a setup example, not an executed change:

```powershell
New-NetFirewallRule -DisplayName 'Gym WireGuard UDP' -Direction Inbound -Action Allow -Protocol UDP -LocalPort 51820 -InterfaceAlias 'Wi-Fi' -Profile Any
New-NetFirewallRule -DisplayName 'Gym dashboard phone only' -Direction Inbound -Action Allow -Protocol TCP -LocalAddress 10.77.42.1 -LocalPort 8000 -RemoteAddress 10.77.42.2 -InterfaceAlias 'GymPhone' -Profile Any
```

Keep Windows Firewall enabled and confirm effective default inbound blocking.
Audit existing Python/Uvicorn allow rules: a broader allow rule can defeat the
intended restriction. Do not accept a broad Python firewall prompt. Do not add
an explicit blanket block that overrides the scoped allow. See Microsoft's
[firewall rule parameters](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule).

The test URL is `http://10.77.42.1:8000/health`; bookmark `/` for the future
dashboard. HTTP travels inside WireGuard for this Windows-hosted setup. A
router-hosted tunnel needs its own peer restrictions and leaves the LAN hop
outside tunnel encryption. Local-CA HTTPS is optional and not configured here.
Host validation and CSRF remain required before implementing application writes.

## 4. Acceptance evidence

Record date, actual result and relevant configuration changes for each row.
Use a fresh request (for example `/health?check=<new-number>`) to avoid mistaking
cached content for successful access. A local request alone cannot pass this gate.

| Check | Required outcome | Actual result |
|---|---|---|
| iPhone Wi-Fi OFF, cellular ON, tunnel ON | Health page loads; handshake observed | Pending |
| Same phone, tunnel OFF | Fresh request fails | Pending |
| Device with no authorized peer key | Cannot reach dashboard | Pending |
| LAN device, laptop LAN address port 8000 | Cannot reach dashboard | Pending |
| Home Wi-Fi, authorized tunnel | Loads; document hairpin behavior | Pending |
| Ollama and other management ports from phone | Unreachable | Pending |
| Reboot laptop, no terminal open | Tunnel and app recover, cellular check passes | Pending |

If home Wi-Fi cannot hairpin through the public endpoint, document switching
the endpoint to the reserved LAN address at home and back to public for cellular.
Do not broaden application binding to fix hairpin behavior.

## 5. Startup and recovery commissioning

WireGuard supports a Windows tunnel service; see its official
[service documentation](https://git.zx2c4.com/wireguard-windows/about/docs/enterprise.md).
Verify the configured tunnel service's startup behavior after reboot. Configure
an app task under a dedicated minimally privileged account, with an absolute
Python executable, the project working directory and explicit tunnel bind.
Run whether logged in or not; retry failed startup while the tunnel address
appears. Grant that identity access only to required code/config/data folders.
Do not run the web app as Administrator or LocalSystem. No task is installed yet.

Configure no sleep while plugged in and check lid-close behavior in Windows
power settings. Test reboot and a delayed network connection. Record the account,
task name, executable and recovery settings without recording credentials.

Lost phone: immediately remove its peer from the Windows tunnel and apply the
configuration, then verify the old key cannot handshake. For replacement or
rotation, generate a fresh phone key locally and replace the one peer's public
key; keep its /32 address. If Windows keys are compromised, regenerate them on
Windows and update the phone's server public key. Retest cellular and rejection
cases. Do not leave an old peer active during normal operation.
