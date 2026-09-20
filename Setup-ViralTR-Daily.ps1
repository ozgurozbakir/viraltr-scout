$ErrorActionPreference = "Stop"

$taskName = "ViralTR Studio Auto"
$runner = Join-Path $PSScriptRoot "Run-ViralTR-Auto.ps1"

if (-not (Test-Path $runner)) {
    throw "Runner not found: $runner"
}

$argument = '-NoProfile -ExecutionPolicy Bypass -File "' + $runner + '"'
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argument

# Daily Scout runs at 07:23 Europe/Istanbul. 08:00 leaves enough time
# for GitHub Actions to publish the private Studio queue artifact.
$trigger = New-ScheduledTaskTrigger -Daily -At 8:00AM

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Description "Sync ViralTR Scout, process Studio candidates, and render review drafts." -Force | Out-Null

Write-Host "Scheduled task created: $taskName"
Write-Host "Daily time: 08:00"
Write-Host "Runner: $runner"
