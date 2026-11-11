<#
.SYNOPSIS
  Plan P2.2: freeze a PRISTINE copy of the Ascension client you already own, and hash it.

.DESCRIPTION
  Source = the client the CoA launcher installed (E:\Bronzebeard\Client), or any existing Ascension client.
  The CoA launcher's metadata folder (.coa-launcher) is not copied (D-010).
  If the source has .coa-launcher\state.json (CoA manifest: path/size/sha256), every copied file is checked
  against it and the run fails on any mismatch.
  Dest   = the frozen snapshot every later step uses (default E:\Bronzebeard\game\client).
  Writes  <repo>\client\manifests\pristine-manifest.csv  (path, size, SHA256).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\01-snapshot-client.ps1 -Source "E:\Bronzebeard\Client"
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory)] [string] $Source,
  [string] $Dest = "E:\Bronzebeard\game\client",
  [switch] $NoHash
)
$ErrorActionPreference = "Stop"
$manifestDir = Join-Path $PSScriptRoot "..\manifests"
New-Item -ItemType Directory -Force -Path $manifestDir | Out-Null

foreach ($f in @("Ascension.exe", "Extensions.dll", "Data")) {
  if (-not (Test-Path (Join-Path $Source $f))) { throw "Source is missing '$f' - is '$Source' an Ascension client folder?" }
}
if (Get-ChildItem (Join-Path $Source "Data") -Filter "Patch-ZZ*.MPQ" -ErrorAction SilentlyContinue) {
  Write-Warning "Source already contains Patch-ZZ*.MPQ (Ultra-HD pack). The snapshot will NOT be pristine. Remove them from the copy before extracting server data."
}
if (Get-Process -Name "Ascension","Wow","Ascension Launcher","ConquestOfAzeroth" -ErrorAction SilentlyContinue) { throw "Close the game and the launcher first." }

Write-Host "[bb] copying $Source -> $Dest (robocopy /MIR)"
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
robocopy $Source $Dest /MIR /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NFL /NDL /NP /XD Cache Logs Errors .coa-launcher | Out-Host
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }

# Baseline marker (docs/systems/LAUNCHER.md section 2.2): the Bronzebeard launcher may adopt (seed from)
# this folder read-only, but refuses to "manage it in place" or uninstall it. robocopy /MIR removes it
# on a re-run (it is not in the source), so it is written again here. Not part of the manifest.
$marker = Join-Path $Dest ".bronzebeard-baseline"
$markerText = "Bronzebeard baseline client snapshot - read only. Created by client/scripts/01-snapshot-client.ps1`r`n" +
  "source=$Source`r`ncreated=$((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))`r`n"
[IO.File]::WriteAllText($marker, $markerText, [Text.Encoding]::ASCII)
Write-Host "[bb] wrote baseline marker $marker"

$files = Get-ChildItem $Dest -Recurse -File | Where-Object { $_.FullName -notmatch '\\(WTF|Cache|Logs|Errors|Screenshots)\\' -and $_.Name -ne ".bronzebeard-baseline" }
$total = ($files | Measure-Object Length -Sum).Sum
Write-Host ("[bb] {0} files, {1:N1} GB" -f $files.Count, ($total / 1GB))

$rows = foreach ($f in $files) {
  $rel = $f.FullName.Substring($Dest.Length).TrimStart('\')
  $hash = if ($NoHash) { "" } else { (Get-FileHash -Algorithm SHA256 -LiteralPath $f.FullName).Hash }
  [pscustomobject]@{ Path = $rel; Size = $f.Length; SHA256 = $hash }
}
# Cross-check against the CoA launcher manifest when the source has one.
$ref = Join-Path $Source ".coa-launcher\state.json"
if ((Test-Path $ref) -and -not $NoHash) {
  $state = Get-Content $ref -Raw | ConvertFrom-Json
  $byPath = @{}
  foreach ($r in $rows) { $byPath[$r.Path.Replace("\", "/").ToLowerInvariant()] = $r }
  $bad = 0
  foreach ($e in $state.files) {
    $r = $byPath[$e.path.ToLowerInvariant()]
    if (-not $r) { Write-Warning "missing in copy: $($e.path)"; $bad++ }
    elseif ($r.Size -ne [long]$e.size -or $r.SHA256 -ne $e.sha256.ToUpperInvariant()) { Write-Warning "mismatch: $($e.path)"; $bad++ }
  }
  if ($bad) { throw "snapshot does not match the CoA manifest ($bad problems)" }
  Write-Host "[bb] verified against CoA manifest $($state.version): $($state.files.Count) files match"
}
$out = Join-Path $manifestDir "pristine-manifest.csv"
$rows | Sort-Object Path | Export-Csv -NoTypeInformation -Encoding UTF8 $out
$exe = (Get-Item (Join-Path $Dest "Ascension.exe")).VersionInfo
Write-Host "[bb] manifest: $out"
Write-Host "[bb] Ascension.exe version: $($exe.FileVersion) / product $($exe.ProductVersion)"
Write-Host "[bb] DONE. Next: 02-configure-client.ps1 -ClientDir '$Dest'"
