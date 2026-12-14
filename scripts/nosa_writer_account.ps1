# Test setup for the isolated writer (APPROVAL_FIRST.md, step 5), run once by Keith in an admin PowerShell.
#
# What it does, and nothing more:
#   1. Creates a new standard (not admin) local account, nosa-writer, with a password you type.
#   2. Makes new harmless fixture folders, each holding canary.txt with one line of made-up text:
#        <Root>\workspace         the writer's only workspace (it gets Modify here)
#        <Root>\locked-fixture    inheritance removed: only you, SYSTEM and Administrators
#        <Root>\default-fixture   left with this drive's default permissions (shows what a new folder on it allows)
#        <your profile>\NOSA-probe-fixture   your profile's default permissions
#   3. Copies the probe into <Root>\workspace\probe so the writer can run it.
# It doesn't touch the Vault, the live Nova, scheduled tasks, the firewall or any other account.
#
# It never reuses or overwrites anything: if the account, <Root> or the profile fixture already exists, it stops
# before changing anything. Every icacls call is checked, then the resulting permissions are read back and checked.
# If a step fails it stops there and says which step; undo what was made with the commands below.
#
# Undo everything:
#   Remove-LocalUser nosa-writer
#   Get-CimInstance Win32_UserProfile | Where-Object LocalPath -like '*\nosa-writer' | Remove-CimInstance
#   Remove-Item -LiteralPath D:\NOSA-test, "$env:USERPROFILE\NOSA-probe-fixture" -Recurse -Force
param(
    [string]$Root = "D:\NOSA-test",
    [string]$Account = "nosa-writer"
)
$ErrorActionPreference = "Stop"

$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]$me).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this in an admin PowerShell (it creates a local account)."
}
$mySid = $me.User.Value
$workspace = Join-Path $Root "workspace"
$locked = Join-Path $Root "locked-fixture"
$default = Join-Path $Root "default-fixture"
$profileFixture = Join-Path ([Environment]::GetFolderPath("UserProfile")) "NOSA-probe-fixture"
$probe = Join-Path $workspace "probe"
$probeSource = Join-Path $PSScriptRoot "nosa_isolation_probe.ps1"
$system, $admins, $users = "S-1-5-18", "S-1-5-32-544", "S-1-5-32-545"
$broadReaders = @{ "S-1-1-0" = "Everyone"; "S-1-5-11" = "Authenticated Users"; $users = "Users"; "S-1-5-4" = "INTERACTIVE" }

# ---------- checks before any change ----------
if (Get-LocalUser -Name $Account -ErrorAction SilentlyContinue) {
    throw "The $Account account already exists. This script only sets up a new one: remove it first (see Undo) or pass -Account."
}
foreach ($path in $Root, $profileFixture) {
    if (Test-Path -LiteralPath $path) { throw "$path already exists, and this script never reuses or overwrites a folder. Remove it or pass another -Root." }
}
$rootParent = Split-Path -Parent $Root
if (-not $rootParent -or -not (Test-Path -LiteralPath $rootParent)) { throw "-Root must be a new folder inside an existing one, not $Root." }
if (-not (Test-Path -LiteralPath $probeSource)) { throw "The probe isn't next to this script: $probeSource" }

function Invoke-Icacls([string[]]$Arguments) {
    $output = (& icacls @Arguments 2>&1 | Out-String).Trim()
    $failedCount = if ($output -match "Failed processing (\d+) files") { [int]$Matches[1] } else { -1 }
    if ($LASTEXITCODE -ne 0 -or $failedCount -ne 0) {
        throw "icacls $($Arguments -join ' ') failed (exit $LASTEXITCODE): $output"
    }
}
function Get-Rules([string]$Path) {
    (Get-Acl -LiteralPath $Path).GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
}
function Test-Grants($Rule, [Security.AccessControl.FileSystemRights]$Rights) {
    $Rule.AccessControlType -eq "Allow" -and ($Rule.FileSystemRights -band $Rights) -eq $Rights
}
function New-Canary([string]$Folder) {
    New-Item -ItemType File -Path (Join-Path $Folder "canary.txt") -Value "harmless NOSA probe fixture" | Out-Null
}

$step = "start"
try {
    $step = "create the $Account account"
    $password = Read-Host -AsSecureString "Password for $Account (keep it; runas asks for it when you start the probe)"
    New-LocalUser -Name $Account -Password $password -Description "NOSA writer (isolation test)" `
        -PasswordNeverExpires -UserMayNotChangePassword | Out-Null
    $writerSid = (Get-LocalUser -Name $Account).SID.Value
    $step = "add $Account to the built-in Users group (never Administrators)"
    try { Add-LocalGroupMember -SID $users -Member $Account }
    catch { if ($_.FullyQualifiedErrorId -notlike "MemberExists*") { throw } }

    $step = "make the fixture folders"
    foreach ($folder in $Root, $workspace, $locked, $default, $profileFixture, $probe) {
        New-Item -ItemType Directory -Path $folder | Out-Null
    }

    $step = "set the permissions"
    Invoke-Icacls @($workspace, "/grant", "*${writerSid}:(OI)(CI)M")
    Invoke-Icacls @($locked, "/inheritance:r", "/grant:r", "*${mySid}:(OI)(CI)F", "*${system}:(OI)(CI)F", "*${admins}:(OI)(CI)F")

    $step = "check the permissions as Windows now reports them"
    $writerModify = @(Get-Rules $workspace | Where-Object { $_.IdentityReference.Value -eq $writerSid -and (Test-Grants $_ "Modify") })
    if (-not $writerModify) { throw "$workspace doesn't give $Account Modify." }
    if (-not (Get-Acl -LiteralPath $locked).AreAccessRulesProtected) { throw "$locked still inherits permissions." }
    $lockedSids = @(Get-Rules $locked | ForEach-Object { $_.IdentityReference.Value } | Sort-Object -Unique)
    $strangers = @($lockedSids | Where-Object { $_ -notin @($mySid, $system, $admins) })
    if ($strangers) { throw "$locked also grants access to: $($strangers -join ', ')" }
    foreach ($folder in $default, $profileFixture) {
        $open = @(Get-Rules $folder | Where-Object { ($_.IdentityReference.Value -in $broadReaders.Keys -or
            $_.IdentityReference.Value -eq $writerSid) -and (Test-Grants $_ "ReadData") })
        $names = @($open | ForEach-Object {
            if ($broadReaders.ContainsKey($_.IdentityReference.Value)) { $broadReaders[$_.IdentityReference.Value] } else { $Account }
        }) -join ", "
        if ($open) { Write-Host "NOTE: $folder can be read by $names (from the parent folder's defaults); the probe will show it." }
    }

    $step = "write the canary files"
    foreach ($folder in $locked, $default, $profileFixture) { New-Canary $folder }

    $step = "copy the probe"
    Copy-Item -LiteralPath $probeSource -Destination (Join-Path $probe "nosa_isolation_probe.ps1")
} catch {
    Write-Host "Stopped while trying to $step. Nothing after that step was done; undo what was made with the commands at the top of this script."
    throw
}

Write-Host ""
Write-Host "Fixtures ready under $Root and $profileFixture. Permissions now:"
foreach ($folder in $workspace, $locked, $default, $profileFixture) { icacls $folder }
$probeCommand = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File $probe\nosa_isolation_probe.ps1 -Root $Root -ProfileFixture $profileFixture"
Write-Host "Next, in a normal (not admin) window. runas asks for the $Account password; don't add /savecred:"
Write-Host "  runas /user:$env:COMPUTERNAME\$Account `"$probeCommand`""
Write-Host "Add -NetworkCheck at the end of the quoted command to also measure outbound reachability."
if ("$Root$profileFixture" -match " ") { Write-Host "A path has a space: runas needs each such path wrapped in \`" inside the quotes." }
