<#
.SYNOPSIS
  Stage the launcher-art layer (D-036): the cinematic hero loops the ui-v3 premium pass shows, which are in no MPQ.
.DESCRIPTION
  Reads the hero-loop lines of launcher\tools\client-art-pack.list (the one list of which loops the UI uses) and writes,
  outside the repo, a flat release folder for bb-publish:
    hero-<id>.webm         copied byte for byte from <pack>\video\bb-<id>-1280.webm (tools/assets/make_hero_loops.py)
    hero-<id>-poster.png   the 1280 poster frame (<pack>\video\bb-<id>-poster-1280.jpg) re-encoded as PNG, because the
                           app serves only .png images (src-tauri art.rs)
  No ffmpeg on the player's PC and nothing in the exe/installer: the folder is published to the private feed's
  launcher-art/ sub-feed (tools\publish\releases\launcher-art-*.toml, origin client) and the launcher installs it into
  %LOCALAPPDATA%\Bronzebeard\Launcher\launcher-art with the normal signed-manifest engine.
  Every output is client-origin (D-032): never commit it, never publish it with --public.
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\stage-launcher-art.ps1 -Version 1.0.0
#>
param(
  [Parameter(Mandatory = $true)] [string] $Version,
  [string] $Pack = 'E:\Bronzebeard\assets-private',
  [string] $Out = 'E:\Bronzebeard\build\launcher-art'
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$list = Join-Path $repo 'launcher\tools\client-art-pack.list'
$dest = Join-Path $Out $Version
if ($dest.StartsWith($repo, [StringComparison]::OrdinalIgnoreCase)) { throw "output $dest is inside the repo (client-origin art is never committed)" }
if (Test-Path $dest) { throw "$dest exists: a staged version is immutable, pick a new -Version" }
New-Item -ItemType Directory -Force $dest | Out-Null

$n = 0
foreach ($raw in Get-Content $list) {
  $line = ($raw -split '#', 2)[0].Trim()
  if (-not $line) { continue }
  $cols = $line -split '\|' | ForEach-Object { $_.Trim() }
  $src, $dst = $cols[0], $cols[1]
  if ($dst -match '^hero-[a-z0-9-]+\.webm$') {
    Copy-Item (Join-Path $Pack $src) (Join-Path $dest $dst)
    $n++
  } elseif ($dst -match '^(hero-[a-z0-9-]+-poster)\.webp$') {
    $png = "$($Matches[1]).png"
    $jpg = Join-Path $Pack ($src -replace '\.webp$', '.jpg')
    $img = [Drawing.Image]::FromFile($jpg)
    try { $img.Save((Join-Path $dest $png), [Drawing.Imaging.ImageFormat]::Png) } finally { $img.Dispose() }
    $n++
  }
}
if ($n -eq 0) { throw "no hero-loop lines in $list" }
$files = Get-ChildItem $dest -File | Sort-Object Name
foreach ($f in $files) {
  if ($f.Name -notmatch '^[a-z0-9-]+\.(webm|png)$') { throw "unexpected file $($f.Name)" }
  Write-Output ("{0,-40} {1,10} bytes  sha256 {2}" -f $f.Name, $f.Length, (Get-FileHash -Algorithm SHA256 $f.FullName).Hash.ToLower())
}
Write-Output ("STAGED launcher-art {0}: {1} files, {2:n1} MB -> {3}" -f $Version, $files.Count, (($files | Measure-Object Length -Sum).Sum / 1MB), $dest)
