<#
.SYNOPSIS
  Client verification. Ends with "CLIENT VERIFY: PASSED" or "CLIENT VERIFY: FAILED (n)".

.DESCRIPTION
  - required files present (Ascension.exe, Extensions.dll, base MPQs)
  - realmlist.wtf points at -RealmAddress
  - pristine files unchanged vs manifests\pristine-manifest.csv (skips the allowed edits)
  - every added Patch-ZZ*.MPQ contains no DBFilesClient\ entries; every DBC in our patch-ZYBB.MPQ is byte-identical
    to the server DataDir copy (-ServerDbcDir), CLAUDE.md 3.3 (needs -Mpqcli)
  - the authserver port answers
#>
[CmdletBinding()]
param(
  [string] $ClientDir = "E:\Bronzebeard\game\client",
  [string] $RealmAddress = "127.0.0.1",
  [int]    $AuthPort = 3724,
  [string] $Mpqcli = "",
  [string] $ServerDbcDir = "\\wsl$\Ubuntu-24.04\home\bronzebeard\bb-runtime\run\data\dbc",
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

# D-042: the release's game exe is the native 64-bit Atherion.exe (an overlay file, so the pristine baseline has none).
Write-Host "== Atherion.exe (64-bit client, D-042)"
$ath = Join-Path $ClientDir "Atherion.exe"
if (-not (Test-Path $ath)) {
  Write-Host "  info  Atherion.exe not in this folder (baseline or a release before 0.4.29)"
} else {
  $b = [System.IO.File]::ReadAllBytes($ath)
  $pe = [BitConverter]::ToInt32($b, 0x3C)
  if ($b[0] -eq 0x4D -and $b[1] -eq 0x5A -and [BitConverter]::ToUInt16($b, $pe + 4) -eq 0x8664) { Pass "Atherion.exe is an x64 PE image" } else { Fail "Atherion.exe is not an x64 PE image" }
  $pinFile = Join-Path $PSScriptRoot "..\atherion64\SOURCE_PIN"
  $pin = @{}
  if (Test-Path $pinFile) { Get-Content $pinFile | ForEach-Object { if ($_ -match '^\s*([a-z0-9_]+)\s*=\s*(.*?)\s*$') { $pin[$Matches[1]] = $Matches[2] } } }
  $sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $ath).Hash.ToLowerInvariant()
  if (-not $pin['atherion_exe_sha256']) { Warn "no client\atherion64\SOURCE_PIN to compare Atherion.exe with" }
  elseif ($sha -eq $pin['atherion_exe_sha256']) { Pass "Atherion.exe matches SOURCE_PIN (coa64 $($pin['source_commit'].Substring(0,7)))" }
  else { Warn "Atherion.exe $($sha.Substring(0,12)) is not the pinned build $($pin['atherion_exe_sha256'].Substring(0,12)) (another release or a test build)" }
  $deps = Select-String -LiteralPath $ath -Pattern 'Extensions\.dll' -SimpleMatch -Quiet
  if (-not $deps) { Pass "Atherion.exe does not reference Extensions.dll" } else { Warn "Atherion.exe contains the string Extensions.dll" }
}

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
    if ($r.Path -match '^(d3d9|dxgi|d3d11)\.dll$' -and -not (Test-Path -LiteralPath $p) -and (Test-Path -LiteralPath "$p.DISABLED")) { $p = "$p.DISABLED" }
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

Write-Host "== add-on archives (client and server DBCs match)"
# Ultra-HD archives (Patch-ZZ*) may not carry any DBC. Our own client patch (patch-ZYBB, Z03) ships the tables of
# atherion_dbc.py and charbaseinfo.py, which 30-extract-data.sh writes to the server DataDir too: each one must be
# byte-identical to the DataDir copy (CLAUDE.md 3.3: same DBC set).
$zz = @(Get-ChildItem (Join-Path $ClientDir "Data") -Filter "*.MPQ" -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "Patch-ZZ*.MPQ" -or $_.Name -like "patch-ZYBB.MPQ" })
if (-not $zz) { Pass "no Patch-ZZ*.MPQ / patch-ZYBB.MPQ (pristine profile)" }
elseif (-not $Mpqcli) { Warn "$($zz.Count) add-on archive(s) present; pass -Mpqcli <path\mpqcli.exe> to check them for DBFilesClient entries" }
else {
  foreach ($m in $zz) {
    $dbc = @(& $Mpqcli list $m.FullName 2>$null | Where-Object { $_ -match '^DBFilesClient\\' })
    if (-not $dbc) { Pass "$($m.Name): no DBFilesClient entries"; continue }
    if ($m.Name -notlike "patch-ZYBB.MPQ") { Fail "$($m.Name) overrides $($dbc.Count) DBC files (e.g. $($dbc[0])) - remove it"; continue }
    if (-not (Test-Path $ServerDbcDir)) { Warn "$($m.Name) ships $($dbc.Count) DBC files; server DataDir $ServerDbcDir not reachable to compare"; continue }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("bb-verify-dbc-" + [guid]::NewGuid())
    New-Item -ItemType Directory $tmp | Out-Null
    try {
      $differ = @()
      foreach ($member in $dbc) {
        $name = Split-Path $member -Leaf
        $ErrorActionPreference = "Continue"
        & $Mpqcli extract -f $member -o $tmp $m.FullName 2>&1 | Out-Null
        $ErrorActionPreference = "Stop"
        $got = Get-ChildItem $tmp -Recurse -File | Where-Object { $_.Name -eq $name } | Select-Object -First 1
        $srv = Join-Path $ServerDbcDir $name
        if (-not $got -or -not (Test-Path $srv) -or (Get-FileHash $got.FullName).Hash -ne (Get-FileHash $srv).Hash) { $differ += $name }
        if ($got) { Remove-Item $got.FullName }
      }
      if ($differ) { Fail "$($m.Name): $($differ.Count) of $($dbc.Count) DBC files differ from the server DataDir (e.g. $($differ[0]))" }
      else { Pass "$($m.Name): $($dbc.Count) DBC files, each identical to the server DataDir copy" }
    } finally { Remove-Item -Recurse -Force $tmp }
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
