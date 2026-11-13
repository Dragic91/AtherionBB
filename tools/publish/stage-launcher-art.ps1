<#
.SYNOPSIS
  Stage the launcher-art layer (D-036): the cinematic hero loops the ui-v3 premium pass shows, which are in no MPQ.
.DESCRIPTION
  Reads the hero-loop lines of launcher\tools\client-art-pack.list (the one list of which loops the UI uses) and writes,
  outside the repo, a flat release folder for bb-publish:
    hero-<id>.webm         copied byte for byte from <pack>\video\bb-<id>-1280.webm (tools/assets/make_hero_loops.py)
    hero-<id>-poster.png   the 1280 poster frame (<pack>\video\bb-<id>-poster-1280.jpg) re-encoded as PNG, because the
                           app serves only .png images (src-tauri art.rs)
    shop-<name>.png        the shop's web-captured store art (shop-* lines, P20.16: banner, category tiles, mount promos),
                           re-encoded from WebP by launcher\ui-v3\scripts\webp-to-png.mjs (needs node + its Playwright)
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
$shop = @()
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
  } elseif ($dst -match '^(shop-[a-z0-9-]+)\.webp$') {
    $shop += '{0}={1}.png' -f (Join-Path $Pack $src), $Matches[1]
  }
}
# P20.16 per-offer renders (another agent's output): <Pack>\shop-renders\<sku>\{card,hero}.webp -> shoprender-<sku slug>-<kind>.png
# (the slug rule of ui-v3 art.ts shopRender: lower case, every other run of characters -> '-'). model.glb is not staged.
$renders = Join-Path $Pack 'shop-renders'
if (Test-Path $renders) {
  foreach ($d in Get-ChildItem $renders -Directory) {
    $slug = (($d.Name.ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim('-'))
    if ($slug.Length -gt 80) { $slug = $slug.Substring(0, 80) }
    foreach ($kind in 'card', 'hero') {
      $f = Join-Path $d.FullName "$kind.webp"
      if (Test-Path $f) { $shop += '{0}=shoprender-{1}-{2}.png' -f $f, $slug, $kind }
    }
  }
}
if ($shop.Count) {
  # P20.16 shop art (web-captured store art, spec §3.2): WebP -> PNG in headless Chromium (System.Drawing has no WebP)
  $ui = Join-Path $repo 'launcher\ui-v3'
  Push-Location $ui
  $listFile = Join-Path $env:TEMP ("bb-webp-list-{0}.txt" -f $Version)   # list file: ~1,600 pairs exceed the command-line limit
  [System.IO.File]::WriteAllLines($listFile, [string[]]$shop)
  try { & node scripts/webp-to-png.mjs $dest "@$listFile"; if ($LASTEXITCODE -ne 0) { throw "webp-to-png failed" } } finally { Pop-Location; Remove-Item $listFile -ErrorAction SilentlyContinue }
  $n += $shop.Count
}
if ($n -eq 0) { throw "no hero-loop lines in $list" }
$files = Get-ChildItem $dest -File | Sort-Object Name
foreach ($f in $files) {
  if ($f.Name -notmatch '^[a-z0-9-]+\.(webm|png)$') { throw "unexpected file $($f.Name)" }
  Write-Output ("{0,-40} {1,10} bytes  sha256 {2}" -f $f.Name, $f.Length, (Get-FileHash -Algorithm SHA256 $f.FullName).Hash.ToLower())
}
Write-Output ("STAGED launcher-art {0}: {1} files, {2:n1} MB -> {3}" -f $Version, $files.Count, (($files | Measure-Object Length -Sum).Sum / 1MB), $dest)
