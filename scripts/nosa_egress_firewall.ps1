# Optional, once, as admin: blocks the live Nova's own Python from reaching the internet directly, so every request
# has to go through NOSA's allow list (nosa_egress.py on 127.0.0.1). Without it, a program that ignores the proxy
# settings goes around the list.
# Give the live Nova a Python of her own (the "embeddable package" from python.org unzipped to its own folder):
# a venv's python.exe hands off to the shared system Python, which this rule can't single out.
#   powershell -ExecutionPolicy Bypass -File scripts\nosa_egress_firewall.ps1 -Python C:\NovaLivePython\python.exe
# Remove it: Remove-NetFirewallRule -DisplayName "NOSA: live Nova only through the allow list"
param([Parameter(Mandatory = $true)][string]$Python)
$ErrorActionPreference = "Stop"
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Run this PowerShell as administrator." }
if (-not (Test-Path $Python)) { throw "No Python at $Python." }
$name = "NOSA: live Nova only through the allow list"
Remove-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue
# Everything except loopback (127.0.0.0/8 and ::1), so the proxy and Ollama on this PC stay reachable.
$remote = @("0.0.0.0-126.255.255.255", "128.0.0.0-255.255.255.255", "::-::0", "::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff")
New-NetFirewallRule -DisplayName $name -Direction Outbound -Action Block -Program (Resolve-Path $Python).Path `
    -RemoteAddress $remote | Out-Null
Write-Host "Done: $Python can only reach this PC. Its web requests go through NOSA's allow list."
