<#
.SYNOPSIS
  Build the native 64-bit client Atherion.exe from the private coa64 source and stage it into the client-overlay
  folder that a release definition (tools/publish/releases/*.toml) reads as a layer. Records the pin in SOURCE_PIN.

.DESCRIPTION
  Never publishes and never commits a binary: it only fills E:\Bronzebeard\build\client-overlay\<Version>\
  (Atherion.exe, optional x64\d3d9.dll) and rewrites client\atherion64\SOURCE_PIN (text: commit + SHA-256).
  The publish step stays the normal one (tools\publish\publish.ps1 build <release.toml> ...), see README.md.

  Steps:
    1. the source must be a clean git checkout (-AllowDirty marks the pin dirty instead of refusing)
    2. BuildAtherion.bat (Wow + dxvk), then Tools\coa\check.bat (build + CoATests + Tools/coa unittest); any failure stops
    3. Atherion.exe (and x64\d3d9.dll) must be x64 PE images
    4. copy into the overlay; an existing file there is removed first, because overlay folders share files with
       earlier versions by hard link and an in-place overwrite would change those versions too
    5. hash the staged copies, compare them with the source, write SOURCE_PIN

.EXAMPLE
  client\atherion64\build.ps1 -Version 0.5.0
.EXAMPLE
  client\atherion64\build.ps1 -Version 0.5.0 -SkipBuild     # stage bin\Win as it is (pin says rebuilt=false)
.EXAMPLE
  client\atherion64\build.ps1 -Verify E:\Bronzebeard\build\client-overlay\0.5.0   # staged files match SOURCE_PIN?
#>
[CmdletBinding(DefaultParameterSetName = 'Build')]
param(
  [Parameter(Mandatory, ParameterSetName = 'Build')] [string] $Version,
  [Parameter(ParameterSetName = 'Build')] [string] $Source = 'E:\Bronzebeard\work\coa64',
  [Parameter(ParameterSetName = 'Build')] [string] $OverlayRoot = 'E:\Bronzebeard\build\client-overlay',
  [Parameter(ParameterSetName = 'Build')] [switch] $SkipBuild,
  [Parameter(ParameterSetName = 'Build')] [switch] $SkipChecks,
  [Parameter(ParameterSetName = 'Build')] [switch] $NoDxvk,
  [Parameter(ParameterSetName = 'Build')] [switch] $AllowDirty,
  [Parameter(Mandatory, ParameterSetName = 'Verify')] [string] $Verify,
  [string] $PinFile = ''
)
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 has no $PSScriptRoot while it binds parameter defaults
if (-not $PinFile) { $PinFile = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'SOURCE_PIN' }

function Fail([string] $m) { Write-Host "ATHERION64: FAILED: $m" -ForegroundColor Red; exit 1 }

function Get-Sha256([string] $p) { (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash.ToLowerInvariant() }

# PE machine type of an image: 0x8664 = x64 (AMD64).
function Test-X64Image([string] $p) {
  $b = [System.IO.File]::ReadAllBytes($p)
  if ($b.Length -lt 0x40 -or $b[0] -ne 0x4D -or $b[1] -ne 0x5A) { return $false }
  $pe = [BitConverter]::ToInt32($b, 0x3C)
  if ($pe -lt 0 -or $pe + 6 -gt $b.Length) { return $false }
  if ($b[$pe] -ne 0x50 -or $b[$pe + 1] -ne 0x45) { return $false }
  return ([BitConverter]::ToUInt16($b, $pe + 4) -eq 0x8664)
}

function Read-Pin([string] $p) {
  $h = @{}
  if (-not (Test-Path -LiteralPath $p)) { return $h }
  foreach ($l in Get-Content -LiteralPath $p) {
    if ($l -match '^\s*([a-z0-9_]+)\s*=\s*(.*?)\s*$') { $h[$Matches[1]] = $Matches[2] }
  }
  return $h
}

# ---------------------------------------------------------------- verify mode
if ($PSCmdlet.ParameterSetName -eq 'Verify') {
  $pin = Read-Pin $PinFile
  if (-not $pin['atherion_exe_sha256']) { Fail "no atherion_exe_sha256 in $PinFile" }
  $bad = 0
  $checks = @(@('Atherion.exe', 'atherion_exe_sha256'), @('x64\d3d9.dll', 'x64_d3d9_dll_sha256'))
  foreach ($c in $checks) {
    $want = $pin[$c[1]]
    $f = Join-Path $Verify $c[0]
    if (-not $want -or $want -eq 'none') {
      if (Test-Path -LiteralPath $f) { Write-Host "  extra  $($c[0]) (not pinned)"; $bad++ } else { Write-Host "  ok     $($c[0]) (not pinned, absent)" }
      continue
    }
    if (-not (Test-Path -LiteralPath $f)) { Write-Host "  MISS   $($c[0])"; $bad++; continue }
    $got = Get-Sha256 $f
    if ($got -eq $want) { Write-Host "  ok     $($c[0]) $got" } else { Write-Host "  DIFF   $($c[0]) $got (pin $want)"; $bad++ }
  }
  if ($bad) { Fail "$bad file(s) do not match $PinFile" }
  Write-Host "ATHERION64 VERIFY: PASSED (commit $($pin['source_commit']))"
  exit 0
}

# ---------------------------------------------------------------- build mode
if ($Version -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$') { Fail "version '$Version' is not MAJOR.MINOR.PATCH[-pre]" }
if (-not (Test-Path -LiteralPath (Join-Path $Source '.git'))) { Fail "$Source is not a git checkout" }
$git = (Get-Command git -ErrorAction Stop).Source

$commit = (& $git -C $Source rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $commit -notmatch '^[0-9a-f]{40}$') { Fail "cannot read the source commit" }
$dirtyList = & $git -C $Source status --porcelain
$dirty = [bool]($dirtyList | Where-Object { $_ })
if ($dirty -and -not $AllowDirty) { Fail "uncommitted changes in $Source (commit them, or pass -AllowDirty: the pin is then marked dirty)" }

if (-not $SkipBuild) {
  Write-Host "== BuildAtherion.bat ($($commit.Substring(0,7)))"
  & cmd.exe /d /c "`"$(Join-Path $Source 'BuildAtherion.bat')`""
  if ($LASTEXITCODE -ne 0) { Fail "BuildAtherion.bat exit $LASTEXITCODE" }
  if (-not $SkipChecks) {
    Write-Host "== Tools\coa\check.bat (build + CoATests + Tools/coa unittest)"
    & cmd.exe /d /c "`"$(Join-Path $Source 'Tools\coa\check.bat')`""
    if ($LASTEXITCODE -ne 0) { Fail "Tools\coa\check.bat exit $LASTEXITCODE" }
  }
}

$bin = Join-Path $Source 'bin\Win'
$exe = Join-Path $bin 'Atherion.exe'
$dxvk = Join-Path $bin 'x64\d3d9.dll'
if (-not (Test-Path -LiteralPath $exe)) { Fail "$exe is missing (build first, or drop -SkipBuild)" }
if (-not (Test-X64Image $exe)) { Fail "$exe is not an x64 PE image" }
$withDxvk = (-not $NoDxvk) -and (Test-Path -LiteralPath $dxvk)
if ($withDxvk -and -not (Test-X64Image $dxvk)) { Fail "$dxvk is not an x64 PE image" }
$builtAt = (Get-Item -LiteralPath $exe).LastWriteTime.ToString('yyyy-MM-ddTHH:mm:sszzz')

$dest = Join-Path $OverlayRoot $Version
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$staged = @()
function Copy-Fresh([string] $from, [string] $rel) {
  $to = Join-Path $dest $rel
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
  # remove first: the overlay may hard-link this path to an earlier version's file
  if (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Force }
  Copy-Item -LiteralPath $from -Destination $to
  if ((Get-Sha256 $to) -ne (Get-Sha256 $from)) { Fail "copy of $rel does not match its source" }
  return $to
}
$exeTo = Copy-Fresh $exe 'Atherion.exe'
$staged += 'Atherion.exe'
$dxvkHash = 'none'
if ($withDxvk) {
  $dxvkTo = Copy-Fresh $dxvk 'x64\d3d9.dll'
  $staged += 'x64\d3d9.dll'
  $dxvkHash = Get-Sha256 $dxvkTo
} elseif (Test-Path -LiteralPath (Join-Path $dest 'x64\d3d9.dll')) {
  Fail "$dest\x64\d3d9.dll exists but is not being staged (remove it or drop -NoDxvk)"
}
$exeHash = Get-Sha256 $exeTo

$lines = @(
  '# Atherion.exe (native 64-bit client) pin. Written by client/atherion64/build.ps1; the source is private and never',
  '# committed (README.md). rebuilt=false means bin\Win was staged as found, so source_commit is the checkout HEAD at',
  '# staging time, not proven to be the commit the exe was built from.',
  "source_commit=$commit",
  "source_dirty=$($dirty.ToString().ToLowerInvariant())",
  "rebuilt=$((-not $SkipBuild).ToString().ToLowerInvariant())",
  "checks_run=$((-not $SkipBuild -and -not $SkipChecks).ToString().ToLowerInvariant())",
  "exe_built_at=$builtAt",
  "atherion_exe_sha256=$exeHash",
  "atherion_exe_size=$((Get-Item -LiteralPath $exeTo).Length)",
  "x64_d3d9_dll_sha256=$dxvkHash",
  "staged_version=$Version",
  "staged_at=$((Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz'))"
)
[System.IO.File]::WriteAllText($PinFile, (($lines -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))

Write-Host ""
Write-Host "staged into $dest : $($staged -join ', ')"
Write-Host "  Atherion.exe  $exeHash"
Write-Host "  x64\d3d9.dll  $dxvkHash"
Write-Host "pin written: $PinFile"
Write-Host "next (nothing was published): add a layer + gameExe to the release definition, see client\atherion64\README.md"
Write-Host "ATHERION64 STAGE: PASSED"
