<#
.SYNOPSIS
  Build the signed Atherion launcher installer (LAUNCHER.md §2.11, §6.5 release job, §6.6; plan P16.6).
.DESCRIPTION
  1. Checks mpqcli v0.12.0 (D-017a) against the release's checksums.txt and stages it as tools\mpqcli.exe (runtime
     client-art extraction, D-032), plus feed.json (installer defaults: feed URL, no secret).
  2. Runs the pinned Tauri CLI (launcher\installer\package.json) -> NSIS per-user installer. The UI build strips
     client art (ui-v3 build); nothing from the client is a bundle resource.
  3. Authenticode-signs the app exe, the uninstaller and the installer through sign-authenticode.ps1 (bundler
     signCommand) unless -NoSign; then `signtool verify /pa` (passes only on a PC that trusts the certificate).
  4. Copies the installer to <target>\installer\Atherion-Launcher_<version>_x64-setup.exe (<target> = $env:CARGO_TARGET_DIR or launcher\target), checks the size
     (< 15 MB) and runs check-installer.ps1 (silent install into a temp folder, scan, uninstall).
  The version comes from launcher\src-tauri\Cargo.toml (-Version must match when given).
  Publish for self-update afterwards: publish.ps1 launcher-publish --feed … --channel test --installer <exe> --version <v>
  --base-url http://127.0.0.1:8380/ --key E:\Bronzebeard\secrets\signing\bb-updater-2026a.key.json
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\build-launcher.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\build-launcher.ps1 -FeedUrl https://bb.tailnet.ts.net/
#>
param(
  [string] $Version,
  [string] $FeedUrl = '',
  [string] $MpqcliDir = 'E:\Bronzebeard\tools\mpqcli\v0.12.0',
  [switch] $NoSign,
  [switch] $SkipInstallCheck
)
$ErrorActionPreference = 'Stop'
$launcher = (Resolve-Path (Join-Path $PSScriptRoot '..\..\launcher')).Path
$cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
if (Test-Path $cargoBin) { $env:PATH = "$cargoBin;$env:PATH" }
$sw = [Diagnostics.Stopwatch]::StartNew()

$cargoVersion = (Select-String -Path "$launcher\src-tauri\Cargo.toml" -Pattern '^version = "([^"]+)"').Matches[0].Groups[1].Value
if ($Version -and $Version -ne $cargoVersion) { throw "-Version $Version but src-tauri/Cargo.toml says $cargoVersion" }
$Version = $cargoVersion
Write-Output "== Atherion launcher $Version"
# CARGO_TARGET_DIR moves the whole build (cargo + the Tauri bundler), e.g. to leave a running launcher\target\release exe alone
$target = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { Join-Path $launcher 'target' }
Write-Output "target dir: $target"

# 1. bundle resources (outside git: target\bundle-res)
$res = Join-Path $launcher 'target\bundle-res'
New-Item -ItemType Directory -Force "$res\tools" | Out-Null
$src = Join-Path $MpqcliDir 'mpqcli-windows-x86_64.exe'
$want = (Get-Content (Join-Path $MpqcliDir 'checksums.txt') | Where-Object { $_ -match '\smpqcli-windows-x86_64\.exe$' }) -replace '\s.*$', ''
$have = (Get-FileHash -Algorithm SHA256 $src).Hash.ToLower()
if (-not $want -or $have -ne $want.ToLower()) { throw "mpqcli checksum mismatch: $have vs checksums.txt $want" }
Copy-Item $src "$res\tools\mpqcli.exe" -Force
if ((Get-FileHash -Algorithm SHA256 "$res\tools\mpqcli.exe").Hash.ToLower() -ne $have) { throw 'staged mpqcli differs' }
Write-Output "mpqcli v0.12.0 sha256 $have = checksums.txt (staged as tools\mpqcli.exe)"
$feed = [ordered]@{ feedUrl = $FeedUrl; feedCaPin = $null }
[IO.File]::WriteAllText("$res\feed.json", ($feed | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))

# 2. Tauri CLI (pinned) + config overlay: resources + signing
Push-Location "$launcher\installer"
try { cmd /c "npm ci --no-audit --no-fund 2>&1" | Out-Null; if ($LASTEXITCODE) { throw 'npm ci (installer) failed' } } finally { Pop-Location }
$overlay = @{ bundle = @{ resources = @{ ($res + '\tools\mpqcli.exe').Replace('\', '/') = 'tools/mpqcli.exe'; ($res + '\feed.json').Replace('\', '/') = 'feed.json' } } }
if (-not $NoSign) {
  $signer = (Resolve-Path (Join-Path $PSScriptRoot 'sign-authenticode.ps1')).Path
  $overlay.bundle.windows = @{ signCommand = "powershell -NoProfile -ExecutionPolicy Bypass -File $signer %1" }
}
$overlayFile = Join-Path $launcher 'target\bundle-res\tauri.overlay.json'
[IO.File]::WriteAllText($overlayFile, ($overlay | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding $false))
Push-Location $launcher
try {
  cmd /c "installer\node_modules\.bin\tauri.cmd build --bundles nsis --config `"$overlayFile`" 2>&1"
  if ($LASTEXITCODE) { throw "tauri build failed ($LASTEXITCODE)" }
} finally { Pop-Location }

# 3./4. collect, verify, check
$built = Get-ChildItem "$target\release\bundle\nsis" -Filter "*_${Version}_x64-setup.exe" | Select-Object -First 1
if (-not $built) { throw "installer for $Version not found" }
$outDir = Join-Path $target 'installer'
New-Item -ItemType Directory -Force $outDir | Out-Null
$out = Join-Path $outDir "Atherion-Launcher_${Version}_x64-setup.exe"
Copy-Item $built.FullName $out -Force
$mb = (Get-Item $out).Length / 1MB
Write-Output ("installer {0} ({1:n2} MB, sha256 {2})" -f $out, $mb, (Get-FileHash -Algorithm SHA256 $out).Hash.ToLower())
if ($mb -ge 15) { throw 'installer is not < 15 MB (LAUNCHER.md §8 P16.6)' }
foreach ($f in @($out)) {
  if (-not (Test-Path $f)) { continue }
  $s = Get-AuthenticodeSignature $f
  Write-Output ("authenticode {0}: {1} ({2}) signer {3} timestamp {4}" -f (Split-Path $f -Leaf), $s.Status, $s.StatusMessage, $s.SignerCertificate.Subject, $s.TimeStamperCertificate.Subject)
}
if (-not $SkipInstallCheck) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'check-installer.ps1') $out
  if ($LASTEXITCODE) { throw 'check-installer failed' }
}
Write-Output ("BUILD LAUNCHER: OK {0} in {1:n0} s" -f $Version, $sw.Elapsed.TotalSeconds)
