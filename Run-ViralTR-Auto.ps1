$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$logDir = Join-Path $PSScriptRoot "data\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir "viraltr-auto.log"

function Write-Log([string]$Message) {
    $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "[$stamp] $Message" | Tee-Object -FilePath $logPath -Append | Out-Host
}

# Windows PowerShell 5.1 turns every stderr line of a native command into an
# ErrorRecord when it is redirected with 2>&1. With ErrorActionPreference=Stop
# that aborts the script on harmless warnings (git progress, Python warnings).
# Run native commands with "Continue" and decide success by exit code only.
function Invoke-Native([string]$FilePath, [string[]]$Arguments) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $FilePath @Arguments 2>&1 |
            ForEach-Object { "$_" } |
            Tee-Object -FilePath $logPath -Append |
            Out-Host
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    return $code
}

Write-Log "ViralTR Auto starting"

$code = Invoke-Native "git" @("pull", "--ff-only")
if ($code -ne 0) {
    throw "git pull failed with exit code $code"
}

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "ViralTR virtual environment was not found at $python"
}

$code = Invoke-Native $python @("-m", "viraltr_scout.studio.auto_cli")
if ($code -ne 0) {
    throw "ViralTR Auto failed with exit code $code"
}

Write-Log "ViralTR Auto completed"
