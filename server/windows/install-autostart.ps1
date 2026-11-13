<#
.SYNOPSIS
  Registers a Windows Scheduled Task that starts the Bronzebeard realm when you log on (audit O4, boot auto-start).

.DESCRIPTION
  At logon (after -DelaySeconds) the task runs, hidden:
      wsl.exe -d <Distro> -u <User> --cd <Repo>/server --exec /bin/bash -lc "exec ./scripts/62-watchdog.sh boot"
  "62-watchdog.sh boot" runs 60-start.sh (MySQL -> authserver -> worldserver, log: <LOGS_DIR>/autostart.log) and then
  stays in the watchdog loop. That long-running wsl.exe also keeps the WSL VM alive (WSL shuts an idle VM down). If the
  systemd --user watchdog unit is active it holds the watchdog lock and this process just stands by behind it.
  A maintenance HOLD left by an interrupted release gate blocks the start (crit alert) instead of starting a build that
  was never verified.

  The owner decides whether to register it (docs/RUNBOOK.md §1a). Nothing here needs administrator rights: the task
  runs as you, only while you are logged on, with normal privileges. Remove it with uninstall-autostart.ps1.

.PARAMETER DryRun
  Build and print the task definition (XML) without registering anything.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File server\windows\install-autostart.ps1 -DryRun
  powershell -ExecutionPolicy Bypass -File server\windows\install-autostart.ps1
#>
[CmdletBinding()]
param(
  [string]$Distro = 'Ubuntu-24.04',
  [string]$User = 'bronzebeard',
  [string]$Repo = '/mnt/e/Bronzebeard/repo',
  [string]$TaskName = 'Bronzebeard Realm',
  [int]$DelaySeconds = 30,
  [switch]$Visible,   # show the console window (debugging) instead of conhost --headless
  [switch]$DryRun
)
$ErrorActionPreference = 'Stop'

if ($Repo -notmatch '^/[A-Za-z0-9_./-]+$') { throw "Repo must be a plain Linux path (got '$Repo')" }
if ($User -notmatch '^[a-z_][a-z0-9_-]*$') { throw "User must be a Linux user name (got '$User')" }
$wsl = Join-Path $env:WINDIR 'System32\wsl.exe'
if (-not (Test-Path $wsl)) { throw "wsl.exe not found at $wsl" }

# --cd + --exec: no shell re-parses the command line on the way in (login shell for PATH, then exec the script).
$wslArgs = "-d $Distro -u $User --cd $Repo/server --exec /bin/bash -lc `"exec ./scripts/62-watchdog.sh boot`""
if ($Visible) {
  $action = New-ScheduledTaskAction -Execute $wsl -Argument $wslArgs
} else {
  # conhost --headless: a console host with no window, so nothing flashes at logon and closing nothing stops the realm.
  $action = New-ScheduledTaskAction -Execute (Join-Path $env:WINDIR 'System32\conhost.exe') -Argument "--headless `"$wsl`" $wslArgs"
}
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $me
$trigger.Delay = 'PT{0}S' -f $DelaySeconds
$principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$task = New-ScheduledTask -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
  -Description "Bronzebeard realm autostart: WSL $Distro, $Repo/server/scripts/62-watchdog.sh boot (60-start.sh + watchdog). Installed by server/windows/install-autostart.ps1."

Write-Output "Task '$TaskName' for $me"
Write-Output "  action : $($action.Execute) $($action.Arguments)"
Write-Output "  trigger: at logon of $me, delay $($trigger.Delay); no time limit; restart 3x on failure"
if ($DryRun) {
  Write-Output '--- task XML (dry run, NOT registered) ---'
  Export-ScheduledTask -InputObject $task 2>$null
  if (-not $?) { $task | Format-List | Out-String | Write-Output }
  exit 0
}
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
  Write-Output "replacing the existing task '$TaskName'"
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
Register-ScheduledTask -TaskName $TaskName -InputObject $task | Out-Null
Write-Output "registered. Test now (no logoff needed): Start-ScheduledTask -TaskName '$TaskName'"
Write-Output "log: ~/bb-runtime/run/logs/autostart.log and watchdog.log inside WSL. Remove: uninstall-autostart.ps1"
