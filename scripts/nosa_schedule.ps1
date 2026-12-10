# Registers NOSA's nightly run on the spare laptop (the Vault PC): every day at 02:30, as you, only when you're
# signed in, and it waits for the laptop to wake if it was asleep. Run it once in PowerShell from the Nova checkout:
#   powershell -ExecutionPolicy Bypass -File scripts\nosa_schedule.ps1 -Vault D:\NovaVault
# Remove it again with: Unregister-ScheduledTask -TaskName "NOSA nightly" -Confirm:$false
param(
    [Parameter(Mandatory = $true)][string]$Vault,
    [string]$Repo = (Resolve-Path "$PSScriptRoot\..").Path,
    [string]$At = "02:30"
)
$ErrorActionPreference = "Stop"
$python = (Get-Command python -ErrorAction Stop).Source
if (-not (Test-Path $Vault)) { New-Item -ItemType Directory -Path $Vault | Out-Null }
$action = New-ScheduledTaskAction -Execute $python -Argument "`"$Repo\nosa_nightly.py`" `"$Repo`" `"$Vault`"" -WorkingDirectory $Repo
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName "NOSA nightly" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Nova's nightly checks: restore drill, test lock, fake desktop, golden conversations, drift, Reviewer." -Force | Out-Null
Write-Host "NOSA nightly registered for $At. Reports go to $Vault\nightly."
