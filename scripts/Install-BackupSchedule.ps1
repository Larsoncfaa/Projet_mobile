param([string]$At = '00:30')
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$script = Join-Path $PSScriptRoot 'Invoke-Backup.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -File `"$script`"" -WorkingDirectory $taskRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'Mobility-DailyBackup' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Online PostgreSQL and MinIO backup; Docker Desktop must be running.' | Out-Null
Write-Output "Daily online backup installed at $At for the current interactive user."
