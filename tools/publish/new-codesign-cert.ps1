<#
.SYNOPSIS
  One-time: a self-signed Authenticode code-signing certificate for PRIVATE use (LAUNCHER.md §6.6), no admin needed.
.DESCRIPTION
  Creates "CN=Atherion Code Signing 2026b" (since 2026-11-16; 2026a was "Bronzebeard Code Signing") (RSA 3072, SHA-256, code signing EKU, 5 years) in Cert:\CurrentUser\My,
  exports it as a password-protected PFX to E:\Bronzebeard\secrets\signing\atherion-codesign-2026b.pfx (password: 32 random
  characters, stored only DPAPI-protected for this Windows user in atherion-codesign-2026b.pfx.pass), exports the public
  certificate (atherion-codesign-2026b.cer) next to it and into launcher\keys\ (public, safe to commit), then deletes the
  private key from the certificate store so the PFX is the only copy. Refuses to overwrite an existing PFX.
  Trust on each owner PC: tools\publish\trust-codesign-cert.ps1 (admin). Offline backup of the PFX + its password =
  owner task (the .pass file is DPAPI: it cannot be opened on another PC or account; print the password with -RevealPassword
  once and store it with the backup).
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\new-codesign-cert.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\new-codesign-cert.ps1 -RevealPassword
#>
param(
  [string] $Dir = 'E:\Bronzebeard\secrets\signing',
  [string] $Name = 'atherion-codesign-2026b',
  [string] $Subject = 'CN=Atherion Code Signing 2026b, O=Atherion (private use)',
  [switch] $RevealPassword
)
$ErrorActionPreference = 'Stop'
$pfx = Join-Path $Dir "$Name.pfx"
$passFile = Join-Path $Dir "$Name.pfx.pass"
if ($RevealPassword) {
  $sec = (Get-Content -Raw $passFile).Trim() | ConvertTo-SecureString
  [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
  exit 0
}
if (Test-Path $pfx) { throw "$pfx exists; refusing to overwrite (delete it deliberately to make a new certificate)" }
New-Item -ItemType Directory -Force $Dir | Out-Null

$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $Subject `
  -KeyAlgorithm RSA -KeyLength 3072 -HashAlgorithm SHA256 -KeyExportPolicy Exportable `
  -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddYears(5)
try {
  $alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
  $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
  $bytes = New-Object byte[] 32; $rng.GetBytes($bytes)
  $pw = -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
  $sec = ConvertTo-SecureString $pw -AsPlainText -Force
  Export-PfxCertificate -Cert $cert -FilePath $pfx -Password $sec -CryptoAlgorithmOption AES256_SHA256 | Out-Null
  ConvertFrom-SecureString $sec | Set-Content -Encoding ascii $passFile      # DPAPI, CurrentUser
  $cer = Join-Path $Dir "$Name.cer"
  Export-Certificate -Cert $cert -FilePath $cer -Type CERT | Out-Null
  Copy-Item $cer (Join-Path $PSScriptRoot "..\..\launcher\keys\$Name.cer") -Force
  # re-open the PFX once so a bad export is noticed now
  $check = New-Object Security.Cryptography.X509Certificates.X509Certificate2($pfx, $pw)
  if ($check.Thumbprint -ne $cert.Thumbprint -or -not $check.HasPrivateKey) { throw 'PFX check failed' }
  Write-Output ("certificate {0}  thumbprint {1}  valid until {2:yyyy-MM-dd}" -f $cert.Subject, $cert.Thumbprint, $cert.NotAfter)
  Write-Output "private: $pfx (+ $Name.pfx.pass, DPAPI)  public: $cer, launcher\keys\$Name.cer"
} finally {
  # the PFX is the only copy of the private key
  Remove-Item -LiteralPath "Cert:\CurrentUser\My\$($cert.Thumbprint)" -DeleteKey -ErrorAction SilentlyContinue
}
