<#
.SYNOPSIS
  Installer content check (D-032 "no client art", D-010 "never ships the client"): silent per-user install of the NSIS
  installer into a temp folder WITHOUT shortcuts (/NS), scan every installed file, then silent uninstall.
.DESCRIPTION
  PASS only when the installed tree is exactly the allow-list (app exe, uninstaller, tools\mpqcli.exe, feed.json) with
  no raster image / BLP / MPQ / DBC bytes anywhere, the exe and installer carry an Authenticode signature by the
  project code-signing certificate (CN=Atherion Code Signing 2026b; unless -AllowUnsigned), the installer registers the atherion:// URL scheme
  (HKCU\Software\Classes\atherion -> the installed exe; src-tauri/src/deeplink.rs), and the uninstaller removes the folder, the Add/Remove
  Programs entry and the scheme again. An existing installation's keys (scheme included) are saved first and restored at the end. Silent uninstall answers "keep game files" (the hook's default).
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\check-installer.ps1 launcher\target\installer\Atherion-Launcher_0.4.0_x64-setup.exe
#>
param([Parameter(Mandatory, Position = 0)] [string] $Installer, [switch] $AllowUnsigned)
$ErrorActionPreference = 'Stop'
$Installer = (Resolve-Path $Installer).Path
$dir = Join-Path ([IO.Path]::GetTempPath()) ("bb-installer-check-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$uninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Atherion Launcher'
$prevKey = Test-Path $uninstKey
$schemeKey = 'HKCU:\Software\Classes\atherion'
# a real installation on this PC shares these per-user keys (Add/Remove entry, install location, URL scheme): save and restore them
$saved = @{}
foreach ($k in 'HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Atherion Launcher', 'HKCU\Software\Atherion\Atherion Launcher', 'HKCU\Software\Classes\atherion') {
  if (-not (Test-Path ('Registry::HKEY_CURRENT_USER' + $k.Substring(4)))) { continue }
  $f = Join-Path ([IO.Path]::GetTempPath()) ("bb-reg-" + [guid]::NewGuid().ToString('N') + '.reg')
  cmd /c "reg.exe export `"$k`" `"$f`" /y >nul 2>&1"
  if ($LASTEXITCODE -eq 0) { $saved[$k] = $f; Write-Output "saved $k (an existing installation)" }
}
$fail = @()
Write-Output "== check-installer $Installer"
$p = Start-Process -FilePath $Installer -ArgumentList '/S', '/NS', '/NOMIGRATE', "/D=$dir" -Wait -PassThru
Write-Output "install exit $($p.ExitCode) -> $dir"
$allowed = @('AtherionLauncher.exe', 'uninstall.exe', 'tools\mpqcli.exe', 'feed.json')
$files = Get-ChildItem $dir -Recurse -File | ForEach-Object { $_.FullName.Substring($dir.Length + 1) }
foreach ($f in $files) {
  $b = [IO.File]::ReadAllBytes((Join-Path $dir $f))
  $hex = -join ($b[0..11] | ForEach-Object { '{0:x2}' -f $_ })
  $magic = if ($hex.StartsWith('89504e47')) { 'PNG' } elseif ($hex.StartsWith('424c50')) { 'BLP' } elseif ($hex.StartsWith('4d50511a')) { 'MPQ' } `
    elseif ($hex.StartsWith('ffd8ff')) { 'JPEG' } elseif ($hex.StartsWith('52494646') -and $hex.Substring(16, 8) -eq '57454250') { 'WEBP' } elseif ($hex.StartsWith('57444243')) { 'DBC' } else { '' }
  $ok = ($allowed -contains $f) -and -not $magic
  Write-Output ("  {0,-28} {1,12:n0} bytes {2}{3}" -f $f, $b.Length, $(if ($magic) { "MAGIC=$magic " } else { '' }), $(if ($ok) { 'ok' } else { 'NOT ALLOWED' }))
  if (-not $ok) { $fail += "file $f" }
}
foreach ($a in $allowed) { if ($files -notcontains $a) { $fail += "missing $a" } }
# the exe's embedded UI assets are checked by the Rust test bundle_contains_no_client_art (embedded asset table);
# a string scan of the exe is meaningless (the code names the client-art folder and the extraction list on purpose)
$mpq = Get-FileHash -Algorithm SHA256 (Join-Path $dir 'tools\mpqcli.exe')
Write-Output "  tools\mpqcli.exe sha256 $($mpq.Hash.ToLower())"
if ($mpq.Hash.ToLower() -ne '20dc64097026a1535c8586f618f3acfb0f4a9e96270ad6f959ac5d2fa4db9179') { $fail += 'mpqcli hash is not v0.12.0 (D-017a)' }
foreach ($f in $Installer, (Join-Path $dir 'AtherionLauncher.exe'), (Join-Path $dir 'uninstall.exe')) {
  $s = Get-AuthenticodeSignature $f
  $signed = $s.SignerCertificate -and $s.SignerCertificate.Subject -like 'CN=Atherion Code Signing*'
  Write-Output ("  signature {0}: {1} signer={2}" -f (Split-Path $f -Leaf), $s.Status, $s.SignerCertificate.Subject)
  if (-not $signed -and -not $AllowUnsigned) { $fail += "unsigned $(Split-Path $f -Leaf)" }
}
# atherion:// deep links: the Tauri NSIS template writes the scheme declared in tauri.conf.json plugins.deep-link
$cmd = (Get-ItemProperty -Path "$schemeKey\shell\open\command" -ErrorAction SilentlyContinue).'(default)'
$want = '"' + (Join-Path $dir 'AtherionLauncher.exe') + '" "%1"'
$proto = (Get-ItemProperty -Path $schemeKey -ErrorAction SilentlyContinue).'URL Protocol'
Write-Output "  atherion:// scheme command: $cmd"
if ($cmd -ne $want -or $null -eq $proto) { $fail += "atherion:// scheme not registered (want $want)" }
$hadKey = Test-Path $uninstKey
$u = Start-Process -FilePath (Join-Path $dir 'uninstall.exe') -ArgumentList '/S' -Wait -PassThru
Start-Sleep 2   # the NSIS uninstaller copies itself to %TEMP% and returns early
for ($i = 0; $i -lt 30 -and (Test-Path $dir); $i++) { Start-Sleep 1 }
Write-Output "uninstall exit $($u.ExitCode); folder left: $(Test-Path $dir); Add/Remove entry before $hadKey after $(Test-Path $uninstKey)"
if (Test-Path $dir) { $fail += 'install folder not removed'; Get-ChildItem $dir -Recurse | ForEach-Object { "    left: $($_.FullName)" } }
if (Test-Path $uninstKey) { $fail += 'uninstall entry left' }
Write-Output "atherion:// scheme left after uninstall: $(Test-Path $schemeKey)"
if (Test-Path $schemeKey) { $fail += 'atherion:// scheme left after uninstall' }
# forget the temp install location so a later interactive install suggests the default folder again
Remove-Item 'HKCU:\Software\Atherion\Atherion Launcher' -Recurse -ErrorAction SilentlyContinue
if ((Test-Path 'HKCU:\Software\Atherion') -and -not (Get-ChildItem 'HKCU:\Software\Atherion')) { Remove-Item 'HKCU:\Software\Atherion' -ErrorAction SilentlyContinue }
foreach ($k in $saved.Keys) {
  cmd /c "reg.exe import `"$($saved[$k])`" >nul 2>&1"
  Remove-Item $saved[$k] -ErrorAction SilentlyContinue
  Write-Output "restored $k"
}
if ($fail) { Write-Output "CHECK INSTALLER: FAILED - $($fail -join '; ')"; exit 1 }
Write-Output 'CHECK INSTALLER: PASSED'
