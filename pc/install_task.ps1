# Creates the "RK Poster - prepare videos" scheduled task:
#   - wakes the PC from sleep at 5:45 AM and 6:45 AM to prepare clips
#   - also runs at log on to catch up after the PC was off
# Run in PowerShell:  powershell -ExecutionPolicy Bypass -File pc\install_task.ps1
$ErrorActionPreference = "Stop"
$taskName = "RK Poster - prepare videos"
$python = "C:\Program Files\Python311\python.exe"
$script = Join-Path $PSScriptRoot "prepare_media.py"
$user = "$env:USERDOMAIN\$env:USERNAME"

Write-Host "Enter the Windows sign-in password for $user (for a Microsoft account, your Microsoft password, not your PIN)."
Write-Host "Windows stores it so the task can run while the PC is locked or after a restart. Nothing shows while you type."
$secure = Read-Host -AsSecureString "Password"
$cred = New-Object System.Management.Automation.PSCredential($user, $secure)

$action = New-ScheduledTaskAction -Execute $python -Argument "`"$script`"" -WorkingDirectory $PSScriptRoot
$triggers = @(
    New-ScheduledTaskTrigger -Daily -At "5:45AM"
    New-ScheduledTaskTrigger -Daily -At "6:45AM"
    New-ScheduledTaskTrigger -AtLogOn -User $user
)
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings `
    -User $cred.UserName -Password $cred.GetNetworkCredential().Password -RunLevel Limited -Force | Out-Null

Write-Host "Created '$taskName'. Wake timers are allowed in your power plan, so it can wake the PC from sleep." -ForegroundColor Green
