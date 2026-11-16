<#
.SYNOPSIS
  Trust the Atherion private code-signing certificate on one of the owner's PCs (LAUNCHER.md §6.6, human gate).
.DESCRIPTION
  Imports the PUBLIC certificate launcher\keys\atherion-codesign-2026b.cer into LocalMachine "Trusted Root Certification
  Authorities" and "Trusted Publishers" (run from an elevated PowerShell: right-click > Run as administrator). Then
  `signtool verify /pa` passes and Windows shows "Atherion Code Signing 2026b" as the verified publisher of the
  launcher and its installer. Shows the thumbprint first: compare it with the one in the release notes /
  IMPLEMENTATION-NOTES before saying yes. -Remove undoes it.
  Only ever import this .cer from the owner's own repo/USB: a trusted root can vouch for any code.
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\trust-codesign-cert.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\trust-codesign-cert.ps1 -Remove
#>
param(
  [string] $Cer = (Join-Path $PSScriptRoot '..\..\launcher\keys\atherion-codesign-2026b.cer'),
  [switch] $Remove
)
$ErrorActionPreference = 'Stop'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { throw 'Run this from an elevated PowerShell (Run as administrator).' }
$c = New-Object Security.Cryptography.X509Certificates.X509Certificate2((Resolve-Path $Cer).Path)
Write-Output ("{0}`nthumbprint {1}`nvalid {2:yyyy-MM-dd} .. {3:yyyy-MM-dd}" -f $c.Subject, $c.Thumbprint, $c.NotBefore, $c.NotAfter)
foreach ($store in 'Cert:\LocalMachine\Root', 'Cert:\LocalMachine\TrustedPublisher') {
  if ($Remove) {
    Remove-Item -LiteralPath "$store\$($c.Thumbprint)" -ErrorAction SilentlyContinue
    Write-Output "removed from $store"
  } else {
    Import-Certificate -FilePath (Resolve-Path $Cer).Path -CertStoreLocation $store | Out-Null
    Write-Output "imported into $store"
  }
}
