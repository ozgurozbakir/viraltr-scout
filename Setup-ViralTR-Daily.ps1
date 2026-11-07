$ErrorActionPreference = "Stop"

$taskName = "ViralTR Studio Auto"
$runner = Join-Path $PSScriptRoot "Run-ViralTR-Auto.ps1"

if (-not (Test-Path $runner)) {
    throw "Runner not found: $runner"
}

$argument = '-NoProfile -ExecutionPolicy Bypass -File "' + $runner + '"'
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argument

# Daily Scout is scheduled for 07:23 Europe/Istanbul, but GitHub delays
# scheduled runs; in Oct-Nov 2026 they finished between ~12:00 and ~15:40
# Istanbul time. 16:30 lets the worker pick up the same day's studio-queue
# artifact instead of the previous day's.
$trigger = New-ScheduledTaskTrigger -Daily -At 4:30PM

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Description "Sync ViralTR Scout, process Studio candidates, and render review drafts." -Force | Out-Null

Write-Host "Scheduled task created: $taskName"
Write-Host "Daily time: 16:30"
Write-Host "Runner: $runner"
