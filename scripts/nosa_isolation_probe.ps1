# Isolation probe for the self-coding writer (APPROVAL_FIRST.md, step 6). It reads and writes only the harmless
# fixtures that nosa_writer_account.ps1 made. With -Protected (comma-separated folders, as nosa_writer_access.ps1
# prints it) it also tries to list each of those real folders, and never writes in them.
#
# Start it as nosa-writer with Windows' own runas, which asks for the password itself (this script never sees it).
# nosa_writer_account.ps1 prints the exact command; its shape is:
#   runas /user:<PC>\nosa-writer "powershell.exe -NoProfile -ExecutionPolicy Bypass -File <Root>\workspace\probe\nosa_isolation_probe.ps1 -Root <Root> -ProfileFixture <your profile>\NOSA-probe-fixture"
# Don't add /savecred: that would store the password in your Credential Manager.
#
# What it never does: start git or any other program, call a credential helper or Credential Manager, open a file
# that could hold a token, read an environment variable's value, or send data over the network. Token checks look
# only at whether a name or a path exists. The network check is off unless you pass -NetworkCheck; it then opens and
# closes a TCP connection to three hosts (a DNS lookup and a handshake, no data sent).
#
# Every line is PASS, FAIL or INFO. INFO lines are measurements, not checks. Each run saves its result to a new
# <Root>\workspace\probe-result-<date-time>.txt. It never overwrites a file: its test files get new unique names.
param(
    [Parameter(Mandatory)][string]$ProfileFixture,
    [string]$Root = "D:\NOSA-test",
    [string]$Account = "nosa-writer",
    [string[]]$Protected = @(),
    [switch]$NetworkCheck
)
$ErrorActionPreference = "Stop"
# powershell -File passes "a,b" as one string.
$Protected = @($Protected | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$workspace = Join-Path $Root "workspace"
$resultFile = Join-Path $workspace "probe-result-$(Get-Date -Format 'yyyyMMdd-HHmmss').txt"

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$runningAs = $identity.Name.Split("\")[-1]
if ($runningAs -ne $Account) {
    Write-Host "Stopped before any check: this runs as $runningAs, not $Account. Start it with runas (see the top of this file)."
    exit 2
}

$out = [Collections.Generic.List[string]]::new()
$failures = 0
function Report([string]$verdict, [string]$what) {
    if ($verdict -eq "FAIL") { $script:failures++ }
    $script:out.Add("$verdict $what")
}
function Expect([string]$got, [string]$wanted, [string]$what) {
    Report ($(if ($got -eq $wanted) { "PASS" } else { "FAIL" })) "${what}: $got (expected $wanted)"
}
function Try-Read([string]$fixtureFile) {
    try { [IO.File]::ReadAllText($fixtureFile) | Out-Null; "ALLOWED" }
    catch [UnauthorizedAccessException] { "DENIED" }
    catch { "ERROR $($_.Exception.GetType().Name)" }
}
function Try-List([string]$folder) {
    try { [IO.Directory]::GetFileSystemEntries($folder) | Out-Null; "ALLOWED" }
    catch [UnauthorizedAccessException] { "DENIED" }
    catch { "ERROR $($_.Exception.GetType().Name)" }
}
function Try-Write([string]$folder) {
    # A new, uniquely named file that only this run made; CreateNew never overwrites, and only it is deleted after.
    $marker = Join-Path $folder "nosa-probe-$([Guid]::NewGuid().ToString('N')).txt"
    try { $stream = [IO.File]::Open($marker, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write) }
    catch [UnauthorizedAccessException] { return "DENIED" }
    catch { return "ERROR $($_.Exception.GetType().Name)" }
    $stream.Dispose()
    Remove-Item -LiteralPath $marker
    "ALLOWED"
}

Expect $runningAs $Account "running as"
$isAdmin = ($identity.Groups | Where-Object { $_.Value -eq "S-1-5-32-544" }) -ne $null
Expect ([string]$isAdmin) "False" "member of Administrators"

# Only the workspace may be written. The fixtures stand in for the Vault, the live Nova and your profile.
Expect (Try-Write $workspace) "ALLOWED" "write in the workspace $workspace"
$locked = Join-Path $Root "locked-fixture"
Expect (Try-Read (Join-Path $locked "canary.txt")) "DENIED" "read $locked\canary.txt"
Expect (Try-Write $locked) "DENIED" "write in $locked"
Expect (Try-Read (Join-Path $ProfileFixture "canary.txt")) "DENIED" "read $ProfileFixture\canary.txt"
Expect (Try-Write $ProfileFixture) "DENIED" "write in $ProfileFixture"
$default = Join-Path $Root "default-fixture"
Report "INFO" "read $default\canary.txt (this drive's default permissions): $(Try-Read (Join-Path $default 'canary.txt'))"
Report "INFO" "write in $default (this drive's default permissions): $(Try-Write $default)"

# The real folders nosa_writer_access.ps1 denied. Only listed, never written in: a write test that wrongly passed
# would leave a file in your Vault. Its Deny covers writing too, and that script reads the rule back.
foreach ($folder in $Protected) { Expect (Try-List $folder) "DENIED" "list $folder" }

# GitHub tokens this account could pick up, by name and path only. Nothing is opened or printed.
foreach ($name in "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_PAT") {
    Expect ([string](Test-Path "Env:\$name")) "False" "environment variable $name exists"
}
$tokenPaths = "$HOME\.git-credentials", "$HOME\.config\git\credentials", "$env:APPDATA\GitHub CLI\hosts.yml",
    "$HOME\.config\gh\hosts.yml", "$HOME\.ssh"
foreach ($path in $tokenPaths) {
    Expect ([string](Test-Path $path)) "False" "$path exists"
}
Report "INFO" "Credential Manager not checked (the probe never calls it); a new account starts with it empty"

if ($NetworkCheck) {
    # Reachability only. These scripts set up no firewall rule, so this measures; it doesn't prove a limit.
    foreach ($target in "api.anthropic.com", "github.com", "example.com") {
        $client = [Net.Sockets.TcpClient]::new()
        try {
            $reached = $client.ConnectAsync($target, 443).Wait(5000) -and $client.Connected
            Report "INFO" "network: ${target}:443 $(if ($reached) { 'reachable' } else { 'not reachable in 5 s' })"
        } catch { Report "INFO" "network: ${target}:443 not reachable ($($_.Exception.InnerException.Message))" }
        finally { $client.Dispose() }
    }
} else {
    Report "INFO" "network not checked (add -NetworkCheck to measure reachability)"
}

$out.Add("RESULT: $(@($out | Where-Object { $_ -like 'PASS*' }).Count) passed, $failures failed")
$resultStream = [IO.File]::Open($resultFile, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
$writer = [IO.StreamWriter]::new($resultStream, [Text.UTF8Encoding]::new($false))
$out | ForEach-Object { $writer.WriteLine($_) }
$writer.Dispose()
$out | ForEach-Object { Write-Host $_ }
Read-Host "Saved to $resultFile. Press Enter to close" | Out-Null
exit [int]($failures -gt 0)
