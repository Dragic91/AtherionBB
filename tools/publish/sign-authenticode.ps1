<#
.SYNOPSIS
  Authenticode-sign one file with the private code-signing certificate (LAUNCHER.md §6.6). Used as the Tauri bundler's
  `bundle.windows.signCommand` by build-launcher.ps1 (it signs the app exe, the uninstaller and the installer).
.DESCRIPTION
  signtool from the Windows 10/11 SDK (Visual Studio 2022), SHA-256 file digest, RFC 3161 timestamp (falls back to
  an untimestamped signature only with -AllowNoTimestamp, and says so). The PFX password is read from the DPAPI file
  next to the PFX; it reaches signtool through its command line (private build PC only).
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\sign-authenticode.ps1 path\to\file.exe
#>
param(
  [Parameter(Mandatory, Position = 0)] [string] $File,
  [string] $Pfx = 'E:\Bronzebeard\secrets\signing\atherion-codesign-2026b.pfx',
  [string[]] $TimestampUrls = @('http://timestamp.digicert.com', 'http://timestamp.sectigo.com'),
  [switch] $AllowNoTimestamp
)
$ErrorActionPreference = 'Stop'
function Find-SignTool {
  $root = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
  $c = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^10\.' } |
    Sort-Object { [version]$_.Name } -Descending | ForEach-Object { Join-Path $_.FullName 'x64\signtool.exe' } |
    Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $c) { throw "signtool.exe not found under $root (install the Windows SDK with Visual Studio)" }
  $c
}
# third-party binaries keep their publisher's bytes (mpqcli is checksum-pinned, D-017a): never re-sign them
if ((Split-Path $File -Leaf) -ieq 'mpqcli.exe') { Write-Output "not signed (third-party, checksum-pinned): $File"; exit 0 }
$signtool = Find-SignTool
$sec = (Get-Content -Raw "$Pfx.pass").Trim() | ConvertTo-SecureString
$pw = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
$common = @('sign', '/fd', 'SHA256', '/f', $Pfx, '/p', $pw, '/d', 'Atherion Launcher')
foreach ($ts in $TimestampUrls) {
  $out = & $signtool @common '/tr' $ts '/td' 'SHA256' $File 2>&1
  if ($LASTEXITCODE -eq 0) { Write-Output "signed (timestamp $ts): $File"; exit 0 }
  Write-Output "signtool with $ts failed: $(($out | Out-String).Replace($pw, '<pw>').Trim())"
}
if ($AllowNoTimestamp) {
  $out = & $signtool @common $File 2>&1
  if ($LASTEXITCODE -eq 0) { Write-Output "signed WITHOUT timestamp: $File"; exit 0 }
  Write-Output ($out | Out-String).Replace($pw, '<pw>')
}
exit 1
