$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$logDir = Join-Path $PSScriptRoot "data\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir "viraltr-auto.log"
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

"[$stamp] ViralTR Auto starting" | Tee-Object -FilePath $logPath -Append

& git pull --ff-only 2>&1 | Tee-Object -FilePath $logPath -Append
if ($LASTEXITCODE -ne 0) {
    throw "git pull failed with exit code $LASTEXITCODE"
}

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "ViralTR virtual environment was not found at $python"
}

& $python -m viraltr_scout.studio.auto_cli 2>&1 | Tee-Object -FilePath $logPath -Append
if ($LASTEXITCODE -ne 0) {
    throw "ViralTR Auto failed with exit code $LASTEXITCODE"
}

$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"[$stamp] ViralTR Auto completed" | Tee-Object -FilePath $logPath -Append
