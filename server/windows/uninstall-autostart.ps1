<#
.SYNOPSIS
  Removes the Bronzebeard logon task created by install-autostart.ps1. The running realm is NOT stopped
  (use stop-bronzebeard.bat / 61-stop.sh for that).
#>
[CmdletBinding()]
param([string]$TaskName = 'Bronzebeard Realm')
$ErrorActionPreference = 'Stop'
$t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $t) { Write-Output "no task '$TaskName' - nothing to remove"; exit 0 }
if ($t.State -eq 'Running') {
  # Stopping the task ends the wsl.exe that keeps the watchdog/WSL alive, not the tmux servers inside WSL.
  Stop-ScheduledTask -TaskName $TaskName
}
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Output "removed task '$TaskName'"
