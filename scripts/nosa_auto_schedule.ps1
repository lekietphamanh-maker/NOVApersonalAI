# Registers NOSA auto mode on the spare laptop. Run it once in PowerShell from the NOSA checkout (the one you pull):
#   powershell -ExecutionPolicy Bypass -File scripts\nosa_auto_schedule.ps1 -Vault D:\NOVAvault -Live C:\NovaLive
# -Live is a second clone of Nova: the one Nova runs from and auto mode changes. This checkout is never changed.
# Three tasks, all as you and only while you're signed in:
#   "NOSA auto"       daily at 03:30: finds work, writes, judges, puts passing changes into -Live (replaces
#                     "NOSA self-coding", which this removes)
#   "NOSA auto watch" every hour: health watch with auto-rollback, then any IWT requests you queued from Faba
#   "NOSA live Nova"  at sign-in: starts Nova from -Live behind the allow list and restarts her after a change
# Lines go to <Vault>\auto\runs.log. Stop auto mode at any time with: python nosa_auto.py stop <Vault>
# Remove everything with:
#   "NOSA auto","NOSA auto watch","NOSA live Nova" | % { Unregister-ScheduledTask -TaskName $_ -Confirm:$false }
param(
    [Parameter(Mandatory = $true)][string]$Vault,
    [Parameter(Mandatory = $true)][string]$Live,
    [string]$Repo = (Resolve-Path "$PSScriptRoot\..").Path,
    [string]$Python = "",
    [string]$Model = "qwen3:8b",
    [string]$At = "03:30"
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\nosa_python.ps1"
if (-not (Test-Path $Vault)) { throw "The Vault folder $Vault isn't there: plug in the drive first." }
if (-not (Test-Path (Join-Path $Live ".git"))) {
    throw "$Live isn't a Nova clone. Make it with: git clone https://github.com/lekietphamanh-maker/NOVApersonalAI $Live"
}
if ((Resolve-Path $Live).Path -eq $Repo) { throw "-Live must be a second clone, not this NOSA checkout." }
$python = Resolve-NosaPython $Repo $Python
Assert-NosaTool "node" "Install Node.js LTS from nodejs.org, then open a new PowerShell."
Assert-NosaTool "claude" "Install Claude Code: npm install -g @anthropic-ai/claude-code, then run claude once to sign in."
Assert-NosaTool "docker" "Install Docker Desktop (Linux containers), start it once, then open a new PowerShell."

New-Item -ItemType Directory -Force -Path (Join-Path $Vault "auto") | Out-Null
$log = Join-Path $Vault "auto\runs.log"
& $python "$Repo\nosa_egress.py" seed $Live $Vault

function Register-Nosa($Name, $Command, $Trigger, $Hours, $Description) {
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $Repo `
        -Argument "-NoProfile -ExecutionPolicy Bypass -Command $Command"
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $Trigger -Settings (New-NosaTaskSettings $Hours) `
        -Description $Description -Force | Out-Null
}

$run = "& `"$python`" `"$Repo\nosa_autorun.py`" run `"$Repo`" `"$Live`" `"$Vault`" --model $Model *>> `"$log`""
Register-Nosa "NOSA auto" $run (New-ScheduledTaskTrigger -Daily -At $At) 4 `
    "Nova improves her own code; passing changes go into the live clone, watched for a day. Never pushes."

$watch = "& `"$python`" `"$Repo\nosa_autorun.py`" watch `"$Live`" `"$Vault`" *>> `"$log`"; " +
         "& `"$python`" `"$Repo\nosa_autorun.py`" iwt `"$Repo`" `"$Live`" `"$Vault`" --model $Model *>> `"$log`""
$hourly = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Hours 1)
Register-Nosa "NOSA auto watch" $watch $hourly 2 "Rolls back a change that made Nova worse; runs queued IWT requests."

$liveNova = "& `"$python`" `"$Repo\nosa_live.py`" `"$Live`" `"$Vault`" *>> `"$log`""
Register-Nosa "NOSA live Nova" $liveNova (New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME) 0 `
    "Runs Nova from the live clone behind the allow list."

Unregister-ScheduledTask -TaskName "NOSA self-coding" -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "NOSA auto mode registered with $python. Log: $log. Pause it with: $python nosa_auto.py stop $Vault"
