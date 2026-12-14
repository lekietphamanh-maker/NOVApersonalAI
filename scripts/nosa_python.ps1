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
        throw "$Python has no pytest. In the Nova folder run: py -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt"
    }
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
