<#
.SYNOPSIS
  P16.5 launcher live test: bb-api-client against the running bb-api (WSL), with a disposable core account.

.DESCRIPTION
  (a) creates BBLTEST<6 digits> with a random 12-character password through the running worldserver console
      (server/scripts/65-account.sh, gmlevel 1 so the account gets the PTR/test feed channel), the password passed
      through the environment (WSLENV), never on a command line;
  (b) runs `cargo test -p bb-api-client --test live` with BB_API_LIVE=1 (+ one register call for a second
      BBLTEST name, + the Caddy forward_auth checks when -Feed is given);
  (c) ALWAYS (finally) deletes every row the run caused, like server/api/crates/bb-api/tests/live.rs cleanup():
      bb_web session/feed_token/account_profile/audit_log/email_token/hidden_character for the account id,
      bb_web.registration + anonymous audit rows for the BBLTEST names, bb_auth realmcharacters/account_access and the
      account row guarded by username LIKE 'BBLTEST%' (MySQL users from server/bronzebeard.env and api/api.env,
      inside WSL; no password is printed);
  (d) checks that no BBLTEST account or registration remains and writes a transcript without secrets to
      docs\evidence\P16.5-launcher-api-tests.txt.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\p165-live.ps1 -Feed http://127.0.0.1:8380/
#>
[CmdletBinding()]
param(
  [string] $Api = "http://127.0.0.1:8095/",
  [string] $Feed = "",
  [switch] $NoRegister,
  [string] $Evidence = ""
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Evidence) { $Evidence = [IO.Path]::GetFullPath((Join-Path $here "..\..\docs\evidence\P16.5-launcher-api-tests.txt")) }
$env:PATH = "C:\Users\Dragic91\.cargo\bin;$env:PATH"
$launcher = Split-Path $here -Parent
$serverWsl = "/mnt/e/Bronzebeard/repo/server"
$out = New-Object System.Collections.Generic.List[string]
function Say([string] $s) { Write-Host $s; $out.Add($s) | Out-Null }

$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
function RandInt([int] $max) { $b = New-Object byte[] 4; $rng.GetBytes($b); [BitConverter]::ToUInt32($b, 0) % $max }
$name = "BBLTEST{0:D6}" -f (RandInt 1000000)
do { $reg = "BBLTEST{0:D6}" -f (RandInt 1000000) } while ($reg -eq $name)
$alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
$pw = -join (1..12 | ForEach-Object { $alphabet[(RandInt $alphabet.Length)] })

# cleanup script (LF line endings), run inside WSL; names are re-checked against ^BBLTEST[0-9]{6}$ before any SQL
$cleanupSh = @'
set -euo pipefail
cd /mnt/e/Bronzebeard/repo/server
source scripts/common.sh >/dev/null
APIPASS="$(grep -E '^BB_API_DB_PASS=' api/api.env | head -1 | cut -d= -f2- | tr -d '"')"
WEB="${BB_API_DB_WEB:-bb_web}"
web() { MYSQL_PWD="$APIPASS" mysql -h"$DB_HOST" -P"$DB_PORT" -u"${BB_API_DB_USER:-bb_api}" --batch --skip-column-names "$@"; }
sleep 1
for name in "$@"; do
  [[ "$name" =~ ^BBLTEST[0-9]{6}$ ]] || { echo "refusing to touch $name"; exit 2; }
  id="$(bb_mysql -e "SELECT id FROM account WHERE username='$name'" "$DB_AUTH")"
  if [[ -n "$id" ]]; then
    for t in session feed_token account_profile audit_log email_token hidden_character; do
      n="$(web -e "DELETE FROM $t WHERE account_id=$id; SELECT ROW_COUNT()" "$WEB")"
      echo "cleanup: $name bb_web.$t rows deleted: $n"
    done
    n="$(bb_mysql -e "DELETE FROM realmcharacters WHERE acctid=$id; SELECT ROW_COUNT()" "$DB_AUTH")"; echo "cleanup: $name realmcharacters rows deleted: $n"
    n="$(bb_mysql -e "DELETE FROM account_access WHERE id=$id; SELECT ROW_COUNT()" "$DB_AUTH")"; echo "cleanup: $name account_access rows deleted: $n"
    n="$(bb_mysql -e "DELETE FROM account WHERE id=$id AND username LIKE 'BBLTEST%'; SELECT ROW_COUNT()" "$DB_AUTH")"; echo "cleanup: $name bb_auth.account rows deleted: $n (id $id)"
  else
    echo "cleanup: $name has no bb_auth.account row"
  fi
  n="$(web -e "DELETE FROM registration WHERE username='$name'; SELECT ROW_COUNT()" "$WEB")"; echo "cleanup: $name bb_web.registration rows deleted: $n"
  n="$(web -e "DELETE FROM audit_log WHERE account_id IS NULL AND detail='$name'; SELECT ROW_COUNT()" "$WEB")"; echo "cleanup: $name anonymous audit rows deleted: $n"
done
echo "CHECK remaining bb_auth.account LIKE 'BBLTEST%': $(bb_mysql -e "SELECT COUNT(*) FROM account WHERE username LIKE 'BBLTEST%'" "$DB_AUTH")"
echo "CHECK remaining bb_web.registration LIKE 'BBLTEST%': $(web -e "SELECT COUNT(*) FROM registration WHERE username LIKE 'BBLTEST%'" "$WEB")"
'@
$tmp = [IO.Path]::Combine([IO.Path]::GetTempPath(), "bb-p165-cleanup-$PID.sh")
[IO.File]::WriteAllText($tmp, ($cleanupSh -replace "`r`n", "`n"), (New-Object Text.UTF8Encoding $false))
$tmpWsl = (& wsl -- wslpath -u ($tmp -replace '\\', '/')).Trim()

function Native([string] $what, [scriptblock] $cmd) {
  $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
  try { $lines = & $cmd 2>&1 | ForEach-Object { "$_" } } finally { $ErrorActionPreference = $prev }
  $code = $LASTEXITCODE
  foreach ($l in $lines) {
    $s = ($l.Replace($pw, "<password>") -replace '\x1b\[[0-9;]*m', '') -replace 'bb([sf])_[A-Za-z0-9_\-]{8,}', 'bb$1_<redacted>'
    Say "  $s"
  }
  return $code
}

$started = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
Say "P16.5 launcher API client - live test ($started)"
Say "API $Api, feed $(if ($Feed) { $Feed } else { '(not checked)' }), login account $name (gmlevel 1, made by the core), register name $reg"
$testExit = 1
$cleanExit = 1
try {
  Say ""
  Say "== (a) create $name through the worldserver console (65-account.sh)"
  $env:BBL_PW = $pw
  $env:WSLENV = "BBL_PW/u"
  $c = Native "account" { wsl -- bash -lc "cd $serverWsl && ./scripts/65-account.sh $name `$BBL_PW 1" }
  Remove-Item Env:\BBL_PW; Remove-Item Env:\WSLENV
  if ($c -ne 0) { throw "65-account.sh failed ($c)" }

  Say ""
  Say "== (b) cargo test -p bb-api-client --test live (BB_API_LIVE=1)"
  $env:BB_API_LIVE = "1"; $env:BB_API_LIVE_URL = $Api; $env:BB_API_LIVE_ACCOUNT = $name
  $env:BB_API_LIVE_PASSWORD = $pw; $env:BB_API_LIVE_REGISTER_NAME = $(if ($NoRegister) { "" } else { $reg }); $env:BB_API_LIVE_FEED = $Feed
  Push-Location $launcher
  try { $testExit = Native "cargo" { cargo test -q -p bb-api-client --test live -- --nocapture --test-threads 1 } } finally { Pop-Location }
  Say "cargo test exit code: $testExit"
} finally {
  foreach ($k in "BB_API_LIVE", "BB_API_LIVE_URL", "BB_API_LIVE_ACCOUNT", "BB_API_LIVE_PASSWORD", "BB_API_LIVE_REGISTER_NAME", "BB_API_LIVE_FEED", "BBL_PW", "WSLENV") {
    Remove-Item "Env:\$k" -ErrorAction SilentlyContinue
  }
  Say ""
  Say "== (c) cleanup (always)"
  $cleanExit = Native "cleanup" { wsl -- bash $tmpWsl $name $reg }
  Remove-Item $tmp -Force -ErrorAction SilentlyContinue
  Say ""
  Say "== (d) result"
  $left = $out | Where-Object { $_ -match "CHECK remaining" }
  $clean = $cleanExit -eq 0 -and $left.Count -eq 2 -and -not ($left | Where-Object { $_ -notmatch ": 0$" })
  Say "cleanup: $(if ($clean) { 'OK - no BBLTEST account or registration remains' } else { 'FAILED - check bb_auth.account / bb_web.registration by hand' })"
  Say "P16.5 LAUNCHER LIVE: $(if ($testExit -eq 0 -and $clean) { 'PASSED' } else { 'FAILED' })"
  $evDir = Split-Path $Evidence -Parent
  if (-not (Test-Path $evDir)) { New-Item -ItemType Directory -Force $evDir | Out-Null }
  $text = ($out -join "`n").Replace($pw, "<password>")
  [IO.File]::WriteAllText($Evidence, $text + "`n", (New-Object Text.UTF8Encoding $false))
  Write-Host "transcript: $Evidence"
}
if ($testExit -ne 0 -or -not $clean) { exit 1 }
