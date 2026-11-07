param(
    [switch]$SkipToolInstall
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Has-Command([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Install-WingetPackage([string]$Id, [string]$Name) {
    if (-not (Has-Command "winget")) {
        throw "winget bulunamadı. $Name otomatik kurulamadı."
    }
    Write-Host "Kuruluyor: $Name"
    winget install --id $Id --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        throw "$Name kurulumu başarısız oldu. Çıkış kodu: $LASTEXITCODE"
    }
}

if (-not $SkipToolInstall) {
    if (-not (Has-Command "git")) { Install-WingetPackage "Git.Git" "Git" }
    if (-not (Has-Command "python")) { Install-WingetPackage "Python.Python.3.12" "Python 3.12" }
    if (-not (Has-Command "ffmpeg")) { Install-WingetPackage "Gyan.FFmpeg" "FFmpeg" }
    if (-not (Has-Command "gh")) { Install-WingetPackage "GitHub.cli" "GitHub CLI" }

    # Newly installed executables may not enter the current process PATH immediately.
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machinePath;$userPath"
}

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    throw "Python bulunamadı. Yeni terminal açıp scripti tekrar çalıştır."
}

Write-Host "Python:" (& python --version)
Write-Host "Git:" (& git --version)
Write-Host "FFmpeg:" ((& ffmpeg -version 2>$null | Select-Object -First 1))
Write-Host "GitHub CLI:" (& gh --version | Select-Object -First 1)

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Virtual environment oluşturuluyor..."
    python -m venv .venv
}

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -e ".[studio,dev]"

Write-Host "Testler çalıştırılıyor..."
& $venvPython -m pytest
if ($LASTEXITCODE -ne 0) {
    throw "Testler başarısız oldu."
}

Write-Host ""
Write-Host "=== ViralTR yeni PC doğrulaması ==="
Write-Host "Repo: $PSScriptRoot"
Write-Host "Virtual env: OK"
Write-Host "Python packages: OK"
Write-Host "Tests: OK"

if ($env:OPENAI_API_KEY) {
    Write-Host "OPENAI_API_KEY: mevcut"
} else {
    Write-Warning "OPENAI_API_KEY bu oturumda görünmüyor. Secret değeri bu script tarafından istenmez veya kaydedilmez."
}

$ghStatus = & gh auth status 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "GitHub CLI auth: OK"
} else {
    Write-Warning "GitHub CLI oturumu yok. Gerektiğinde 'gh auth login' çalıştır."
}

Write-Host ""
Write-Host "Kurulum tamamlandı. Scheduled Task ayrıca Setup-ViralTR-Daily.ps1 ile kurulur."
