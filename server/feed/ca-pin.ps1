<#
.SYNOPSIS
  Print the launcher's feedCaPin (SHA-256 of the certificate DER) for a Caddy `tls internal` root.

.DESCRIPTION
  The launcher (feedCaPin, docs/systems/LAUNCHER.md sections 2.8 and 5, launcher/crates/bb-update/src/tlspin.rs)
  accepts an https feed only if the certificate chain the server PRESENTS contains a certificate whose
  SHA-256(DER) equals the pin, then validates the leaf (name, validity, signatures) against that certificate.
  Caddy `tls internal` sends leaf + intermediate only, and the intermediate rotates every 7 days, so pin the
  10-year ROOT and make the feed site send it:

      https://<host>:<port> {
          tls {
              issuer internal {
                  sign_with_root
              }
          }
          ...
      }

  (chain = leaf + root; verified with Caddy v2.11.7, docs/evidence/P16-L3-feed-ca-pin.txt).
  Put the printed value into the installer's feed.json ("feedCaPin") or the launcher settings.
  Read-only: never touches Caddy, its storage or a running feed.

.PARAMETER RootCert
  Caddy root certificate (PEM or DER). Default: Caddy's default storage for this Windows user,
  %APPDATA%\Caddy\pki\authorities\local\root.crt (a `storage` directive in the Caddyfile moves it).

.EXAMPLE
  .\ca-pin.ps1
  .\ca-pin.ps1 -RootCert D:\caddy-data\pki\authorities\local\root.crt
#>
[CmdletBinding()]
param(
  [string] $RootCert = (Join-Path $env:APPDATA "Caddy\pki\authorities\local\root.crt")
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $RootCert)) { throw "root certificate not found: $RootCert" }

$text = [System.IO.File]::ReadAllText((Resolve-Path -LiteralPath $RootCert).Path)
$m = [regex]::Match($text, "-----BEGIN CERTIFICATE-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END CERTIFICATE-----")
if ($m.Success) {
  $der = [Convert]::FromBase64String(($m.Groups[1].Value -replace "\s", ""))
} else {
  $der = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $RootCert).Path)
}
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 (, $der)
$sha = [System.Security.Cryptography.SHA256]::Create()
try { $pin = (($sha.ComputeHash($der) | ForEach-Object { $_.ToString("x2") }) -join "") } finally { $sha.Dispose() }

$isCa = $false
foreach ($ext in $cert.Extensions) {
  if ($ext -is [System.Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]) { $isCa = $ext.CertificateAuthority }
}
Write-Host ("[ca-pin] subject  : {0}" -f $cert.Subject)
Write-Host ("[ca-pin] valid    : {0:yyyy-MM-dd} .. {1:yyyy-MM-dd}" -f $cert.NotBefore, $cert.NotAfter)
if (-not $isCa) { Write-Warning "this certificate is not a CA; pin the Caddy ROOT (pki\authorities\local\root.crt), not a leaf" }
if ($cert.Subject -ne $cert.Issuer) { Write-Warning "not self-signed (issuer: $($cert.Issuer)); an intermediate pin breaks when Caddy rotates it (7 days)" }
Write-Host "[ca-pin] feedCaPin:"
Write-Output $pin
