<#
.SYNOPSIS
  D-039 rename migration check: install an old "Bronzebeard Launcher" (0.4.0) into a temp folder, then the new
  "Atherion Launcher" installer (silent, no /NOMIGRATE) into another temp folder, and assert that the old program folder,
  Start-menu shortcut, uninstall entry and product key are gone, the autostart value points at the new exe, and the shared
  data folders were not touched. Cleans up after itself (uninstalls the new launcher, removes the test autostart value).
  Refuses to run when a real "Bronzebeard Launcher" or "Atherion Launcher" install or a real autostart value exists.
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\check-rename-migration.ps1 `
    -Old launcher\target\installer\Bronzebeard-Launcher_0.4.0_x64-setup.exe -New <target>\installer\Atherion-Launcher_0.5.0_x64-setup.exe
#>
param([Parameter(Mandatory)] [string] $Old, [Parameter(Mandatory)] [string] $New, [switch] $Shortcuts)
$ErrorActionPreference = 'Stop'
$Old = (Resolve-Path $Old).Path; $New = (Resolve-Path $New).Path
$oldKey = 'HKCU:\Software\Bronzebeard\Bronzebeard Launcher'
$oldUninst = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Bronzebeard Launcher'
$newUninst = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Atherion Launcher'
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$sm = Join-Path ([Environment]::GetFolderPath('Programs')) 'Bronzebeard Launcher.lnk'
$smNew = Join-Path ([Environment]::GetFolderPath('Programs')) 'Atherion Launcher.lnk'
$dt = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Bronzebeard Launcher.lnk'
$dtNew = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Atherion Launcher.lnk'
if ((Test-Path $oldKey) -or (Test-Path $oldUninst) -or (Test-Path $newUninst) -or (Get-ItemProperty $run -Name Bronzebeard -ErrorAction SilentlyContinue)) {
  throw 'a real launcher install or autostart value exists on this PC: refusing to run the migration check'
}
$dataDirs = @("$env:APPDATA\Bronzebeard\Launcher", "$env:LOCALAPPDATA\Bronzebeard\Launcher") | Where-Object { Test-Path $_ }
$dataBefore = $dataDirs | ForEach-Object { (Get-ChildItem $_ -Recurse -File -ErrorAction SilentlyContinue | Measure-Object).Count }
$tag = [guid]::NewGuid().ToString('N').Substring(0, 8)
$oldDir = Join-Path ([IO.Path]::GetTempPath()) "bb-old-$tag"
$newDir = Join-Path ([IO.Path]::GetTempPath()) "ath-new-$tag"
$fail = @()
Write-Output "== old $Old -> $oldDir"
$oldArgs = if ($Shortcuts) { @('/S', "/D=$oldDir") } else { @('/S', '/NS', "/D=$oldDir") }  # -Shortcuts: the old installer makes Start-menu + desktop links
$p = Start-Process $Old -ArgumentList $oldArgs -Wait -PassThru
Write-Output "old install exit $($p.ExitCode); exe $(Test-Path "$oldDir\BronzebeardLauncher.exe"); product key $(Test-Path $oldKey); uninstall entry $(Test-Path $oldUninst); start-menu link $(Test-Path $sm); desktop link $(Test-Path $dt)"
if (-not (Test-Path "$oldDir\BronzebeardLauncher.exe")) { throw 'old install failed' }
Set-ItemProperty $run -Name Bronzebeard -Value "`"$oldDir\BronzebeardLauncher.exe`" --minimized"
Write-Output "autostart (test value) = $((Get-ItemProperty $run).Bronzebeard)"
Write-Output "== new $New -> $newDir"
$p = Start-Process $New -ArgumentList '/S', '/NS', "/D=$newDir" -Wait -PassThru
Start-Sleep 1
$auto = (Get-ItemProperty $run -ErrorAction SilentlyContinue).Bronzebeard
$checks = [ordered]@{
  'new exe installed'              = Test-Path "$newDir\AtherionLauncher.exe"
  'old program folder removed'     = -not (Test-Path $oldDir)
  'old start-menu link removed'    = -not (Test-Path $sm)
  'old desktop link removed'       = -not (Test-Path $dt)
  'old uninstall entry removed'    = -not (Test-Path $oldUninst)
  'old product key removed'        = -not (Test-Path $oldKey)
  'new uninstall entry present'    = Test-Path $newUninst
  'autostart re-pointed, args kept' = $auto -eq "`"$newDir\AtherionLauncher.exe`" --minimized"
}
Write-Output "new install exit $($p.ExitCode); autostart now = $auto"
foreach ($k in $checks.Keys) { Write-Output ("  {0,-34} {1}" -f $k, $(if ($checks[$k]) { 'ok' } else { 'FAIL' })); if (-not $checks[$k]) { $fail += $k } }
if (Test-Path $oldDir) { Get-ChildItem $oldDir -Recurse | ForEach-Object { "    left in old dir: $($_.FullName)" } }
$dataAfter = $dataDirs | ForEach-Object { (Get-ChildItem $_ -Recurse -File -ErrorAction SilentlyContinue | Measure-Object).Count }
Write-Output "shared data folders (file counts) before: $($dataBefore -join ',') after: $($dataAfter -join ',')"
if (($dataBefore -join ',') -ne ($dataAfter -join ',')) { $fail += 'data folders changed' }
# cleanup
Remove-ItemProperty $run -Name Bronzebeard -ErrorAction SilentlyContinue
if (Test-Path "$newDir\uninstall.exe") { Start-Process "$newDir\uninstall.exe" -ArgumentList '/S' -Wait | Out-Null; for ($i = 0; $i -lt 30 -and (Test-Path $newDir); $i++) { Start-Sleep 1 } }
foreach ($k in 'HKCU:\Software\Atherion\Atherion Launcher', $oldKey, $oldUninst) { Remove-Item $k -Recurse -ErrorAction SilentlyContinue }
foreach ($k in 'HKCU:\Software\Atherion', 'HKCU:\Software\Bronzebeard') { if ((Test-Path $k) -and -not (Get-ChildItem $k)) { Remove-Item $k -ErrorAction SilentlyContinue } }
foreach ($l in $sm, $smNew, $dt, $dtNew) { Remove-Item $l -ErrorAction SilentlyContinue }
Remove-Item $oldDir -Recurse -ErrorAction SilentlyContinue
Write-Output "cleanup: new uninstalled (folder left: $(Test-Path $newDir)), new uninstall entry left: $(Test-Path $newUninst), autostart value left: $([bool]((Get-ItemProperty $run).Bronzebeard))"
if ($fail) { Write-Output "RENAME MIGRATION: FAILED - $($fail -join '; ')"; exit 1 }
Write-Output 'RENAME MIGRATION: PASSED'
