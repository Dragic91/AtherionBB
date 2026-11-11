<#
.SYNOPSIS
  Plan P2.3: point the client at your Bronzebeard server (realmlist.wtf for every locale folder).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\02-configure-client.ps1 -ClientDir E:\Bronzebeard\game\client -RealmAddress 127.0.0.1
#>
[CmdletBinding()]
param(
  [string] $ClientDir = "E:\Bronzebeard\game\client",
  [string] $RealmAddress = "127.0.0.1"
)
$ErrorActionPreference = "Stop"
foreach ($f in @("Ascension.exe", "Extensions.dll")) {
  if (-not (Test-Path (Join-Path $ClientDir $f))) { throw "$f missing in $ClientDir. Extensions.dll is the Ascension client's own DLL and must sit beside Ascension.exe." }
}
$locales = Get-ChildItem (Join-Path $ClientDir "Data") -Directory | Where-Object { $_.Name -match '^[a-z]{2}[A-Z]{2}$' }
if (-not $locales) { throw "no locale folder (e.g. Data\enUS) in $ClientDir\Data" }
foreach ($l in $locales) {
  $wtf = Join-Path $l.FullName "realmlist.wtf"
  if (Test-Path $wtf) { Copy-Item $wtf "$wtf.bak" -Force }
  # ASCII, no BOM: the 3.3.5 client misreads a UTF-8 BOM.
  [IO.File]::WriteAllText($wtf, "set realmlist $RealmAddress`r`n", [Text.Encoding]::ASCII)
  Write-Host "[bb] $($l.Name)\realmlist.wtf -> set realmlist $RealmAddress"
}
# The CoA launcher also writes <client>\realmlist.wtf (refs/coa-launcher-analysis.md section 3), so we do too.
$rootWtf = Join-Path $ClientDir "realmlist.wtf"
if (Test-Path $rootWtf) { Copy-Item $rootWtf "$rootWtf.bak" -Force }
[IO.File]::WriteAllText($rootWtf, "set realmlist $RealmAddress`r`n", [Text.Encoding]::ASCII)
Write-Host "[bb] realmlist.wtf (client root) -> set realmlist $RealmAddress"
# Make sure the client never tries a stale realm: WTF\Config.wtf may carry its own realmList line.
$cfg = Join-Path $ClientDir "WTF\Config.wtf"
if (Test-Path $cfg) {
  $lines = Get-Content $cfg | Where-Object { $_ -notmatch '^SET (realmList|realmName|portal) ' }
  Copy-Item $cfg "$cfg.bak" -Force
  [IO.File]::WriteAllLines($cfg, $lines, [Text.Encoding]::ASCII)
  Write-Host "[bb] removed cached realmList/realmName from WTF\Config.wtf (backup: Config.wtf.bak)"
}
Write-Host "[bb] DONE. Start the client with $ClientDir\Ascension.exe (never with the old launcher)."
