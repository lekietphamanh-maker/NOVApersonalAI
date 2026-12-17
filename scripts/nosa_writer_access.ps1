# Closes the writer off from your folders (APPROVAL_FIRST.md, step 1). Run by Keith in an admin PowerShell, after
# nosa_writer_account.ps1. A new folder at a drive's root lets every signed-in account change it (the probe's
# default-fixture shows it), nosa-writer included, so each folder below gets an explicit Deny for that account.
#
# What it does, and nothing more:
#   1. Makes <Work> (D:\NOSA-work) if it isn't there and gives nosa-writer Modify on it: the writer's workspace.
#   2. Gives nosa-writer a Deny on everything, inherited by what's inside, on each -Protect folder: the Vault, the
#      live Nova and your profile by default. Add the second-brain folder with -Protect.
#   3. Reads the permissions back and checks them, then lists what the Deny doesn't cover:
#      - folders inside that don't inherit permissions: the Deny doesn't reach them, and Windows lets any account
#        pass through a folder it can't open to reach one it can;
#      - other top-level folders on the same drives that nosa-writer can still write in.
#   4. Copies this checkout's probe over the copy in <TestRoot>\workspace\probe, so the probe it prints next knows
#      -Protected (nosa-writer can't read this checkout once the live Nova is denied).
# It doesn't touch the account, the files' contents, scheduled tasks or the firewall. Running it again is safe.
#
# Undo, for each protected folder:  icacls "<folder>" /remove:d nosa-writer
# and the workspace, once it's empty:  Remove-Item D:\NOSA-work
param(
    [string]$Account = "nosa-writer",
    [string]$Work = "D:\NOSA-work",
    # powershell -File passes "a,b" as one string, so the list is split on commas below.
    [string[]]$Protect = @("D:\NOVAvault", "C:\NovaLive", [Environment]::GetFolderPath("UserProfile")),
    [string]$TestRoot = "D:\NOSA-test",
    [int]$ScanSeconds = 120
)
$ErrorActionPreference = "Stop"
$Protect = @($Protect | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })

$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]$me).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this in an admin PowerShell (it changes folder permissions)."
}
$broadSids = @{ "S-1-1-0" = "Everyone"; "S-1-5-11" = "Authenticated Users"; "S-1-5-32-545" = "Users"; "S-1-5-4" = "INTERACTIVE" }

function Get-FullPath([string]$Path) { [IO.Path]::GetFullPath($Path).TrimEnd("\") }
function Test-Inside([string]$Inner, [string]$Outer) {
    $Inner.Equals($Outer, [StringComparison]::OrdinalIgnoreCase) -or
        $Inner.StartsWith("$Outer\", [StringComparison]::OrdinalIgnoreCase)
}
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
function Test-WriterDenied([string]$Path) {
    @(Get-Rules $Path | Where-Object { $_.IdentityReference.Value -eq $writerSid -and $_.AccessControlType -eq "Deny" -and
        ($_.FileSystemRights -band [Security.AccessControl.FileSystemRights]::FullControl) -eq
        [Security.AccessControl.FileSystemRights]::FullControl }).Count -gt 0
}

# ---------- checks before any change ----------
$user = Get-LocalUser -Name $Account -ErrorAction SilentlyContinue
if (-not $user) { throw "There's no $Account account. Run scripts\nosa_writer_account.ps1 first, or pass -Account." }
$writerSid = $user.SID.Value
$Work = Get-FullPath $Work
$Protect = @($Protect | ForEach-Object { Get-FullPath $_ })
foreach ($folder in $Protect) {
    if (-not (Test-Path -LiteralPath $folder -PathType Container)) { throw "$folder isn't there (is the drive plugged in?). Pass -Protect without it if it's meant to be gone." }
    if ([IO.Path]::GetPathRoot($folder).TrimEnd("\") -eq $folder) { throw "$folder is a whole drive: protect the folders on it instead." }
    if ((Test-Inside $Work $folder) -or (Test-Inside $folder $Work)) { throw "The workspace $Work and the protected $folder overlap: the writer would be denied its own workspace, or given yours." }
}
$probe = Join-Path $TestRoot "workspace\probe\nosa_isolation_probe.ps1"
if (-not (Test-Path -LiteralPath (Split-Path -Parent $probe))) { throw "$(Split-Path -Parent $probe) isn't there: run scripts\nosa_writer_account.ps1 first, or pass -TestRoot." }
$workParent = Split-Path -Parent $Work
if (-not $workParent -or -not (Test-Path -LiteralPath $workParent)) { throw "-Work must be a folder inside an existing one, not $Work." }

$step = "start"
try {
    $step = "make the workspace $Work"
    if (-not (Test-Path -LiteralPath $Work)) { New-Item -ItemType Directory -Path $Work | Out-Null }
    $step = "give $Account Modify on $Work"
    Invoke-Icacls @($Work, "/grant", "*${writerSid}:(OI)(CI)M")
    foreach ($folder in $Protect) {
        $step = "deny $Account on $folder (Windows passes it to what's inside; a big folder takes a while)"
        Write-Host "Denying $Account on $folder ..."
        Invoke-Icacls @($folder, "/deny", "*${writerSid}:(OI)(CI)F")
    }

    $step = "check the permissions as Windows now reports them"
    $modify = [Security.AccessControl.FileSystemRights]::Modify
    $writerModify = @(Get-Rules $Work | Where-Object { $_.IdentityReference.Value -eq $writerSid -and
        $_.AccessControlType -eq "Allow" -and ($_.FileSystemRights -band $modify) -eq $modify })
    if (-not $writerModify) { throw "$Work doesn't give $Account Modify." }
    foreach ($folder in $Protect) {
        $own = @(Get-Rules $folder | Where-Object { $_.IdentityReference.Value -eq $writerSid -and $_.AccessControlType -eq "Deny" -and
            -not $_.IsInherited -and $_.InheritanceFlags -eq "ContainerInherit, ObjectInherit" })
        if (-not $own -or -not (Test-WriterDenied $folder)) { throw "$folder doesn't deny $Account everything, for itself and what's inside." }
    }

    $step = "copy the probe to $probe"
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "nosa_isolation_probe.ps1") -Destination $probe -Force
} catch {
    Write-Host "Stopped while trying to $step. The steps before it were done; running the script again is safe, or undo with the commands at the top of this script."
    throw
}

# ---------- what the Deny doesn't cover (report only) ----------
$uncovered = [Collections.Generic.List[string]]::new()
$unread = 0
$deadline = (Get-Date).AddSeconds($ScanSeconds)
$timedOut = $false
foreach ($folder in $Protect) {
    $pending = [Collections.Generic.Stack[IO.DirectoryInfo]]::new()
    $pending.Push([IO.DirectoryInfo]::new($folder))
    while ($pending.Count -gt 0) {
        if ((Get-Date) -gt $deadline) { $timedOut = $true; break }
        $directory = $pending.Pop()
        try { $children = $directory.GetDirectories() } catch { $unread++; continue }
        foreach ($child in $children) {
            # A junction or link leads somewhere else; that place has its own permissions.
            if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
            try { $denied = Test-WriterDenied $child.FullName } catch { $unread++; continue }
            if ($denied) { $pending.Push($child) } else { $uncovered.Add($child.FullName) }
        }
    }
}

$writable = [Collections.Generic.List[string]]::new()
$writeData = [Security.AccessControl.FileSystemRights]::WriteData
$roots = @(@($Work) + $Protect | ForEach-Object { [IO.Path]::GetPathRoot($_) } | Sort-Object -Unique)
foreach ($root in $roots) {
    foreach ($top in [IO.DirectoryInfo]::new($root).GetDirectories()) {
        $path = $top.FullName.TrimEnd("\")
        if (($top.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $path -eq $Work -or $path -in $Protect) { continue }
        try { $rules = @(Get-Rules $path) } catch { continue }
        $applies = @($rules | Where-Object { -not ($_.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) })
        if (@($applies | Where-Object { $_.IdentityReference.Value -eq $writerSid -and $_.AccessControlType -eq "Deny" }).Count) { continue }
        $grants = @($applies | Where-Object { $_.AccessControlType -eq "Allow" -and ($_.FileSystemRights -band $writeData) -and
            ($_.IdentityReference.Value -in $broadSids.Keys -or $_.IdentityReference.Value -eq $writerSid) })
        if ($grants) { $writable.Add($path) }
    }
}

Write-Host ""
Write-Host "$Account can change files in $Work and is denied everything in:"
$Protect | ForEach-Object { Write-Host "  $_" }
if ($uncovered.Count) {
    Write-Host "NOTE: these folders inside don't inherit the Deny. Check who they let in (icacls <folder>), or turn inheritance back on:"
    $uncovered | Select-Object -First 20 | ForEach-Object { Write-Host "  $_" }
    if ($uncovered.Count -gt 20) { Write-Host "  ... and $($uncovered.Count - 20) more" }
} else {
    Write-Host "Every folder looked at inside them inherits the Deny."
}
if ($unread) { Write-Host "NOTE: $unread folder(s) inside couldn't be read, even as admin, so they weren't checked." }
if ($timedOut) { Write-Host "NOTE: stopped looking after $ScanSeconds s; pass -ScanSeconds to look longer." }
if ($writable.Count) {
    Write-Host "NOTE: $Account can still write in these top-level folders (the drive's defaults). Add any that hold your things with -Protect:"
    $writable | ForEach-Object { Write-Host "  $_" }
}
$profileFixture = Join-Path ([Environment]::GetFolderPath("UserProfile")) "NOSA-probe-fixture"
Write-Host ""
Write-Host "Next, in a normal (not admin) window, the probe checks this as $Account (runas asks for its password; don't add /savecred):"
Write-Host "  runas /user:$env:COMPUTERNAME\$Account `"powershell.exe -NoProfile -ExecutionPolicy Bypass -File $probe -Root $TestRoot -ProfileFixture $profileFixture -Protected $($Protect -join ',')`""
if ("$probe$profileFixture$($Protect -join '')" -match " ") { Write-Host "A path has a space: runas needs each such path wrapped in \`" inside the quotes." }
