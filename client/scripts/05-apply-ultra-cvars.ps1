<#
.SYNOPSIS
  Plan P13.3: merge client\config\Config.ultra.wtf into <ClientDir>\WTF\Config.wtf (backup first).
  -Restore puts the previous Config.wtf back.
#>
[CmdletBinding()]
param([string] $ClientDir = "E:\Bronzebeard\game\client-hd", [switch] $Restore)
$ErrorActionPreference = "Stop"
$cfg = Join-Path $ClientDir "WTF\Config.wtf"
$bak = "$cfg.pre-ultra"
if ($Restore) { if (-not (Test-Path $bak)) { throw "no $bak" }; Copy-Item $bak $cfg -Force; Write-Host "[bb] restored $cfg"; exit 0 }
New-Item -ItemType Directory -Force -Path (Split-Path $cfg) | Out-Null
if ((Test-Path $cfg) -and -not (Test-Path $bak)) { Copy-Item $cfg $bak }
$lines = if (Test-Path $cfg) { [System.Collections.Generic.List[string]](Get-Content $cfg) } else { New-Object System.Collections.Generic.List[string] }
$ultra = Get-Content (Join-Path $PSScriptRoot "..\config\Config.ultra.wtf") | Where-Object { $_ -match '^SET \S+ ".*"$' }
foreach ($u in $ultra) {
  $name = ($u -split ' ')[1]
  $i = $lines.FindIndex({ param($l) $l -match "^SET $([regex]::Escape($name)) " })
  if ($i -ge 0) { $lines[$i] = $u } else { $lines.Add($u) }
}
[IO.File]::WriteAllLines($cfg, $lines, [Text.Encoding]::ASCII)
Write-Host "[bb] applied $($ultra.Count) CVars to $cfg (backup: $bak). Check in game with /console <name>."
