# Registers NOSA self-coding (proposal mode) on the spare laptop: every day at 05:00, after the 04:00 checks, as you,
# only when you're signed in, on battery too; it waits for the laptop to wake if it was asleep. Run it once in
# PowerShell from the Nova checkout on the laptop:
#   powershell -ExecutionPolicy Bypass -File scripts\nosa_selfcode_schedule.ps1 -Vault D:\NOVAvault -Model qwen3:8b
# It uses .venv\Scripts\python.exe when the checkout has one (pass -Python to pick another): the tests judge needs
# pytest in that Python and Node on the PATH, and both are checked here first.
# Each run's line goes to <Vault>\selfcoding\runs.log. Remove it with:
#   Unregister-ScheduledTask -TaskName "NOSA self-coding" -Confirm:$false
param(
    [Parameter(Mandatory = $true)][string]$Vault,
    [string]$Repo = (Resolve-Path "$PSScriptRoot\..").Path,
    [string]$Python = "",
    [string]$Model = "qwen3:8b",
    [string]$At = "05:00"
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\nosa_python.ps1"
if (-not (Test-Path $Vault)) { throw "The Vault folder $Vault isn't there: plug in the drive first." }
$python = Resolve-NosaPython $Repo $Python
Assert-NosaTool "node" "Install Node.js LTS from nodejs.org, then open a new PowerShell."
Assert-NosaTool "claude" "Install Claude Code: npm install -g @anthropic-ai/claude-code, then run claude once to sign in."
New-Item -ItemType Directory -Force -Path (Join-Path $Vault "selfcoding") | Out-Null
$log = Join-Path $Vault "selfcoding\runs.log"
$command = "& `"$python`" `"$Repo\nosa_selfcode.py`" `"$Repo`" `"$Vault`" --model $Model *>> `"$log`""
$action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $Repo `
    -Argument "-NoProfile -ExecutionPolicy Bypass -Command $command"
$trigger = New-ScheduledTaskTrigger -Daily -At $At
Register-ScheduledTask -TaskName "NOSA self-coding" -Action $action -Trigger $trigger -Settings (New-NosaTaskSettings 4) `
    -Description "Nova fixes her own code on a throwaway branch and leaves proposals in the Vault. Never merges or pushes." -Force | Out-Null
Write-Host "NOSA self-coding registered for $At with $python. Proposals go to $Vault\selfcoding\proposals."
