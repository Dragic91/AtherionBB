<#
.SYNOPSIS
  Client verification. Ends with "CLIENT VERIFY: PASSED" or "CLIENT VERIFY: FAILED (n)".

.DESCRIPTION
  - required files present (Ascension.exe, Extensions.dll, base MPQs)
  - realmlist.wtf points at -RealmAddress
  - pristine files unchanged vs manifests\pristine-manifest.csv (skips the allowed edits)
  - every added Patch-ZZ*.MPQ contains no DBFilesClient\ entries (needs -Mpqcli)
  - the authserver port answers
#>
[CmdletBinding()]
param(
  [string] $ClientDir = "E:\Bronzebeard\game\client",
  [string] $RealmAddress = "127.0.0.1",
  [int]    $AuthPort = 3724,
  [string] $Mpqcli = "",
  [switch] $SkipHashes
)
$ErrorActionPreference = "Stop"
$script:fails = 0
function Pass($m) { Write-Host "  PASS  $m" -ForegroundColor Green }
function Fail($m) { Write-Host "  FAIL  $m" -ForegroundColor Red; $script:fails++ }
function Warn($m) { Write-Host "  WARN  $m" -ForegroundColor Yellow }

Write-Host "== files"
foreach ($f in @("Ascension.exe", "Extensions.dll", "Data\common.MPQ", "Data\common-2.MPQ", "Data\expansion.MPQ", "Data\lichking.MPQ")) {
  if (Test-Path (Join-Path $ClientDir $f)) { Pass $f } else { Fail "$f missing" }
}
$exe = Join-Path $ClientDir "Ascension.exe"
if (Test-Path $exe) { Write-Host "  info  Ascension.exe $((Get-Item $exe).VersionInfo.FileVersion)" }

Write-Host "== realmlist"
$wtfs = @(Get-ChildItem (Join-Path $ClientDir "Data") -Recurse -Filter realmlist.wtf -ErrorAction SilentlyContinue)
$rootWtf = Join-Path $ClientDir "realmlist.wtf"
if (Test-Path $rootWtf) { $wtfs += Get-Item $rootWtf }
if (-not $wtfs) { Fail "no realmlist.wtf (run 02-configure-client.ps1)" }
foreach ($w in $wtfs) {
  $c = (Get-Content $w.FullName -Raw).Trim()
  if ($c -eq "set realmlist $RealmAddress") { Pass "$($w.Directory.Name)\realmlist.wtf = $c" } else { Fail "$($w.FullName) = '$c'" }
}

Write-Host "== pristine files"
$manifest = Join-Path $PSScriptRoot "..\manifests\pristine-manifest.csv"
if (-not (Test-Path $manifest)) { Warn "no manifest (run 01-snapshot-client.ps1)" }
else {
  $allowed = '^(Data\\[a-z]{2}[A-Z]{2}\\realmlist\.wtf(\.bak)?|WTF\\.*|Interface\\AddOns\\.*|_bb_hd_backup\\.*)$'
  $changed = 0; $missing = 0
  foreach ($r in Import-Csv $manifest) {
    if ($r.Path -match $allowed) { continue }
    $p = Join-Path $ClientDir $r.Path
    if (-not (Test-Path -LiteralPath $p)) { $missing++; if ($missing -le 10) { Warn "missing: $($r.Path)" }; continue }
    $fi = Get-Item -LiteralPath $p
    if ($fi.Length -ne [int64]$r.Size) { $changed++; if ($changed -le 10) { Warn "size changed: $($r.Path)" }; continue }
    if (-not $SkipHashes -and $r.SHA256 -and $r.Path -match '\.(exe|dll)$') {
      if ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash -ne $r.SHA256) { $changed++; Warn "hash changed: $($r.Path)" }
    }
  }
  $hd = Test-Path (Join-Path $ClientDir "_bb_hd_backup")
  if ($changed -eq 0 -and $missing -eq 0) { Pass "all pristine files unchanged" }
  elseif ($hd) { Warn "$changed changed / $missing missing - expected only if the Ultra-HD profile is installed (it is)" }
  else { Fail "$changed changed / $missing missing files and no HD install record - the client is not pristine" }
}

Write-Host "== add-on archives (no DBC overrides allowed)"
# Ultra-HD archives (Patch-ZZ*) and our own client patch (patch-ZYBB, Z03): neither may override a DBC (CLAUDE.md 3.3)
$zz = @(Get-ChildItem (Join-Path $ClientDir "Data") -Filter "*.MPQ" -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "Patch-ZZ*.MPQ" -or $_.Name -like "patch-ZYBB.MPQ" })
if (-not $zz) { Pass "no Patch-ZZ*.MPQ / patch-ZYBB.MPQ (pristine profile)" }
elseif (-not $Mpqcli) { Warn "$($zz.Count) add-on archive(s) present; pass -Mpqcli <path\mpqcli.exe> to check them for DBFilesClient entries" }
else {
  foreach ($m in $zz) {
    $dbc = & $Mpqcli list $m.FullName 2>$null | Where-Object { $_ -match '^DBFilesClient\\' }
    if ($dbc) { Fail "$($m.Name) overrides $(@($dbc).Count) DBC files (e.g. $(@($dbc)[0])) - remove it" } else { Pass "$($m.Name): no DBFilesClient entries" }
  }
}

Write-Host "== server reachability"
try {
  $t = New-Object Net.Sockets.TcpClient
  $iar = $t.BeginConnect($RealmAddress, $AuthPort, $null, $null)
  if ($iar.AsyncWaitHandle.WaitOne(3000) -and $t.Connected) { Pass "authserver $RealmAddress`:$AuthPort answers" } else { Fail "authserver $RealmAddress`:$AuthPort not reachable (server started? WSL port forwarding?)" }
  $t.Close()
} catch { Fail "authserver $RealmAddress`:$AuthPort : $($_.Exception.Message)" }

Write-Host ""
if ($script:fails -eq 0) { Write-Host "CLIENT VERIFY: PASSED" -ForegroundColor Green; exit 0 }
else { Write-Host "CLIENT VERIFY: FAILED ($script:fails)" -ForegroundColor Red; exit 1 }
