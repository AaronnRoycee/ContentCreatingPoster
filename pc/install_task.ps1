# Creates the "RK Poster - prepare videos" scheduled task:
#   - wakes the PC from sleep at 5:45 AM and 6:45 AM to prepare clips
#   - also runs at log on to catch up after the PC was off
# Runs only while you're signed in (sleep keeps you signed in), so no password is needed.
# Run in PowerShell:  powershell -ExecutionPolicy Bypass -File pc\install_task.ps1
$ErrorActionPreference = "Stop"
$taskName = "RK Poster - prepare videos"
$python = "C:\Program Files\Python311\pythonw.exe"
$script = Join-Path $PSScriptRoot "prepare_media.py"
$user = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute $python -Argument "`"$script`"" -WorkingDirectory $PSScriptRoot
$triggers = @(
    New-ScheduledTaskTrigger -Daily -At "5:45AM"
    New-ScheduledTaskTrigger -Daily -At "6:45AM"
    New-ScheduledTaskTrigger -AtLogOn -User $user
)
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 10)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null

Write-Host "Created '$taskName'. It wakes the PC at 5:45 and 6:45 AM and runs when you sign in." -ForegroundColor Green
