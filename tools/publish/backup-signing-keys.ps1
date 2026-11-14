<#
.SYNOPSIS
  Offline backup of the launcher signing keys (human gate H10, audit L2) and its restore drill.

.DESCRIPTION
  BACKUP (default): for every key in -SigningDir (E:\Bronzebeard\secrets\signing):
    * <id>.key.json (ed25519 feed / updater keys, DPAPI for this Windows user)
        -> `bb-publish key-export` -> <id>.backup.key.json, sealed with YOUR backup passphrase
           (scrypt + XChaCha20-Poly1305; key-export re-opens it before it reports success);
    * <id>.pfx + <id>.pfx.pass (Authenticode code-signing certificate; the .pass file is DPAPI)
        -> re-exported as <id>.backup.pfx protected by the same backup passphrase (the DPAPI .pass file
           is useless on another PC/account, so it is NOT copied), plus the public <id>.cer.
  Then every export is checked a second time: the exported ed25519 key signs a probe file that
  `bb-publish verify-file` accepts against the pinned launcher\keys\*.pub.json; the exported PFX is
  opened with the backup passphrase, its thumbprint must equal the original's and it must sign and
  verify a probe. SHA256SUMS.txt (file hashes) and README.txt are written last.
  Output: <Target>\bronzebeard-signing-backup-<yyyyMMdd-HHmmss>\ . Nothing else is written anywhere.

  DRILL (-Drill -From <backup folder>): copies the backup into a scratch folder (-Scratch, default
  %TEMP%\bb-key-drill-<ts>), checks SHA256SUMS.txt, opens every key with the backup passphrase, signs a
  probe with each restored ed25519 key and verifies it against the pinned public keys, opens the PFX and
  checks thumbprint + a sign/verify round-trip; then deletes the scratch folder (unless -KeepScratch).
  Ends with "RESTORE DRILL: PASSED" or "RESTORE DRILL: FAILED".

  Secrets are never printed or logged. The backup passphrase is asked twice (hidden) unless the
  environment variable BB_BACKUP_PASSPHRASE is already set (automation/tests); it must be >= 12 characters.
  KEEP THE PASSPHRASE SEPARATE FROM THE USB STICK (paper in a safe place / password manager).

.EXAMPLE
  # owner, USB stick F:
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\backup-signing-keys.ps1 -Target F:\
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\backup-signing-keys.ps1 -Drill -From F:\bronzebeard-signing-backup-20261114-120000
#>
[CmdletBinding(DefaultParameterSetName = "Backup")]
param(
  [Parameter(ParameterSetName = "Backup", Mandatory = $true)] [string] $Target,
  [Parameter(ParameterSetName = "Drill", Mandatory = $true)] [switch] $Drill,
  [Parameter(ParameterSetName = "Drill", Mandatory = $true)] [string] $From,
  [Parameter(ParameterSetName = "Drill")] [string] $Scratch = "",
  [Parameter(ParameterSetName = "Drill")] [switch] $KeepScratch,
  [string] $SigningDir = "E:\Bronzebeard\secrets\signing",
  [string] $BbPublish = "",
  [string] $PubKeysDir = ""
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Security
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $PubKeysDir) { $PubKeysDir = Join-Path $repo "launcher\keys" }
if (-not $BbPublish) {
  foreach ($c in @("launcher\target\release\bb-publish.exe", "launcher\target\debug\bb-publish.exe")) {
    $p = Join-Path $repo $c
    if (Test-Path $p) { $BbPublish = $p; break }
  }
}
if (-not $BbPublish -or -not (Test-Path $BbPublish)) { throw "bb-publish.exe not found (cargo build --release -p bb-publish in launcher\)" }
$pubFiles = @(Get-ChildItem -LiteralPath $PubKeysDir -Filter "*.pub.json" | ForEach-Object { $_.FullName })
$X = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]
$script:bad = 0
function Step($ok, $msg) { if ($ok) { Write-Host "  PASS  $msg" } else { Write-Host "  FAIL  $msg"; $script:bad++ } }

# ---- passphrase (never printed) -------------------------------------------------------------------
$presetEnv = [bool]$env:BB_BACKUP_PASSPHRASE
if ($presetEnv) {
  $pass = $env:BB_BACKUP_PASSPHRASE
} else {
  $a = Read-Host -AsSecureString "Backup passphrase (>= 12 characters)"
  if (-not $Drill) {
    $b = Read-Host -AsSecureString "Repeat the backup passphrase"
  }
  $plain = { param($s) $p = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($p) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p) } }
  $pass = & $plain $a
  if (-not $Drill -and $pass -ne (& $plain $b)) { throw "the two passphrases differ" }
}
if ($pass.Length -lt 12) { throw "the backup passphrase must be at least 12 characters" }
$securePass = ConvertTo-SecureString -String $pass -AsPlainText -Force

function Invoke-BbPublish([string[]] $argv, [hashtable] $envs) {
  $saved = @{}
  foreach ($k in $envs.Keys) { $saved[$k] = [Environment]::GetEnvironmentVariable($k, "Process"); [Environment]::SetEnvironmentVariable($k, $envs[$k], "Process") }
  $eap = $ErrorActionPreference; $ErrorActionPreference = "Continue"   # native stderr is not an exception (PS 5.1)
  try {
    $out = & $BbPublish @argv 2>&1 | ForEach-Object { if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { "$_" } }
    return @{ code = $LASTEXITCODE; out = ($out -join " ") }
  } finally {
    $ErrorActionPreference = $eap
    foreach ($k in $envs.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], "Process") }
  }
}

# sign a probe with a passphrase-sealed ed25519 key and verify it against the pinned public keys
function Test-Ed25519Key([string] $keyFile, [string] $work) {
  $probe = Join-Path $work ("probe-" + [IO.Path]::GetFileNameWithoutExtension($keyFile) + ".json")
  Set-Content -LiteralPath $probe -Encoding ascii -Value ('{"bronzebeardKeyDrill":"' + (Get-Date -Format o) + '"}')
  $r = Invoke-BbPublish @("sign-file", $probe, "--key", $keyFile) @{ BB_KEY_PASSPHRASE = $pass }
  if ($r.code -ne 0) { return "sign failed: $($r.out)" }
  foreach ($pub in $pubFiles) {
    $v = Invoke-BbPublish @("verify-file", "--file", $probe, "--keys", $pub) @{}
    if ($v.code -eq 0) { Remove-Item -LiteralPath $probe, "$probe.sig" -Force; return "ok: " + (Split-Path $pub -Leaf) }
  }
  Remove-Item -LiteralPath $probe, "$probe.sig" -Force -ErrorAction SilentlyContinue
  return "signature not accepted by any pinned public key in $PubKeysDir"
}

# open a PFX, check private key + thumbprint, sign/verify a probe
function Test-Pfx([string] $pfx, [Security.SecureString] $pw, [string] $wantThumb) {
  try {
    $c = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 ($pfx, $pw, ($X::Exportable -bor $X::UserKeySet))
  } catch { return "cannot open: $($_.Exception.InnerException.Message)" }
  try {
    if (-not $c.HasPrivateKey) { return "no private key" }
    if ($wantThumb -and $c.Thumbprint -ne $wantThumb) { return "thumbprint $($c.Thumbprint) != $wantThumb" }
    $rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($c)
    $pub = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPublicKey($c)
    $data = [Text.Encoding]::UTF8.GetBytes("bronzebeard codesign drill " + (Get-Date -Format o))
    $h = [System.Security.Cryptography.HashAlgorithmName]::SHA256
    $pad = [System.Security.Cryptography.RSASignaturePadding]::Pkcs1
    $sig = $rsa.SignData($data, $h, $pad)
    if (-not $pub.VerifyData($data, $sig, $h, $pad)) { return "sign/verify round-trip failed" }
    return "ok: $($c.Thumbprint)"
  } finally { $c.Reset() }
}

function Write-Sums([string] $dir) {
  $lines = Get-ChildItem -LiteralPath $dir -File | Where-Object { $_.Name -ne "SHA256SUMS.txt" } | Sort-Object Name |
    ForEach-Object { "{0}  {1}" -f (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLower(), $_.Name }
  Set-Content -LiteralPath (Join-Path $dir "SHA256SUMS.txt") -Encoding ascii -Value $lines
}

function Test-Sums([string] $dir) {
  $f = Join-Path $dir "SHA256SUMS.txt"
  if (-not (Test-Path $f)) { Step $false "SHA256SUMS.txt present"; return }
  $listed = @{}
  foreach ($l in Get-Content -LiteralPath $f) {
    if ($l -match '^([0-9a-f]{64})  (.+)$') {
      $listed[$matches[2]] = $true
      $p = Join-Path $dir $matches[2]
      $ok = (Test-Path -LiteralPath $p) -and ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash.ToLower() -eq $matches[1])
      Step $ok "sha256 $($matches[2])"
    }
  }
  foreach ($x in Get-ChildItem -LiteralPath $dir -File) { if ($x.Name -ne "SHA256SUMS.txt" -and -not $listed[$x.Name]) { Step $false "unlisted file $($x.Name)" } }
}

try {
  if (-not $Drill) {
    # ---- BACKUP --------------------------------------------------------------------------------------
    if (-not (Test-Path -LiteralPath $SigningDir)) { throw "signing dir not found: $SigningDir" }
    if (-not (Test-Path -LiteralPath $Target)) { throw "target not found: $Target (plug in the USB stick / create the folder)" }
    $t = (Resolve-Path -LiteralPath $Target).Path
    $sd = (Resolve-Path -LiteralPath $SigningDir).Path
    if ($t.StartsWith($repo, [StringComparison]::OrdinalIgnoreCase)) { throw "refusing: target is inside the repository ($repo)" }
    if ($t.StartsWith($sd, [StringComparison]::OrdinalIgnoreCase)) { throw "refusing: target is inside the signing dir" }
    $eap = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $gitTop = & git -C $t rev-parse --show-toplevel 2>$null
    $gitRc = $LASTEXITCODE; $ErrorActionPreference = $eap
    if ($gitRc -eq 0 -and $gitTop) { throw "refusing: target is inside a git work tree ($gitTop)" }
    $drive = (Split-Path -Qualifier $t)
    $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$drive'" -ErrorAction SilentlyContinue
    if ($disk -and $disk.DriveType -ne 2) { Write-Warning "$drive is not a removable drive: an OFFLINE backup belongs on a USB stick kept away from this PC" }

    $out = Join-Path $t ("bronzebeard-signing-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
    New-Item -ItemType Directory -Path $out | Out-Null
    $work = Join-Path $out ".probe"
    New-Item -ItemType Directory -Path $work | Out-Null
    Write-Host "[backup] $sd -> $out"
    $keys = @(Get-ChildItem -LiteralPath $sd -Filter "*.key.json" -File)
    $pfxs = @(Get-ChildItem -LiteralPath $sd -Filter "*.pfx" -File)
    if ($keys.Count + $pfxs.Count -eq 0) { throw "no *.key.json or *.pfx in $sd" }
    foreach ($k in $keys) {
      $id = $k.Name -replace '\.key\.json$', ''
      $dst = Join-Path $out "$id.backup.key.json"
      $r = Invoke-BbPublish @("key-export", "--key", $k.FullName, "--out", $dst) @{ BB_BACKUP_PASSPHRASE = $pass }
      Step ($r.code -eq 0 -and (Test-Path $dst)) "key-export $id (re-opened by bb-publish)"
      if ($r.code -ne 0) { Write-Host "        $($r.out)"; continue }
      $v = Test-Ed25519Key $dst $work
      Step ($v -like "ok:*") "$id.backup.key.json signs a probe accepted by the pinned key ($v)"
    }
    foreach ($p in $pfxs) {
      $id = $p.BaseName
      $passFile = Join-Path $sd "$id.pfx.pass"
      if (-not (Test-Path $passFile)) { Step $false "$id.pfx.pass missing (DPAPI password of the PFX)"; continue }
      $orig = (Get-Content -Raw -LiteralPath $passFile).Trim() | ConvertTo-SecureString
      $c = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 ($p.FullName, $orig, ($X::Exportable -bor $X::UserKeySet))
      try {
        $thumb = $c.Thumbprint
        $bytes = $c.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pkcs12, $securePass)
        $dst = Join-Path $out "$id.backup.pfx"
        [IO.File]::WriteAllBytes($dst, $bytes)
        [IO.File]::WriteAllBytes((Join-Path $out "$id.cer"), $c.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert))
      } finally { $c.Reset() }
      $v = Test-Pfx $dst $securePass $thumb
      Step ($v -like "ok:*") "$id.backup.pfx opens with the backup passphrase, same thumbprint, signs + verifies ($v)"
    }
    Remove-Item -LiteralPath $work -Recurse -Force
    $readme = @(
      "Bronzebeard launcher signing keys - offline backup ($(Get-Date -Format 'yyyy-MM-dd HH:mm'), PC $env:COMPUTERNAME)",
      "",
      "*.backup.key.json  ed25519 feed / updater keys, sealed with the backup passphrase (scrypt + XChaCha20-Poly1305).",
      "*.backup.pfx       Authenticode code-signing certificate + private key, protected by the same backup passphrase.",
      "*.cer              public certificate (no secret).",
      "SHA256SUMS.txt     hashes of every file here.",
      "",
      "The passphrase is NOT on this medium. Restore drill (no files are written outside a scratch folder):",
      "  tools\publish\backup-signing-keys.ps1 -Drill -From <this folder>",
      "Restore for real: docs/RUNBOOK.md section 9a (bb-publish signs directly with a .backup.key.json and",
      "BB_KEY_PASSPHRASE; the PFX imports with Import-PfxCertificate)."
    )
    Set-Content -LiteralPath (Join-Path $out "README.txt") -Encoding ascii -Value $readme
    Write-Sums $out
    Get-Content -LiteralPath (Join-Path $out "SHA256SUMS.txt") | ForEach-Object { Write-Host "  $_" }
    if ($script:bad) { Write-Host "BACKUP: FAILED ($script:bad)"; exit 1 }
    Write-Host "BACKUP: PASSED -> $out"
    Write-Host "Next: run the drill (-Drill -From `"$out`"), then unplug the stick and store it away from this PC."
  } else {
    # ---- RESTORE DRILL --------------------------------------------------------------------------------
    if (-not (Test-Path -LiteralPath $From)) { throw "backup folder not found: $From" }
    if (-not $Scratch) { $Scratch = Join-Path $env:TEMP ("bb-key-drill-" + (Get-Date -Format "yyyyMMdd-HHmmss")) }
    if (Test-Path -LiteralPath $Scratch) { throw "scratch folder exists: $Scratch" }
    New-Item -ItemType Directory -Path $Scratch | Out-Null
    try {
      Copy-Item -Path (Join-Path $From "*") -Destination $Scratch
      Write-Host "[drill] restored $From -> $Scratch"
      Test-Sums $Scratch
      $work = Join-Path $Scratch ".probe"
      New-Item -ItemType Directory -Path $work | Out-Null
      $n = 0
      foreach ($k in Get-ChildItem -LiteralPath $Scratch -Filter "*.backup.key.json" -File) {
        $n++
        $v = Test-Ed25519Key $k.FullName $work
        Step ($v -like "ok:*") "$($k.Name): restored key signs, signature verified ($v)"
      }
      foreach ($p in Get-ChildItem -LiteralPath $Scratch -Filter "*.backup.pfx" -File) {
        $n++
        $id = $p.Name -replace '\.backup\.pfx$', ''
        $want = ""
        foreach ($cerPath in @((Join-Path $PubKeysDir "$id.cer"), (Join-Path $Scratch "$id.cer"))) {
          if (Test-Path $cerPath) { $want = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 ($cerPath)).Thumbprint; break }
        }
        $v = Test-Pfx $p.FullName $securePass $want
        Step ($v -like "ok:*") "$($p.Name): opens, thumbprint = pinned $id.cer, signs + verifies ($v)"
      }
      Step ($n -gt 0) "backup holds $n key(s)"
    } finally {
      if ($KeepScratch) { Write-Host "[drill] scratch kept: $Scratch" } else { Remove-Item -LiteralPath $Scratch -Recurse -Force; Write-Host "[drill] scratch deleted" }
    }
    if ($script:bad) { Write-Host "RESTORE DRILL: FAILED ($script:bad)"; exit 1 }
    Write-Host "RESTORE DRILL: PASSED"
  }
} finally {
  $pass = $null
  if (-not $presetEnv) { [Environment]::SetEnvironmentVariable("BB_BACKUP_PASSPHRASE", $null, "Process") }
}
