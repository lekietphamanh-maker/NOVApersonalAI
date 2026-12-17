# Shared by the NOSA schedule scripts: finds the Python the scheduled runs use and checks it has what they need.
# A scheduled task doesn't see an activated venv, so the venv's python.exe is named directly.
function Resolve-NosaPython([string]$Repo, [string]$Python) {
    if (-not $Python) {
        $venvPython = Join-Path $Repo ".venv\Scripts\python.exe"
        $Python = if (Test-Path $venvPython) { $venvPython } else { (Get-Command python -ErrorAction Stop).Source }
    }
    if (-not (Test-Path $Python)) { throw "Python isn't at $Python." }
    $ErrorActionPreference = "Continue"  # Windows PowerShell turns a native command's stderr into an error under Stop
    & $Python -m pytest --version *> $null
    $ErrorActionPreference = "Stop"
    if ($LASTEXITCODE -ne 0) {
        throw "$Python has no pytest. With Python from python.org, in the Nova folder run: " +
              "& `"`$env:LOCALAPPDATA\Programs\Python\Python313\python.exe`" -m venv .venv; " +
              ".venv\Scripts\python -m pip install -r requirements.txt"
    }
    # The same check every NOSA job makes before it starts (nosa_lock.py): programs this Python starts must stay in
    # NOSA's Job Object. The Microsoft Store Python fails it, so every scheduled run would only refuse.
    Push-Location $Repo
    $ErrorActionPreference = "Continue"
    $refused = & $Python -c "import nosa_lock, sys; sys.platform != 'win32' or nosa_lock._end_children_with_this_process()" 2>&1
    $ErrorActionPreference = "Stop"
    $checkExitCode = $LASTEXITCODE
    Pop-Location
    if ($checkExitCode -ne 0) { throw "NOSA can't run with $Python. $($refused | Select-Object -Last 1)" }
    return (Resolve-Path $Python).Path
}

function Assert-NosaTool([string]$Name, [string]$Fix) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) { throw "$Name isn't on the PATH. $Fix" }
}

# Laptops: the default task settings refuse to start on battery and stop when the charger is pulled, which Task
# Scheduler reports as 0x800710E0 ("the operator or administrator has refused the request").
function New-NosaTaskSettings([int]$Hours) {
    New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Hours $Hours)
}
