# Registers NOSA self-coding (proposal mode) on the spare laptop: every day at 03:30, after the 02:30 checks, as you,
# only when you're signed in; it waits for the laptop to wake if it was asleep. Run it once in PowerShell from the Nova
# checkout on the laptop:
#   powershell -ExecutionPolicy Bypass -File scripts\nosa_selfcode_schedule.ps1 -Vault D:\NOVAvault -Model qwen3:8b
# Each run's line goes to <Vault>\selfcoding\runs.log. Remove it with:
#   Unregister-ScheduledTask -TaskName "NOSA self-coding" -Confirm:$false
param(
    [Parameter(Mandatory = $true)][string]$Vault,
    [string]$Repo = (Resolve-Path "$PSScriptRoot\..").Path,
    [string]$Model = "qwen3:8b",
    [string]$At = "03:30"
)
$ErrorActionPreference = "Stop"
$python = (Get-Command python -ErrorAction Stop).Source
if (-not (Test-Path $Vault)) { throw "The Vault folder $Vault isn't there: plug in the drive first." }
New-Item -ItemType Directory -Force -Path (Join-Path $Vault "selfcoding") | Out-Null
$log = Join-Path $Vault "selfcoding\runs.log"
$command = "& `"$python`" `"$Repo\nosa_selfcode.py`" `"$Repo`" `"$Vault`" --model $Model *>> `"$log`""
$action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $Repo `
    -Argument "-NoProfile -ExecutionPolicy Bypass -Command $command"
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName "NOSA self-coding" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Nova fixes her own code on a throwaway branch and leaves proposals in the Vault. Never merges or pushes." -Force | Out-Null
Write-Host "NOSA self-coding registered for $At. Proposals go to $Vault\selfcoding\proposals."
