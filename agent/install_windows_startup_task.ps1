# Run PowerShell as the Windows user who should run the agent.
$project = Split-Path -Parent $PSScriptRoot
$bat = Join-Path $project 'agent\start_agent_windows.bat'
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$bat`"" -WorkingDirectory $project
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'AIOpsMonitorLogAgent' -Action $action -Trigger $trigger -Settings $settings -Description 'Starts AIOps Monitor log agent at user sign-in' -Force
Write-Host 'Startup task installed. Agent starts when this user signs in.'
