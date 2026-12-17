# Registers NOSA's nightly run on the spare laptop (the Vault PC): every day at 04:00, as you, only when you're
# signed in, on battery too, and it waits for the laptop to wake if it was asleep. The run includes the Reviewer
# (every 3 days). Run it once in PowerShell from the Nova checkout:
#   powershell -ExecutionPolicy Bypass -File scripts\nosa_schedule.ps1 -Vault D:\NOVAvault
# It uses .venv\Scripts\python.exe when the checkout has one (pass -Python to pick another).
# Remove it again with: Unregister-ScheduledTask -TaskName "NOSA nightly" -Confirm:$false
param(
    [Parameter(Mandatory = $true)][string]$Vault,
    [string]$Repo = (Resolve-Path "$PSScriptRoot\..").Path,
    [string]$Python = "",
    [string]$At = "04:00"  # after the 02:30 NovaVault Local Integrity task; nosa_lock.py checks it too
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\nosa_python.ps1"
$python = Resolve-NosaPython $Repo $Python
Assert-NosaTool "claude" "The Reviewer needs Claude Code: npm install -g @anthropic-ai/claude-code, then run claude once to sign in."
if (-not (Test-Path $Vault)) { New-Item -ItemType Directory -Path $Vault | Out-Null }
$log = Join-Path $Vault "nightly\runs.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$command = "& `"$python`" `"$Repo\nosa_nightly.py`" `"$Repo`" `"$Vault`" *>> `"$log`""
$action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $Repo `
    -Argument "-NoProfile -ExecutionPolicy Bypass -Command $command"
$trigger = New-ScheduledTaskTrigger -Daily -At $At
Register-ScheduledTask -TaskName "NOSA nightly" -Action $action -Trigger $trigger -Settings (New-NosaTaskSettings 3) `
    -Description "Nova's nightly checks: restore drill, test lock, fake desktop, golden conversations, drift, Reviewer." -Force | Out-Null
Write-Host "NOSA nightly registered for $At with $python. Reports go to $Vault\nightly."
