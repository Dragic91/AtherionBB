<#
.SYNOPSIS
  Plan P13.2: install (or roll back) the "Ascension 3.3.5a - Bronzebeard Ultra-HD Mod Pack" v2.0 (Nexus Mods,
  World of Warcraft mod 886), reversibly.

.DESCRIPTION
  Do this ONLY after the server data has been extracted (plan P5) and the pristine client has
  logged in once (plan P8): map_extractor reads every patch*.MPQ, so HD archives must never reach the server.
  - Download parts 1 and 2 yourself from Nexus Mods (needs an account), extract both into ONE folder = -PackDir.
    That folder should hold Data\Patch-ZZ*.MPQ (and possibly dxvk files, dxvk.conf, Interface\...).
  - v2.0 expects Ascension's own HD archive (Patch-6.MPQ) to be present; older notes said to remove
    Patch-5/6. Default: keep them. -RemoveAscensionHd moves them into the backup instead.
  - Every file that would be overwritten is backed up to <ClientDir>\_bb_hd_backup\<timestamp>\ with
    a list of the newly added files, so -Restore puts the client back exactly.
  - With -Mpqcli, every incoming MPQ is listed first and REFUSED if it contains DBFilesClient\ entries
    (the client must keep the server's DBC set; see refs/coa-repo-facts.md).

.EXAMPLE
  .\04-install-ultra-hd.ps1 -ClientDir E:\Bronzebeard\game\client-hd -PackDir D:\Downloads\BB-UltraHD-v2 -Mpqcli C:\tools\mpqcli.exe
  .\04-install-ultra-hd.ps1 -ClientDir E:\Bronzebeard\game\client-hd -Restore
#>
[CmdletBinding(DefaultParameterSetName = "Install")]
param(
  [string] $ClientDir = "E:\Bronzebeard\game\client-hd",
  [Parameter(ParameterSetName = "Install", Mandatory)] [string] $PackDir,
  [Parameter(ParameterSetName = "Install")] [string] $Mpqcli = "",
  [Parameter(ParameterSetName = "Install")] [switch] $RemoveAscensionHd,
  [Parameter(ParameterSetName = "Install")] [switch] $AllowDbc,
  [Parameter(ParameterSetName = "Restore", Mandatory)] [switch] $Restore
)
$ErrorActionPreference = "Stop"
if (Get-Process -Name "Ascension","Wow" -ErrorAction SilentlyContinue) { throw "Close the game first." }
if (-not (Test-Path (Join-Path $ClientDir "Ascension.exe"))) { throw "$ClientDir is not a client folder" }
$backupRoot = Join-Path $ClientDir "_bb_hd_backup"

if ($Restore) {
  $last = Get-ChildItem $backupRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
  if (-not $last) { throw "no HD install record in $backupRoot" }
  $added = Join-Path $last.FullName "added-files.txt"
  if (Test-Path $added) { Get-Content $added | ForEach-Object { $p = Join-Path $ClientDir $_; if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force } } }
  $files = Join-Path $last.FullName "files"
  if (Test-Path $files) { robocopy $files $ClientDir /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NP | Out-Null; if ($LASTEXITCODE -ge 8) { throw "restore copy failed" } }
  Remove-Item -Recurse -Force $last.FullName
  if (-not (Get-ChildItem $backupRoot -ErrorAction SilentlyContinue)) { Remove-Item -Force $backupRoot }
  Write-Host "[bb] restored the client from $($last.Name). Run 03-verify-client.ps1."
  exit 0
}

if (-not (Test-Path $PackDir)) { throw "PackDir $PackDir not found" }
# Accept either <pack>\Data\... or a flat folder of MPQs (then they go into Data\).
$packRoot = $PackDir
if (-not (Test-Path (Join-Path $PackDir "Data")) -and (Get-ChildItem $PackDir -Filter *.MPQ)) {
  Write-Host "[bb] pack has MPQs at top level - they will be placed in Data\"
  $flat = $true
} else { $flat = $false }

$incomingMpq = if ($flat) { Get-ChildItem $PackDir -Filter *.MPQ } else { Get-ChildItem (Join-Path $PackDir "Data") -Filter *.MPQ -ErrorAction SilentlyContinue }
if ($Mpqcli) {
  foreach ($m in $incomingMpq) {
    $dbc = & $Mpqcli list $m.FullName 2>$null | Where-Object { $_ -match '^DBFilesClient\\' }
    if ($dbc -and -not $AllowDbc) { throw "$($m.Name) contains $(@($dbc).Count) DBFilesClient entries - refusing (would desync client and server DBCs)." }
    Write-Host "[bb] $($m.Name): $(if ($dbc) { 'HAS DBC entries (allowed by -AllowDbc)' } else { 'no DBC entries' })"
  }
} else { Write-Warning "No -Mpqcli: incoming MPQs were NOT checked for DBC overrides. Check them before playing on the server." }

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$bk = Join-Path $backupRoot $stamp; $bkFiles = Join-Path $bk "files"
New-Item -ItemType Directory -Force -Path $bkFiles | Out-Null
$addedList = New-Object System.Collections.Generic.List[string]

foreach ($src in Get-ChildItem $PackDir -Recurse -File) {
  $rel = $src.FullName.Substring($PackDir.Length).TrimStart('\')
  if ($flat -and $src.Extension -ieq ".MPQ") { $rel = "Data\" + $src.Name }
  if ($rel -match '^(readme|.*\.txt$|.*\.url$)') { continue }
  $dst = Join-Path $ClientDir $rel
  if (Test-Path -LiteralPath $dst) {
    $b = Join-Path $bkFiles $rel; New-Item -ItemType Directory -Force -Path (Split-Path $b) | Out-Null
    Copy-Item -LiteralPath $dst $b -Force
  } else { $addedList.Add($rel) }
  New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
  Copy-Item -LiteralPath $src.FullName $dst -Force
}
if ($RemoveAscensionHd) {
  foreach ($n in @("Patch-5.MPQ", "Patch-6.MPQ")) {
    $p = Join-Path $ClientDir "Data\$n"
    if (Test-Path $p) { $b = Join-Path $bkFiles "Data\$n"; New-Item -ItemType Directory -Force -Path (Split-Path $b) | Out-Null; Move-Item $p $b -Force; Write-Host "[bb] moved $n into the backup" }
  }
}
$addedList | Set-Content (Join-Path $bk "added-files.txt")
@{ installed = $stamp; pack = $PackDir; removedAscensionHd = [bool]$RemoveAscensionHd; added = $addedList.Count } |
  ConvertTo-Json | Set-Content (Join-Path $bk "install.json")
Write-Host "[bb] Ultra-HD installed: $($addedList.Count) new files, overwritten files backed up in $bk"
Write-Host "[bb] Optional: ReShade 6.6.1 (with add-on support) -> target Ascension.exe -> Vulkan if DXVK is used, else DirectX 9."
Write-Host "[bb] Roll back any time: .\04-install-ultra-hd.ps1 -ClientDir '$ClientDir' -Restore"
